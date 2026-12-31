"""Pinned Idris 2 total type checks and standalone natural-number equality proofs."""
import argparse,hashlib,json,os,pathlib,re,sys,tempfile
from . import code_qa as q,model_profiles,proof_qa,runtime_bundle,secure_files
VERSION="Idris 2, version 0.8.0"
BUILD="1/2: Building Candidate (Candidate.idr)\n2/2: Building Main (/work/Main.idr)"
BANNED=re.compile(r"\b(?:believe_me|assert_total|assert_smaller|assert_linear|unsafePerformIO|unsafePerformPrimIO|idris_crash|partial|covering|postulate|extern|prim__[A-Za-z0-9_]*|elab|reflection)\b",re.I)
IMPORT=re.compile(r"import (?:Data\.Nat|Data\.Vect|Data\.Fin|Data\.List|Data\.Maybe|Data\.Either|Data\.Bool)")

def validate(spec):
    if not isinstance(spec,dict) or set(spec)!={"source","mode","cases"}:raise ValueError("Explicit source, mode and cases required.")
    source=q.safe_text(spec["source"],32000)
    if not source.isascii() or any(ch in source for ch in "%?") or BANNED.search(source):raise ValueError("Restricted standalone total source, no holes, unsafe primitives or directives.")
    lines=source.strip().splitlines()
    if not lines or lines[0].strip()!="module Candidate":raise ValueError("Source must declare module Candidate.")
    for line in lines[1:]:
        v=line.strip()
        if re.search(r"\bimport\b",v) and not IMPORT.fullmatch(v):raise ValueError("Only fixed pure prelude/base imports.")
        if re.match(r"module\b",v):raise ValueError("One module required.")
    mode=spec["mode"];cases=spec["cases"]
    if mode not in ("check","test") or not isinstance(cases,list) or len(cases)>16 or (mode=="check" and cases) or (mode=="test" and not cases):raise ValueError("Check requires no cases; test requires one to sixteen distinct cases.")
    for c in cases:
        if not isinstance(c,dict) or set(c)!={"function","arguments","expected"} or not isinstance(c["function"],str) or not re.fullmatch(r"[a-z][A-Za-z0-9_]{0,39}",c["function"]) or BANNED.search(c["function"]):raise ValueError("Fixed public function name required.")
        if not isinstance(c["arguments"],list) or not 1<=len(c["arguments"])<=4 or any(type(x) is not int or not 0<=x<=1000 for x in c["arguments"]) or type(c["expected"]) is not int or not 0<=c["expected"]<=10000:raise ValueError("Bounded natural-number arguments and expectation required.")
    if len({json.dumps(x,sort_keys=True) for x in cases})!=len(cases):raise ValueError("Duplicate cases.")
    return spec

def bundle(root,expected):
    if not isinstance(root,str) or not isinstance(expected,str) or not re.fullmatch(r"[a-f0-9]{64}",expected):raise ValueError("Explicit pin required.")
    p=pathlib.Path(root)
    if not p.is_absolute() or p.as_posix()!=root or root.startswith("//") or ".." in p.parts or len(p.parts)<3 or p==pathlib.Path.home():raise ValueError("Dedicated runtime required.")
    s=runtime_bundle.verified(p,expected)
    for name in ("chez/chez","chez/petite.boot","chez/chez.boot","idris/bin/idris2_app/idris2.so","idris/bin/idris2_app/libidris2_support.so"):
        if not (p/name).is_file() or (p/name).is_symlink():raise ValueError("Incomplete fixed runtime.")
    if not os.access(p/"chez/chez",os.X_OK) or not pathlib.Path("/usr/lib64/ld-linux-x86-64.so.2").is_file():raise ValueError("Tested Linux loader and Chez required.")
    return p,s

def harness(cases):
    out=["module Main","import Candidate"]
    for i,c in enumerate(cases,1):
        name=f"glimmerProof{i:02}"
        expr="Candidate."+c["function"]+" "+" ".join(map(str,c["arguments"]))
        out+=[f"{name} : ({expr}) = (the Nat {c['expected']})",f"{name} = Refl"]
    return "\n".join(out)+"\n"

BASE=["/usr/bin/env","IDRIS2_PREFIX=/opt/adopted-bundle/idris","IDRIS2_INC_SRC=/opt/adopted-bundle/idris/bin/idris2_app","LD_LIBRARY_PATH=/opt/adopted-bundle/idris/bin/idris2_app","/usr/lib64/ld-linux-x86-64.so.2","--library-path","/usr/lib64:/opt/adopted-bundle/idris/bin/idris2_app","/opt/adopted-bundle/chez/chez","-b","/opt/adopted-bundle/chez/petite.boot","-b","/opt/adopted-bundle/chez/chez.boot","--program","/opt/adopted-bundle/idris/bin/idris2_app/idris2.so"]
CHECK=["--total","--no-color","-Werror","/work/Main.idr"]
def clean_holes(step):
    if not proof_qa.clean(step):return False
    out=step["output"].strip()
    return out.count("Main> No holes")==1 and out.endswith("Welcome to Idris 2.  Enjoy yourself!\nMain> No holes\nMain> Bye for now!") and "Error:" not in out and "Warning:" not in out

def run(spec,*,root,expected_sha,confirm=False):
    if confirm is not True:raise ValueError("Explicit execution approval required.")
    spec=validate(spec);p,before=bundle(root,expected_sha);q.check_dependencies()
    raw=spec["source"].encode();tests=harness(spec["cases"]).encode()
    result={"status":"sandbox_unavailable","source_sha256":hashlib.sha256(raw).hexdigest(),"assertions_sha256":hashlib.sha256(tests).hexdigest(),"runtime_tree_sha256":expected_sha,"expected_count":len(spec["cases"]),"confirmed_count":0,"steps":[]}
    with tempfile.TemporaryDirectory(prefix="glimmer-idris2-") as directory:
        w=pathlib.Path(directory);(w/"Candidate.idr").write_bytes(raw);(w/"Main.idr").write_bytes(tests)
        def phase(argv,label,timeout,write=False,stdin=""):
            r=q.run_isolated(w,argv,label=label,timeout=timeout,adopted_bundle=p,writable=write,stdin=stdin);result["steps"].append(r);return r
        pre=phase(["/usr/bin/python3","-I","-B","-c",q.PREFLIGHT,os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],"sandbox_preflight",5)
        if not proof_qa.clean(pre) or pre["output"].strip()!="GLIMMER_SANDBOX_OK":return result
        version=phase(BASE+["--version"],"idris2_version",5)
        if not proof_qa.clean(version) or version["output"].strip()!=VERSION:return result
        result["status"]="failed_or_unconfirmed"
        check=phase(BASE+["--check"]+CHECK,"idris2_total_check",20,write=True)
        if not proof_qa.clean(check) or check["output"].strip()!=BUILD:return result
        # --check may return zero despite holes. Require explicit REPL metavariable inspection.
        holes=phase(BASE+CHECK,"idris2_holes",10,write=True,stdin=":metavars\n:q\n")
        if not clean_holes(holes):return result
        for rel,data in (("Candidate.idr",raw),("Main.idr",tests)):
            if secure_files.read(w/rel,64000)!=data:raise ValueError("Source or caller assertions changed.")
        if bundle(root,expected_sha)!=(p,before):raise ValueError("Runtime changed.")
        result["status"]="tests_pass" if spec["mode"]=="test" else "check_pass";result["confirmed_count"]=len(spec["cases"])
        return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime",required=True);parser.add_argument("--runtime-tree-sha256",required=True);parser.add_argument("--confirm-execution",required=True,action="store_true")
    args=parser.parse_args()
    try:
        raw=sys.stdin.buffer.read(100001)
        if len(raw)>100000:raise ValueError("Input too large.")
        result=run(model_profiles.parse_arguments(raw.decode("utf-8")),root=args.runtime,expected_sha=args.runtime_tree_sha256,confirm=args.confirm_execution)
        print(json.dumps(result,ensure_ascii=True));return 0 if result["status"] in ("check_pass","tests_pass") else 3
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError):
        print("Idris2 QA refused or unavailable; no host fallback.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
