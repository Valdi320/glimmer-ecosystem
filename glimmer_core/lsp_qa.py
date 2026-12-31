"""Explicit-source bounded clangd hover and definition. No host fallback."""
import argparse
import hashlib
import json
import os
import pathlib
import re
import sys
import tempfile
import unicodedata
from . import code_qa, model_profiles, secure_files, router

MAX_FILES=8
MAX_TOTAL=80000
NAME=re.compile(r"(?:[a-zA-Z0-9_-]{1,40}/){0,2}[a-zA-Z0-9_-]{1,40}\.(?:c|h|cc|cpp|hpp)")
def validate(spec):
    if not isinstance(spec,dict) or set(spec)!={"files","file","line","character","operation"}:raise ValueError("Invalid request.")
    files=spec["files"]
    if not isinstance(files,dict) or not 1<=len(files)<=MAX_FILES:raise ValueError("Files required.")
    total=0
    for name,value in files.items():
        if not isinstance(name,str) or not NAME.fullmatch(name) or not code_qa.safe_text(value).strip() or router.contains_secret(value) or any(unicodedata.category(c) in ("Cc","Cf","Zl","Zp") and c not in "\n\t" for c in value):
            raise ValueError("Invalid source.")
        total+=len(value.encode("utf-8"))
    if total>MAX_TOTAL or spec["file"] not in files or spec["operation"] not in ("hover","definition"):raise ValueError("Invalid target or operation.")
    lines=files[spec["file"]].split("\n")
    line=spec["line"];col=spec["character"]
    if type(line) is not int or type(col) is not int or not 0<=line<len(lines) or col<0:raise ValueError("Invalid position.")
    valid={0};n=0
    for c in lines[line]:
        n+=len(c.encode("utf-16-le"))//2;valid.add(n)
    if col not in valid:raise ValueError("Invalid UTF-16 position.")
    return dict(spec,files=dict(sorted(files.items())))

def trusted_clangd(path):
    if not isinstance(path,str) or not 1<=len(path)<=4096:raise ValueError("Explicit toolchain path required.")
    p=pathlib.Path(path)
    if not p.is_absolute() or ".." in p.parts or not re.fullmatch(r"clangd(?:[-_.][a-zA-Z0-9_.-]+)?",p.name):raise ValueError("Explicit clangd release directory required.")
    with secure_files.directory_fd(p):
        for part in ("bin","lib"):
            q=p/part
            if q.is_symlink() or not q.is_dir():raise ValueError("Invalid release structure.")
        exe=p/"bin/clangd"
        if exe.is_symlink() or not exe.is_file() or not os.access(exe,os.X_OK):raise ValueError("Invalid clangd executable.")
    return p

def valid_position(pos,text):
    if not isinstance(pos,dict) or set(pos)!={"line","character"}:return False
    line=pos["line"];col=pos["character"];lines=text.split("\n")
    if type(line) is not int or type(col) is not int or not 0<=line<len(lines) or col<0:return False
    n=0
    for c in lines[line]:
        if n==col:return True
        n+=len(c.encode("utf-16-le"))//2
    return n==col

def normalize(spec,response):
    if not isinstance(response,dict) or response.get("status")!="response" or set(response)!={"status","result"}:return {"status":"unconfirmed"}
    result=response["result"]
    if result is None or result==[]:return {"status":"empty_response"}
    if spec["operation"]=="hover":
        if not isinstance(result,dict) or "contents" not in result:return {"status":"unconfirmed"}
        content=result["contents"]
        # Accept plain text only, not executable markup/actions or arbitrary links.
        if isinstance(content,dict) and set(content)=={"kind","value"} and content["kind"] in ("plaintext","markdown"):content=content["value"]
        if not isinstance(content,str) or not 0<len(content.encode())<=4000 or router.contains_secret(content):return {"status":"unconfirmed"}
        return {"status":"response","hover_text":content,"format":"plain_text"}
    rows=result if isinstance(result,list) else [result]
    if len(rows)>32:return {"status":"unconfirmed"}
    out=[]
    uris={"file:///work/"+name:name for name in spec["files"]}
    for row in rows:
        if not isinstance(row,dict):continue
        uri=row.get("targetUri",row.get("uri"));rg=row.get("targetSelectionRange",row.get("range"))
        if not isinstance(uri,str) or uri not in uris or not isinstance(rg,dict) or set(rg)!={"start","end"}:continue
        name=uris[uri];text=spec["files"][name];start=rg["start"];end=rg["end"]
        if not valid_position(start,text) or not valid_position(end,text) or (start["line"],start["character"])>(end["line"],end["character"]):continue
        # Clangd may resolve an undeclared C call to its own recovery token.
        # Do not present a self-location as an independently located definition.
        position=(spec["line"],spec["character"])
        if name==spec["file"] and (start["line"],start["character"])<=position<(end["line"],end["character"]):continue
        out.append({"file":name,"range":rg})
    return {"status":"response","locations":out} if out else {"status":"unconfirmed_or_outside_scope"}

def run(spec,*,clangd):
    spec=validate(spec);release=trusted_clangd(clangd);code_qa.check_dependencies()
    with tempfile.TemporaryDirectory(prefix="glimmer-lsp-") as name:
        work=pathlib.Path(name)
        for n,v in spec["files"].items():
            f=work/n;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(v,encoding="utf-8")
        (work/"request.json").write_text(json.dumps({**spec,"files":list(spec["files"])}))
        (work/"worker.py").write_bytes(pathlib.Path(__file__).with_name("lsp_worker.py").read_bytes())
        pre=code_qa.run_isolated(work,["/usr/bin/python3","-I","-B","-c",code_qa.PREFLIGHT,os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],timeout=5,clangd=release,label="sandbox_preflight")
        if pre["returncode"]!=0 or pre["timeout"] or pre["output_incomplete"] or pre["output"].strip()!="GLIMMER_SANDBOX_OK":return {"status":"sandbox_unavailable"}
        step=code_qa.run_isolated(work,["/usr/bin/python3","-I","-B","/work/worker.py"],timeout=20,clangd=release,label="clangd_readonly")
        if step["returncode"]!=0 or step["timeout"] or step["output_incomplete"]:return {"status":"unconfirmed"}
        try: answer=normalize(spec,model_profiles.parse_arguments(step["output"].strip()))
        except (ValueError,UnicodeError,TypeError):return {"status":"unconfirmed"}
        return {**answer,"files_sha256":{n:hashlib.sha256(v.encode()).hexdigest() for n,v in spec["files"].items()},"diagnostics_certified":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clangd",required=True)
    args=parser.parse_args()
    try:
        raw=sys.stdin.buffer.read(1_000_001)
        if len(raw)>1_000_000:raise ValueError("Input too large.")
        result=run(model_profiles.parse_arguments(raw.decode("utf-8")),clangd=args.clangd)
        print(json.dumps(result,ensure_ascii=True));return 0 if result["status"] in ("response","empty_response") else 3
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError):
        print("LSP refused or unconfirmed; no host fallback.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
