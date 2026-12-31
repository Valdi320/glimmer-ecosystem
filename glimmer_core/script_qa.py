"""One-file offline Node JavaScript and native TypeScript QA, no package manager."""
import argparse
import hashlib
import json
import os
import pathlib
import re
import sys
import tempfile
from . import code_qa as q, model_profiles, secure_files

def validate(spec):
    if not isinstance(spec,dict) or not {"language","source","mode"}<=set(spec)<={"language","source","mode","cases","timeout"}:
        raise ValueError("Invalid source specification.")
    lang=spec["language"];mode=spec["mode"]
    if lang not in ("javascript","typescript") or mode not in ("compile","test") or not q.safe_text(spec["source"]).strip():
        raise ValueError("Invalid language or source.")
    timeout=spec.get("timeout",5);cases=spec.get("cases",[])
    if type(timeout) is not int or not 1<=timeout<=q.MAX_TIMEOUT or not isinstance(cases,list) or len(cases)>q.MAX_CASES or (mode=="test" and not cases) or (mode=="compile" and cases):
        raise ValueError("Invalid test cases or time.")
    for case in cases:
        if not isinstance(case,dict) or set(case)!={"stdin","expected_stdout"}:raise ValueError("Invalid test case.")
        q.safe_text(case["stdin"],q.MAX_INPUT);q.safe_text(case["expected_stdout"],q.MAX_OUTPUT)
    return dict(spec,timeout=timeout,cases=cases)

def explicit(path):
    if not isinstance(path,str) or not 1<=len(path)<=4096:raise ValueError("Explicit path required.")
    p=pathlib.Path(path)
    if not p.is_absolute() or ".." in p.parts:raise ValueError("Absolute explicit path required.")
    return p

def trusted_node(path):
    p=explicit(path)
    with secure_files.directory_fd(p.parent):
        if p.name!="node" or p.is_symlink() or not p.is_file() or not os.access(p,os.X_OK):raise ValueError("Explicit trusted Node executable required.")
    return p

def trusted_typescript(path):
    p=explicit(path)
    if not re.fullmatch(r"typescript(?:[-_.][a-zA-Z0-9_.-]+)?",p.name):raise ValueError("Explicit native TypeScript release directory required.")
    with secure_files.directory_fd(p):
        lib=p/"lib";exe=lib/"tsc"
        if lib.is_symlink() or not lib.is_dir() or exe.is_symlink() or not exe.is_file() or not os.access(exe,os.X_OK) or not (lib/"lib.es2022.d.ts").is_file():raise ValueError("Native tsc and libraries required.")
    return p

def success(step):
    return step["returncode"]==0 and not step["timeout"] and not step["output_incomplete"]

def run(spec,*,node,typescript=None,compile_seconds=10):
    spec=validate(spec)
    if type(compile_seconds) is not int or not 10<=compile_seconds<=20:raise ValueError("Invalid explicit compile cap.")
    node=trusted_node(node)
    if (spec["language"]=="typescript")!=(typescript is not None):raise ValueError("Native TypeScript required only for TypeScript.")
    ts=trusted_typescript(typescript) if typescript is not None else None
    q.check_dependencies();source=spec["source"].encode("utf-8")
    result={"status":"sandbox_unavailable","source_sha256":hashlib.sha256(source).hexdigest(),"steps":[],"cases":[]}
    with tempfile.TemporaryDirectory(prefix="glimmer-script-") as name:
        work=pathlib.Path(name)
        filename="main.ts" if ts else "main.js"
        (work/filename).write_bytes(source)
        def phase(argv,label,timeout,*,write=False,include_ts=False,stdin=""):
            step=q.run_isolated(work,argv,stdin=stdin,timeout=timeout,writable=write,node=node,typescript=ts if include_ts else None,label=label)
            result["steps"].append(step);return step
        pre=phase(["/usr/bin/python3","-I","-B","-c",q.PREFLIGHT,os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],"sandbox_preflight",5,include_ts=bool(ts))
        if not success(pre) or pre["output"].strip()!="GLIMMER_SANDBOX_OK":return result
        result["status"]="compile_error_or_infrastructure_failure"
        if ts:
            argv=["/opt/typescript/lib/tsc","--strict","--noEmitOnError","--target","ES2022","--module","commonjs","--pretty","false","--noResolve","--typeRoots","/tmp/no-types","--outDir","/work/out","main.ts"]
            if not success(phase(argv,"typescript_check_emit",compile_seconds,write=True,include_ts=True)):return result
            emitted=work/"out"/"main.js"
            if emitted.is_symlink() or emitted.parent.is_symlink() or not emitted.is_file() or not 1<=emitted.stat().st_size<=q.ARTIFACT_LIMIT:return result
            executed="/work/out/main.js"
        else:
            executed="/work/main.js"
            if not success(phase(["/opt/node","--check",executed],"javascript_syntax",compile_seconds)):return result
        result["status"]="compile_pass"
        if spec["mode"]=="compile":return result
        for i,case in enumerate(spec["cases"],1):
            step=phase(["/opt/node","--no-addons",executed],"case_"+str(i),spec["timeout"],stdin=case["stdin"])
            result["cases"].append({"case":i,"passed":success(step) and step["output"]==case["expected_stdout"]})
        result["status"]="tests_pass" if all(x["passed"] for x in result["cases"]) else "test_failure_or_infrastructure_failure"
        return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node",required=True)
    parser.add_argument("--typescript")
    parser.add_argument("--compile-seconds",type=int,default=10)
    args=parser.parse_args()
    try:
        raw=sys.stdin.buffer.read(1_000_001)
        if len(raw)>1_000_000:raise ValueError("Input too large.")
        result=run(model_profiles.parse_arguments(raw.decode("utf-8")),node=args.node,typescript=args.typescript,compile_seconds=args.compile_seconds)
        print(json.dumps(result,ensure_ascii=True));return 0 if result["status"] in ("compile_pass","tests_pass") else 3
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError):
        print("Script QA unavailable or refused; no host fallback.",file=sys.stderr);return 2
if __name__=="__main__":sys.exit(main())
