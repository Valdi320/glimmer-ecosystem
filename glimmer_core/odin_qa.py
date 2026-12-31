"""Fixed dependency-free Odin compile and isolated native execution."""
import argparse,hashlib,json,os,pathlib,re,sys,tempfile
from . import adopted_skills,code_qa as q,model_profiles,proof_qa,runtime_bundle,secure_files

def trusted(root,entry,sha):
    p=pathlib.Path(root)
    if not p.is_absolute() or ".." in p.parts or len(p.parts)<3 or not re.fullmatch(r"[a-f0-9]{64}",sha):
        raise ValueError("Dedicated pinned toolchain directory required.")
    with secure_files.directory_fd(p):pass
    if p.resolve()==pathlib.Path.home().resolve() or p in (pathlib.Path("/usr/lib"),pathlib.Path("/usr/local"),pathlib.Path("/var/home")):
        raise ValueError("Select dedicated compiler directory, not general system or home.")
    adopted_skills.trusted_binary(str(p/entry))
    runtime_bundle.verified(p,sha)
    return p

def run(spec,*,odin,odin_sha,clang,clang_sha,runner=q.run_isolated):
    if not isinstance(spec,dict) or set(spec)!={"source","expected_stdout"}:raise ValueError("Exact source and output required.")
    source=q.safe_text(spec["source"]).encode();expected=q.safe_text(spec["expected_stdout"],q.MAX_OUTPUT)
    if not source.strip():raise ValueError("Empty source.")
    odin=trusted(odin,"odin",odin_sha);clang=trusted(clang,"bin/clang",clang_sha)
    if odin==clang or odin in clang.parents or clang in odin.parents:raise ValueError("Separate dedicated compiler directories required.")
    q.check_dependencies();result={"status":"sandbox_unavailable","source_sha256":hashlib.sha256(source).hexdigest(),"steps":[]}
    def phase(work,args,label,**kw):
        s=runner(work,args,label=label,**kw);result["steps"].append(s);return s
    def preflight(work,label,**kw):
        r=phase(work,["/usr/bin/python3","-I","-B","-c",q.PREFLIGHT,os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],label,timeout=5,**kw)
        return proof_qa.clean(r) and r["output"].strip()=="GLIMMER_SANDBOX_OK"
    with tempfile.TemporaryDirectory(prefix="glimmer-odin-build-") as build,tempfile.TemporaryDirectory(prefix="glimmer-odin-run-") as execution:
        w=pathlib.Path(build);r=pathlib.Path(execution);(w/"main.odin").write_bytes(source)
        if not preflight(w,"odin-build-preflight",adopted_bundle=odin,clang_toolchain=clang):return result
        result["status"]="compile_failure"
        step=phase(w,["/opt/adopted-bundle/odin","build","/work/main.odin","-file","-out:/work/program"],"odin-build",timeout=15,writable=True,adopted_bundle=odin,clang_toolchain=clang)
        if not proof_qa.clean(step):return result
        with secure_files.directory_fd(w) as fd:
            if secure_files.read_at(fd,"main.odin",q.MAX_SOURCE)!=source:raise ValueError("Input changed.")
        program,sha=adopted_skills.read_artifact(w,pathlib.PurePosixPath("program"))
        result["artifact_sha256"]=sha
        if not preflight(r,"odin-run-preflight",benchmark_program=program):return result
        step=phase(r,["/opt/benchmark-program"],"odin-run",timeout=5,benchmark_program=program)
        if adopted_skills.read_artifact(w,pathlib.PurePosixPath("program"))[1]!=sha:raise ValueError("Artifact changed.")
        with secure_files.directory_fd(w) as fd:
            if secure_files.read_at(fd,"main.odin",q.MAX_SOURCE)!=source:raise ValueError("Input changed.")
        trusted(str(odin),"odin",odin_sha);trusted(str(clang),"bin/clang",clang_sha)
        result["status"]="tests_pass" if proof_qa.clean(step) and step["output"]==expected else "test_failure"
        return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("odin","odin-sha","clang","clang-sha"):p.add_argument("--"+name,required=True)
    a=p.parse_args()
    try:
        raw=sys.stdin.buffer.read(1000001)
        if len(raw)>1000000:raise ValueError("Input too large.")
        result=run(model_profiles.parse_arguments(raw.decode()),odin=a.odin,odin_sha=a.odin_sha,clang=a.clang,clang_sha=a.clang_sha)
        print(json.dumps(result,ensure_ascii=True));return 0 if result["status"]=="tests_pass" else 3
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError):
        print("Odin QA unavailable or refused; no host fallback.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
