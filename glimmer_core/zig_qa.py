"""Fixed dependency-free Zig compile and isolated native execution."""
import argparse,hashlib,json,os,pathlib,re,sys,tempfile
from . import adopted_skills,code_qa as q,model_profiles,proof_qa,runtime_bundle,secure_files

def trusted(zig,sha):
    if not isinstance(sha,str) or not re.fullmatch(r"[a-f0-9]{64}",sha):raise ValueError("Pinned Zig tree digest required.")
    p=q.trusted_zig_toolchain(zig)
    if p is None:raise ValueError("Explicit Zig release required.")
    runtime_bundle.verified(p,sha,profile="zig");return p

def run(spec,*,zig,zig_sha,runner=q.run_isolated):
    if not isinstance(spec,dict) or set(spec)!={"source","expected_output"}:raise ValueError("Exact source and output required.")
    source=q.safe_text(spec["source"]).encode();expected=q.safe_text(spec["expected_output"],q.MAX_OUTPUT)
    if not source.strip():raise ValueError("Empty source.")
    zig=trusted(zig,zig_sha);q.check_dependencies()
    result={"status":"sandbox_unavailable","source_sha256":hashlib.sha256(source).hexdigest(),"steps":[]}
    def phase(work,args,label,**kw):
        s=runner(work,args,label=label,**kw);result["steps"].append(s);return s
    def preflight(work,label,**kw):
        r=phase(work,["/usr/bin/python3","-I","-B","-c",q.PREFLIGHT,os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],label,timeout=5,**kw)
        return proof_qa.clean(r) and r["output"].strip()=="GLIMMER_SANDBOX_OK"
    with tempfile.TemporaryDirectory(prefix="glimmer-zig-build-") as build,tempfile.TemporaryDirectory(prefix="glimmer-zig-run-") as execution:
        w=pathlib.Path(build);r=pathlib.Path(execution);(w/"main.zig").write_bytes(source)
        if not preflight(w,"zig-build-preflight",zig=zig):return result
        result["status"]="compile_failure"
        step=phase(w,["/opt/zig/zig","build-exe","/work/main.zig","-O","ReleaseSafe","-fstrip","-femit-bin=/work/program"],"zig-build",timeout=15,writable=True,zig=zig)
        if not proof_qa.clean(step):return result
        with secure_files.directory_fd(w) as fd:
            if secure_files.read_at(fd,"main.zig",q.MAX_SOURCE)!=source:raise ValueError("Input changed.")
        program,sha=adopted_skills.read_artifact(w,pathlib.PurePosixPath("program"))
        result["artifact_sha256"]=sha
        if not preflight(r,"zig-run-preflight",benchmark_program=program):return result
        step=phase(r,["/opt/benchmark-program"],"zig-run",timeout=5,benchmark_program=program)
        if adopted_skills.read_artifact(w,pathlib.PurePosixPath("program"))[1]!=sha:raise ValueError("Artifact changed.")
        with secure_files.directory_fd(w) as fd:
            if secure_files.read_at(fd,"main.zig",q.MAX_SOURCE)!=source:raise ValueError("Input changed.")
        trusted(str(zig),zig_sha)
        result["status"]="tests_pass" if proof_qa.clean(step) and step["output"]==expected else "test_failure"
        return result

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--zig",required=True);p.add_argument("--zig-sha",required=True)
    a=p.parse_args()
    try:
        raw=sys.stdin.buffer.read(1000001)
        if len(raw)>1000000:raise ValueError("Input too large.")
        result=run(model_profiles.parse_arguments(raw.decode()),zig=a.zig,zig_sha=a.zig_sha)
        print(json.dumps(result,ensure_ascii=True));return 0 if result["status"]=="tests_pass" else 3
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError):
        print("Zig QA unavailable or refused; no host fallback.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
