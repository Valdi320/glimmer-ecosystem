"""Fixed dependency-free Koka compile and separate exact native-output QA."""
import argparse
import hashlib
import json
import os
import pathlib
import re
import sys
import tempfile
from . import adopted_skills, code_qa as q, model_profiles, odin_qa, proof_qa, runtime_bundle, secure_files

def validate(spec):
    if not isinstance(spec,dict) or set(spec)!={"source","mode","expected_stdout"}:raise ValueError("Explicit source, mode and expected stdout required.")
    source=q.safe_text(spec["source"],32000)
    if not source.strip() or re.search(r"\b(?:import|extern|include|module)\b",source):
        raise ValueError("Standalone Koka with implicit standard prelude only.")
    mode=spec["mode"]
    if mode=="check":
        if spec["expected_stdout"] is not None:raise ValueError("No oracle for compile-only mode.")
    elif mode=="test":q.safe_text(spec["expected_stdout"],8000)
    else:raise ValueError("Unsupported mode.")
    return spec

def tool_roots(koka,koka_sha,linker,linker_sha):
    p=odin_qa.trusted(koka,"bin/koka",koka_sha)
    l=odin_qa.trusted(linker,"bin/ld.lld",linker_sha)
    if p==l or p in l.parents or l in p.parents:raise ValueError("Separate dedicated compiler and linker directories required.")
    if not (p/"share/koka").is_dir() or not (p/"lib/koka").is_dir():
        raise ValueError("Koka standard runtime incomplete.")
    if not (q.SYSTEM/"gcc").is_file() or not os.access(q.SYSTEM/"gcc",os.X_OK):
        raise RuntimeError("System GCC is required.")
    return p,l

def run(spec,*,koka,koka_sha,linker,linker_sha,confirm=False):
    if confirm is not True:raise ValueError("Explicit execution approval required.")
    spec=validate(spec);source=spec["source"].encode("utf-8")
    p,l=tool_roots(koka,koka_sha,linker,linker_sha)
    before=(runtime_bundle.verified(p,koka_sha),runtime_bundle.verified(l,linker_sha))
    q.check_dependencies();result={"status":"sandbox_unavailable","source_sha256":hashlib.sha256(source).hexdigest(),"runtime_tree_sha256":koka_sha,"linker_tree_sha256":linker_sha,"steps":[]}
    def phase(work,args,label,**kw):
        s=q.run_isolated(work,args,label=label,**kw);result["steps"].append(s);return s
    def preflight(work,label,**mounts):
        s=phase(work,["/usr/bin/python3","-I","-B","-c",q.PREFLIGHT,os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],label,timeout=5,**mounts)
        return proof_qa.clean(s) and s["output"].strip()=="GLIMMER_SANDBOX_OK"
    with tempfile.TemporaryDirectory(prefix="glimmer-koka-build-") as build,tempfile.TemporaryDirectory(prefix="glimmer-koka-run-") as execution:
        w=pathlib.Path(build);r=pathlib.Path(execution);(w/"main.kk").write_bytes(source)
        mounts={"adopted_bundle":p,"clang_toolchain":l}
        if not preflight(w,"koka-build-preflight",**mounts):return result
        result["status"]="compile_failed_or_unconfirmed"
        # One job, optimized/no debug limits intermediate artifacts without raising caps.
        args=["/opt/adopted-bundle/bin/koka","--console=raw","--jobs=1","--verbose=0","--no-debug","--optimize=2","--cc=/usr/bin/gcc","--cclinkopts=-fuse-ld=lld","-c","--output=/work/program","main.kk"]
        step=phase(w,args,"koka-compile",timeout=20,writable=True,**mounts)
        if not proof_qa.clean(step):return result
        with secure_files.directory_fd(w) as fd:
            if secure_files.read_at(fd,"main.kk",32000)!=source:raise ValueError("Input changed.")
        program,sha=adopted_skills.read_artifact(w,pathlib.PurePosixPath("program"))
        result["artifact_sha256"]=sha
        result["status"]="check_pass"
        if spec["mode"]=="test":
            result["status"]="sandbox_unavailable"
            if not preflight(r,"koka-run-preflight",benchmark_program=program):return result
            step=phase(r,["/opt/benchmark-program"],"koka-run",timeout=5,benchmark_program=program)
            result["status"]="tests_pass" if proof_qa.clean(step) and step["output"]==spec["expected_stdout"] else "test_failed_or_unconfirmed"
        if adopted_skills.read_artifact(w,pathlib.PurePosixPath("program"))[1]!=sha:raise ValueError("Artifact changed.")
        with secure_files.directory_fd(w) as fd:
            if secure_files.read_at(fd,"main.kk",32000)!=source:raise ValueError("Input changed.")
        if tool_roots(koka,koka_sha,linker,linker_sha)!=(p,l) or (runtime_bundle.verified(p,koka_sha),runtime_bundle.verified(l,linker_sha))!=before:
            raise ValueError("Toolchain changed.")
        return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("koka","koka-sha","linker","linker-sha"):parser.add_argument("--"+name,required=True)
    parser.add_argument("--confirm-execution",required=True,action="store_true")
    args=parser.parse_args()
    try:
        raw=sys.stdin.buffer.read(100001)
        if len(raw)>100000:raise ValueError("Oversized input.")
        result=run(model_profiles.parse_arguments(raw.decode("utf-8")),koka=args.koka,koka_sha=args.koka_sha,linker=args.linker,linker_sha=args.linker_sha,confirm=args.confirm_execution)
        print(json.dumps(result,ensure_ascii=True));return 0 if result["status"] in ("check_pass","tests_pass") else 3
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError):
        print("Koka QA unavailable or refused; no host fallback.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
