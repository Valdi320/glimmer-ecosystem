"""Scoped structural code search using a pinned ast-grep runtime and copied sources."""
import argparse, hashlib, json, os, pathlib, sys, tempfile
from . import adopted_skills, code_qa, graphify_build, graphify_query, model_profiles, project_capabilities as caps, proof_qa, router, secure_files
from .cli import bounded_input

EXT={"rust":{".rs"},"c":{".c",".h"},"cpp":{".cc",".cpp",".cxx",".h",".hpp",".hh",".hxx"},
     "csharp":{".cs"},"go":{".go"},"typescript":{".ts",".tsx"},"javascript":{".js",".jsx",".mjs",".cjs"},"python":{".py"}}
LIMIT=20

def request_of(data):
    if not isinstance(data,dict) or set(data)!={"paths","language","pattern"}:
        raise ValueError("Invalid structural search request.")
    language=data["language"]
    if not isinstance(language,str) or language not in EXT:
        raise ValueError("Unsupported AST language.")
    paths=graphify_build.paths_of({"paths":data["paths"]})
    if any(pathlib.PurePosixPath(p).suffix.lower() not in EXT[language] for p in paths):
        raise ValueError("Source extension and language differ.")
    pattern=adopted_skills.text(data["pattern"],400)
    if "\r" in pattern or "\n" in pattern or "\t" in pattern:
        raise ValueError("Use a single-line structural pattern.")
    return paths,language,pattern

def trusted(binary,expected):
    if not isinstance(expected,str) or not adopted_skills.HASH.fullmatch(expected):
        raise ValueError("Explicit tool SHA-256 required.")
    p=adopted_skills.trusted_binary(binary)
    if proof_qa.file_hash(p)!=expected:raise ValueError("AST runtime changed.")
    return p

def location(raw,offset):
    prefix=raw[:offset].decode("utf-8","strict")
    return {"line":prefix.count("\n"),"column":len(prefix.rsplit("\n",1)[-1])}

def validate_matches(output,rows):
    data=graphify_query.exact_json(output)
    if not isinstance(data,list) or len(data)>1000:
        raise ValueError("Invalid or oversized AST result.")
    selected={"/work/project/"+r["path"]:r for r in rows}
    seen=set();matches=[]
    for m in data:
        if not isinstance(m,dict) or not isinstance(m.get("file"),str) or m["file"] not in selected:
            raise ValueError("Unselected match source.")
        r=selected[m["file"]]; raw=r["text"].encode("utf-8")
        rg=m["range"];start=rg["byteOffset"]["start"];end=rg["byteOffset"]["end"]
        if type(start) is not int or type(end) is not int or not 0<=start<end<=len(raw):
            raise ValueError("Invalid match range.")
        if not isinstance(m.get("text"),str) or raw[start:end].decode("utf-8","strict")!=m["text"]:
            raise ValueError("Match does not exist in source.")
        for k,pos in (("start",start),("end",end)):
            point=rg[k]
            if not isinstance(point,dict) or set(point)!={"line","column"} or any(type(v) is not int for v in point.values()) or point!=location(raw,pos):
                raise ValueError("AST coordinate mismatch.")
        key=(r["path"],start,end)
        if key in seen:raise ValueError("Duplicate AST match.")
        seen.add(key)
        snippet=m["text"]
        if router.contains_secret(snippet):raise ValueError("Potentially sensitive result.")
        matches.append({"path":r["path"],"source_sha256":r["sha256"],"byte_start":start,"byte_end":end,
                        "line":rg["start"]["line"]+1,"column":rg["start"]["column"]+1,
                        "text":snippet[:300],"text_truncated":len(snippet)>300})
    matches.sort(key=lambda m:(m["path"],m["byte_start"],m["byte_end"]))
    return matches[:LIMIT],len(matches)

def search(registry,grant,data,*,binary,expected_sha,confirm_trusted_runtime=False,runner=code_qa.run_isolated):
    if confirm_trusted_runtime is not True:raise ValueError("Explicit trusted runtime approval required.")
    paths,language,pattern=request_of(data)
    executable=trusted(binary,expected_sha)
    grant_sha,rows=graphify_build.read_batch(registry,grant,paths)
    code_qa.check_dependencies()
    with tempfile.TemporaryDirectory(prefix="glimmer-structural-") as directory:
        work=pathlib.Path(directory);project=work/"project";project.mkdir(mode=0o700)
        for row in rows:
            dest=project/row["path"];dest.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            dest.write_bytes(row["text"].encode("utf-8"));dest.chmod(0o600)
        pre=runner(work,["/usr/bin/python3","-I","-B","-c",code_qa.PREFLIGHT,
                        os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],
                   timeout=5,adopted=executable,label="ast-preflight")
        if not proof_qa.clean(pre) or pre["output"].strip()!="GLIMMER_SANDBOX_OK":
            raise ValueError("AST sandbox unavailable.")
        args=["/opt/adopted-binary","run","--lang",language,"--pattern="+pattern,
              "--json=compact","--threads","1","--custom-languages","ignore","--no-ignore","hidden",
              "--",*["/work/project/"+p for p in paths]]
        phase=runner(work,args,timeout=10,adopted=executable,label="ast-search")
        if phase["timeout"] or phase["output_incomplete"] or phase["returncode"] not in (0,1):
            raise ValueError("AST search unconfirmed or incomplete.")
        output=phase["output"].strip()
        if phase["returncode"]==1 and not output:output="[]"
        matches,count=validate_matches(output,rows)
        if (phase["returncode"]==1 and count) or (phase["returncode"]==0 and not count):
            raise ValueError("Inconsistent AST process result.")
        for row in rows:
            dest=project/row["path"]
            with secure_files.directory_fd(dest.parent) as fd:
                after=secure_files.read_at(fd,dest.name,caps.MAX_FILE)
            if hashlib.sha256(after).hexdigest()!=row["sha256"]:
                raise ValueError("Source copy changed.")
    current,again=graphify_build.read_batch(registry,grant,paths)
    if current!=grant_sha or graphify_build.refs(rows)!=graphify_build.refs(again):
        raise ValueError("Grant or selected files changed.")
    trusted(binary,expected_sha)
    return {"status":"observed_structural_matches","language":language,"pattern":pattern,
            "tool_sha256":expected_sha,"grant_id":grant,"grant_sha256":grant_sha,
            "sources":graphify_build.refs(rows),"matches":matches,"observed_match_count":count,
            "more_matches_omitted":count>LIMIT,"source_coordinates_verified":True,
            "semantic_correctness_certified":False,"production_actions_executed":False,
            "network_enabled":False,"sandbox_preflight":True}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for k in ("registry","grant","binary","expected-sha"):parser.add_argument("--"+k,required=True)
    parser.add_argument("--confirm-trusted-runtime",action="store_true",required=True)
    a=parser.parse_args()
    try:
        data=model_profiles.parse_arguments(bounded_input(16000))
        result=search(caps.Registry(a.registry),a.grant,data,binary=a.binary,expected_sha=a.expected_sha,
                      confirm_trusted_runtime=a.confirm_trusted_runtime)
        print(json.dumps(result,ensure_ascii=True));return 0
    except (ValueError,OSError,RuntimeError,TypeError,KeyError,UnicodeError,RecursionError,OverflowError):
        print("Structural search refused or incomplete; no production files changed.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
