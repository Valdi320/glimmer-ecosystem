"""Fixed offline Roc type-check and pure expectation QA with a pinned executable."""
import argparse
import hashlib
import json
import os
import pathlib
import re
import stat
import sys
import tempfile
from . import code_qa as q, model_profiles, secure_files, runtime_bundle

MAX_ROC_BINARY=320*1024*1024
MODULE=re.compile(r"[A-Z][A-Za-z0-9_]{0,40}\Z")
HASH=re.compile(r"[a-f0-9]{64}\Z")
# An intentionally narrow standalone profile, not a complete Roc parser.
FORBIDDEN=re.compile(r"\b(?:app|platform|package|module|import|expect)\b")

def fingerprint(binary,expected):
    if not isinstance(binary,str) or not isinstance(expected,str) or not HASH.fullmatch(expected):
        raise ValueError("Explicit Roc executable and digest required.")
    p=pathlib.Path(binary)
    if not p.is_absolute() or p.as_posix()!=binary or ".." in p.parts or p.name!="roc":
        raise ValueError("Select the explicit real Roc executable.")
    with secure_files.directory_fd(p.parent) as parent:
        st=os.stat(p.name,dir_fd=parent,follow_symlinks=False)
        if not stat.S_ISREG(st.st_mode) or not 1<=st.st_size<=MAX_ROC_BINARY or not st.st_mode&0o111:
            raise ValueError("Invalid Roc executable.")
        identity=runtime_bundle.identity(st)
    if runtime_bundle.digest_file(p,identity).hex()!=expected:raise ValueError("Roc executable digest mismatch.")
    return p,identity

def validate(value):
    if not isinstance(value,dict) or set(value)!={"module","source","mode","expectations"}:
        raise ValueError("Explicit module, source, mode and expectations required.")
    module=value["module"];source=q.safe_text(value["source"],32000);mode=value["mode"];expectations=value["expectations"]
    if not isinstance(module,str) or not MODULE.fullmatch(module) or not source.strip() or FORBIDDEN.search(source) or not re.search(r"(?m)^"+re.escape(module)+r"\s*:(?:=)?\s*\S",source):
        raise ValueError("Select one standalone headerless Roc type module; no imports or embedded tests.")
    if mode not in ("check","test") or not isinstance(expectations,list) or len(expectations)>32 or (mode=="check" and expectations) or (mode=="test" and not expectations):
        raise ValueError("Check accepts no expectations; test needs 1–32 explicit expectations.")
    for expr in expectations:
        if not q.safe_text(expr,1000).strip() or any(ch in expr for ch in "\r\n#") or FORBIDDEN.search(expr):
            raise ValueError("Each expected expression must be one standalone line.")
    if len(set(expectations))!=len(expectations):raise ValueError("Duplicate expectations.")
    return value

def clean(step):
    return step["returncode"]==0 and not step["timeout"] and not step["output_incomplete"]

def classify(step,module,mode,count):
    if not clean(step):return "failed_or_unconfirmed"
    output=step["output"].strip()
    if mode=="check":
        return "check_pass" if re.fullmatch(r"No errors found in [0-9.]+\s*(?:ms|s) for "+re.escape(module)+r"\.roc",output) else "failed_or_unconfirmed"
    match=re.fullmatch(r"All \(([0-9]+)\) tests passed in [0-9.]+\s*(?:ms|s)\.",output)
    return "tests_pass" if match and count>0 and int(match.group(1))==count else "failed_or_unconfirmed"

def run(value,*,binary,expected_sha,confirm=False):
    if confirm is not True:raise ValueError("Explicit execution approval required.")
    spec=validate(value);p,identity=fingerprint(binary,expected_sha);q.check_dependencies()
    source=spec["source"]
    material=(source.rstrip()+"\n"+"".join("expect "+expr+"\n" for expr in spec["expectations"])).encode("utf-8")
    result={"status":"sandbox_unavailable","source_sha256":hashlib.sha256(source.encode()).hexdigest(),"expectations_sha256":hashlib.sha256(json.dumps(spec["expectations"],ensure_ascii=True,separators=(",",":")).encode()).hexdigest(),"runtime_sha256":expected_sha,"expected_count":len(spec["expectations"]),"steps":[]}
    with tempfile.TemporaryDirectory(prefix="glimmer-roc-") as directory:
        w=pathlib.Path(directory);name=spec["module"]+".roc"
        (w/name).write_bytes(material)
        def phase(argv,label,timeout):
            step=q.run_isolated(w,argv,timeout=timeout,adopted=p,writable=False,label=label)
            result["steps"].append(step);return step
        pre=phase(["/usr/bin/python3","-I","-B","-c",q.PREFLIGHT,os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],"sandbox_preflight",5)
        if not clean(pre) or pre["output"].strip()!="GLIMMER_SANDBOX_OK":return result
        version=phase(["/opt/adopted-binary","--version"],"roc_version",5)
        if not clean(version) or not re.fullmatch(r"Roc compiler version [A-Za-z0-9._+-]{1,100}",version["output"].strip()):return result
        result["runtime_version"]=version["output"].strip()
        argv=["/opt/adopted-binary",spec["mode"],"/work/"+name,"--no-cache","--jobs=1"]
        if spec["mode"]=="test":argv+=["--opt=interpreter","--pure=only"]
        step=phase(argv,"roc_"+spec["mode"],15)
        result["status"]=classify(step,spec["module"],spec["mode"],len(spec["expectations"]))
        if (w/name).read_bytes()!=material or fingerprint(binary,expected_sha)!=(p,identity):
            raise ValueError("Source or runtime changed; no result admitted.")
        return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--roc",required=True)
    parser.add_argument("--roc-sha256",required=True)
    parser.add_argument("--confirm-execution",required=True,action="store_true")
    args=parser.parse_args()
    try:
        raw=sys.stdin.buffer.read(100001)
        if len(raw)>100000:raise ValueError("Oversized input.")
        result=run(model_profiles.parse_arguments(raw.decode("utf-8")),binary=args.roc,expected_sha=args.roc_sha256,confirm=args.confirm_execution)
        print(json.dumps(result,ensure_ascii=True));return 0 if result["status"] in ("check_pass","tests_pass") else 3
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError):
        print("Roc QA unavailable or refused; no host fallback.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
