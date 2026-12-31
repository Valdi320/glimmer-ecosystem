"""Fixed offline CPU verification of standalone Bend 2 and Lobster programs."""
import argparse
import hashlib
import json
import os
import pathlib
import re
import sys
import tempfile
from . import code_qa as q, model_profiles, runtime_bundle, secure_files

PROFILES={"bend2":("bin/bend","main.bend"),"lobster":("bin/lobster","main.lobster")}
HASH=re.compile(r"[a-f0-9]{64}\Z")

def validate(value):
    if not isinstance(value,dict) or set(value)!={"language","source","mode","expected_stdout"}:
        raise ValueError("Explicit language, source, mode and expected stdout required.")
    lang=value["language"];mode=value["mode"];source=q.safe_text(value["source"],32000)
    if lang not in PROFILES or mode not in ("check","test") or not source.strip():raise ValueError("Unsupported profile.")
    out=value["expected_stdout"]
    if mode=="check":
        if out is not None:raise ValueError("Check-only has no output oracle.")
    else:q.safe_text(out,8000)
    # Narrow profile, intentionally rejects some otherwise valid sources.
    if lang=="bend2":
        if "!" in source or re.search(r"\b(?:IO|GPU|GL|Shader)\b",source):
            raise ValueError("CPU-pure profile only.")
        remaining=re.sub(r"(?m)^\s*import Base\s*$","",source)
        if re.search(r"\b(?:import|publish|link)\b",remaining):raise ValueError("Only fixed Base import is allowed.")
    elif re.search(r"\b(?:import|include)\b",source):
        raise ValueError("Standalone Lobster only: no imports.")
    return value

def choose_bundle(language,root,expected):
    if not isinstance(root,str) or not isinstance(expected,str) or not HASH.fullmatch(expected):
        raise ValueError("Explicit dedicated runtime and tree SHA required.")
    p=pathlib.Path(root)
    if not p.is_absolute() or p.as_posix()!=root or root.startswith("//") or ".." in p.parts or len(p.parts)<3 or p==pathlib.Path.home():
        raise ValueError("Select dedicated runtime directory.")
    with secure_files.directory_fd(p):pass
    exe=p/PROFILES[language][0]
    if exe.is_symlink() or not exe.is_file() or not os.access(exe,os.X_OK):
        raise ValueError("Required compiler missing.")
    if language=="bend2" and not (p/"bend2/base.bend").is_file():raise ValueError("Bend Base missing.")
    if language=="lobster" and not (p/"modules").is_dir():raise ValueError("Lobster modules missing.")
    return p,runtime_bundle.verified(p,expected)

def clean(step):
    return step["returncode"]==0 and not step["timeout"] and not step["output_incomplete"]

def check_pass(language,step):
    return clean(step) and (step["output"].strip()=="ALL PROOFS CHECK\nUse --verdict for mathematical validity." if language=="bend2" else step["output"]=="")

def run(value,*,root,expected_sha,confirm=False):
    if confirm is not True:raise ValueError("Explicit execution approval required.")
    spec=validate(value);lang=spec["language"];p,before=choose_bundle(lang,root,expected_sha);q.check_dependencies()
    entry,name=PROFILES[lang];raw=spec["source"].encode("utf-8")
    result={"status":"sandbox_unavailable","source_sha256":hashlib.sha256(raw).hexdigest(),"runtime_tree_sha256":expected_sha,"language":lang,"steps":[],"formal_proof_certified":False}
    with tempfile.TemporaryDirectory(prefix="glimmer-experimental-qa-") as directory:
        w=pathlib.Path(directory);(w/name).write_bytes(raw)
        def phase(argv,label,timeout):
            step=q.run_isolated(w,argv,adopted_bundle=p,writable=False,timeout=timeout,label=label)
            result["steps"].append(step);return step
        pre=phase(["/usr/bin/python3","-I","-B","-c",q.PREFLIGHT,os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],"sandbox_preflight",5)
        if not clean(pre) or pre["output"].strip()!="GLIMMER_SANDBOX_OK":return result
        exe="/opt/adopted-bundle/"+entry;src="/work/"+name
        if lang=="bend2":
            check=[exe,src,"--check-only"];execute=[exe,src]
        else:
            check=[exe,"--mir","--compile-only",src];execute=[exe,"--mir",src]
        checked=phase(check,"check",15)
        result["status"]="check_pass" if check_pass(lang,checked) else "check_failed_or_unconfirmed"
        if result["status"]=="check_pass" and spec["mode"]=="test":
            tested=phase(execute,"run",15)
            result["status"]="tests_pass" if clean(tested) and tested["output"]==spec["expected_stdout"] else "test_failed_or_unconfirmed"
        if (w/name).read_bytes()!=raw or choose_bundle(lang,root,expected_sha)!=(p,before):
            raise ValueError("Source or runtime changed; no result admitted.")
        return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime",required=True)
    parser.add_argument("--runtime-tree-sha256",required=True)
    parser.add_argument("--confirm-execution",required=True,action="store_true")
    args=parser.parse_args()
    try:
        raw=sys.stdin.buffer.read(100001)
        if len(raw)>100000:raise ValueError("Input too large.")
        result=run(model_profiles.parse_arguments(raw.decode("utf-8")),root=args.runtime,expected_sha=args.runtime_tree_sha256,confirm=args.confirm_execution)
        print(json.dumps(result,ensure_ascii=True));return 0 if result["status"] in ("check_pass","tests_pass") else 3
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError):
        print("Experimental QA refused or unavailable; no host fallback.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
