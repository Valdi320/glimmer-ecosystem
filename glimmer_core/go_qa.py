"""One-file offline Go library compile or executable test with explicit trusted toolchain."""
import argparse
import hashlib
import json
import os
import pathlib
import re
import sys
import tempfile
from . import code_qa as q, model_profiles, secure_files

def validate(data):
    if not isinstance(data,dict) or not {"source","mode"}<=set(data)<={"source","mode","cases","timeout"}:
        raise ValueError("Invalid Go specification.")
    mode=data["mode"];source=q.safe_text(data["source"]);timeout=data.get("timeout",5);cases=data.get("cases",[])
    if not source.strip() or mode not in ("compile","test") or type(timeout) is not int or not 1<=timeout<=q.MAX_TIMEOUT or not isinstance(cases,list) or len(cases)>q.MAX_CASES or (mode=="test" and not cases) or (mode=="compile" and cases):
        raise ValueError("Invalid source, mode or cases.")
    for row in cases:
        if not isinstance(row,dict) or set(row)!={"stdin","expected_stdout"}:raise ValueError("Invalid oracle.")
        q.safe_text(row["stdin"],q.MAX_INPUT);q.safe_text(row["expected_stdout"],q.MAX_OUTPUT)
    return dict(data,timeout=timeout,cases=cases)

def trusted_go(path):
    if not isinstance(path,str) or not 1<=len(path)<=4096:raise ValueError("Explicit Go toolchain required.")
    p=pathlib.Path(path)
    if not p.is_absolute() or ".." in p.parts or not re.fullmatch(r"go(?:[0-9]+\.[0-9]+(?:\.[0-9]+)?|[-_][a-zA-Z0-9_.-]+)?",p.name):raise ValueError("Explicit Go release directory required.")
    with secure_files.directory_fd(p):
        for component in ("bin","pkg","src"):
            f=p/component
            if f.is_symlink() or not f.is_dir():raise ValueError("Invalid Go release structure.")
        exe=p/"bin/go"
        if exe.is_symlink() or not exe.is_file() or not os.access(exe,os.X_OK):raise ValueError("Invalid Go executable.")
    return p

def success(step):
    return step["returncode"]==0 and not step["timeout"] and not step["output_incomplete"]

def run(spec,*,go,compile_seconds=20):
    spec=validate(spec);release=trusted_go(go)
    if type(compile_seconds) is not int or not 10<=compile_seconds<=20:raise ValueError("Invalid compilation cap.")
    q.check_dependencies();src=spec["source"].encode()
    result={"status":"sandbox_unavailable","source_sha256":hashlib.sha256(src).hexdigest(),"steps":[],"cases":[]}
    with tempfile.TemporaryDirectory(prefix="glimmer-go-qa-") as name:
        work=pathlib.Path(name);(work/"main.go").write_bytes(src)
        def phase(argv,label,timeout,*,write=False,stdin="",include_go=True):
            step=q.run_isolated(work,argv,stdin=stdin,timeout=timeout,writable=write,go=release if include_go else None,label=label)
            result["steps"].append(step);return step
        pre=phase(["/usr/bin/python3","-I","-B","-c",q.PREFLIGHT,os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],"sandbox_preflight",5)
        if not success(pre) or pre["output"].strip()!="GLIMMER_SANDBOX_OK":return result
        result["status"]="compile_error_or_infrastructure_failure"
        # Compile and test modes both use Go build. No project configuration,
        # downloads, persistent/shared cache or go run.
        if not success(phase(["/opt/go/bin/go","build","-p=1","-trimpath","-buildvcs=false","-o","/work/program","main.go"],"compile",compile_seconds,write=True)):return result
        binary=work/"program"
        if binary.is_symlink() or not binary.is_file() or not 1<=binary.stat().st_size<=q.ARTIFACT_LIMIT:return result
        result["status"]="compile_pass"
        if spec["mode"]=="compile":return result
        for i,case in enumerate(spec["cases"],1):
            step=phase(["/work/program"],"case_"+str(i),spec["timeout"],stdin=case["stdin"],include_go=False)
            result["cases"].append({"case":i,"passed":success(step) and step["output"]==case["expected_stdout"]})
        result["status"]="tests_pass" if all(x["passed"] for x in result["cases"]) else "test_failure_or_infrastructure_failure"
        return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--go",required=True)
    parser.add_argument("--compile-seconds",type=int,default=20)
    args=parser.parse_args()
    try:
        raw=sys.stdin.buffer.read(1_000_001)
        if len(raw)>1_000_000:raise ValueError("Input too large.")
        result=run(model_profiles.parse_arguments(raw.decode("utf-8")),go=args.go,compile_seconds=args.compile_seconds)
        print(json.dumps(result,ensure_ascii=True));return 0 if result["status"] in ("compile_pass","tests_pass") else 3
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError):
        print("Go QA unavailable or refused; no host fallback.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
