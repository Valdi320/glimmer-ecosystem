"""Measure standalone equivalent-output programs with isolated pinned Hyperfine."""
import argparse, hashlib, json, math, os, pathlib, statistics, sys, tempfile
from . import adopted_skills, code_qa, graphify_query, model_profiles, proof_qa, router, secure_files, structural_search
from .cli import bounded_input

RUNS=3
SCHEDULE=("baseline","optimized","optimized","baseline")

def validate(data):
    if not isinstance(data,dict) or set(data)!={"language","baseline","optimized","expected_output"}:
        raise ValueError("Specify language, two sources and independent expected output.")
    lang=data["language"]
    if not isinstance(lang,str) or lang not in ("rust","c","cpp"):
        raise ValueError("Supported standalone languages: Rust, C, C++.")
    for key in ("baseline","optimized"):
        code_qa.safe_text(data[key])
        if not data[key].strip() or router.contains_secret(data[key]):raise ValueError("Invalid source.")
    code_qa.safe_text(data["expected_output"],code_qa.MAX_OUTPUT)
    if router.contains_secret(data["expected_output"]):raise ValueError("Potentially sensitive output.")
    return data

def compile_args(lang,source,rust,zig=None):
    spec=code_qa.validate({"language":lang,"source":source,"mode":"test","cases":[{"stdin":"","expected_stdout":""}]})
    args,_=code_qa.commands(spec,rust,zig)
    if lang=="rust":args[args.index("-C")+1]="opt-level=3"
    else:args[args.index("-O1")]="-O3"
    return args

def binary_hash(path):
    if path.is_symlink() or not path.is_file() or not os.access(path,os.X_OK):
        raise ValueError("Compiled executable required.")
    with secure_files.directory_fd(path.parent) as fd:
        raw,st=secure_files.read_at(fd,path.name,code_qa.ARTIFACT_LIMIT,with_stat=True)
    if st.st_nlink!=1 or not raw.startswith(b"\x7fELF"):
        raise ValueError("Bounded ELF artifact required.")
    return hashlib.sha256(raw).hexdigest()

def observations(output):
    data=graphify_query.exact_json(output)
    if not isinstance(data,dict) or data.get("schema_version")!=2 or data.get("primary_metric")!="time_wall_clock":
        raise ValueError("Unsupported Hyperfine result schema.")
    meta=data.get("metadata")
    if not isinstance(meta,dict) or meta.get("hyperfine_version")!="2.0.0":
        raise ValueError("Expected reviewed Hyperfine 2.0.0.")
    results=data["results"]
    if not isinstance(results,list) or len(results)!=1 or results[0].get("command")!="/opt/benchmark-program":
        raise ValueError("Unexpected benchmark command.")
    mm=results[0]["measurements"]
    if not isinstance(mm,list) or len(mm)!=RUNS:
        raise ValueError("Unexpected measurement count.")
    times=[]
    for m in mm:
        if type(m.get("exit_code")) is not int or m["exit_code"]!=0:raise ValueError("Benchmark execution failed.")
        metric=m["time_wall_clock"];t=metric["value"]
        if metric["unit"]!="second" or type(t) not in (int,float) or not math.isfinite(t) or not 0<t<=10:
            raise ValueError("Invalid timing sample.")
        times.append(float(t))
    return times

def comparison(a,b):
    if len(a)!=2*RUNS or len(b)!=2*RUNS:raise ValueError("Incomplete paired measurement.")
    am,bm=statistics.median(a),statistics.median(b)
    verdict="inconclusive"
    if min(a)>max(b) and am/bm>=1.05:verdict="optimized_faster_in_observed_samples"
    elif min(b)>max(a) and bm/am>=1.05:verdict="baseline_faster_in_observed_samples"
    measures=lambda v:{"samples_ms":[round(x*1000,6) for x in v],"median_ms":statistics.median(v)*1000,
                       "min_ms":min(v)*1000,"max_ms":max(v)*1000,"stdev_ms":statistics.stdev(v)*1000}
    return {"baseline":measures(a),"optimized":measures(b),"median_ratio_baseline_over_optimized":am/bm,
            "verdict":verdict,"production_speedup_certified":False}

def run(data,*,hyperfine,expected_sha,rust_toolchain=None,zig_toolchain=None,confirm=False,runner=code_qa.run_isolated):
    if confirm is not True:raise ValueError("Explicit local compile and execution approval required.")
    data=validate(data);lang=data["language"]
    tool=structural_search.trusted(hyperfine,expected_sha)
    if rust_toolchain is not None and lang!="rust":raise ValueError("Rust toolchain only for Rust.")
    rust=code_qa.trusted_rust_toolchain(rust_toolchain)
    if zig_toolchain is not None and lang not in ('c','rust'):raise ValueError('Zig linked C++ remains unconfirmed.')
    zig=code_qa.trusted_zig_toolchain(zig_toolchain)
    code_qa.check_dependencies()
    with tempfile.TemporaryDirectory(prefix="glimmer-benchmark-") as directory:
        root=pathlib.Path(directory);empty=root/"empty";empty.mkdir(mode=0o700)
        paths={};hashes={};source_hashes={}
        for name in ("baseline","optimized"):
            work=root/name;work.mkdir(mode=0o700)
            source=data[name].encode("utf-8");src=work/code_qa.SOURCES[lang];src.write_bytes(source)
            if zig and lang=="rust":
                shim=work/"zig-linker";shim.write_text(code_qa.ZIG_LINKER,encoding="utf-8");shim.chmod(0o700)
            pre=runner(work,["/usr/bin/python3","-I","-B","-c",code_qa.PREFLIGHT,
                            os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],
                       timeout=5,rust=rust,zig=zig,label="benchmark-compile-preflight")
            if not proof_qa.clean(pre) or pre["output"].strip()!="GLIMMER_SANDBOX_OK":
                raise ValueError("Sandbox unavailable.")
            result=runner(work,compile_args(lang,data[name],rust,zig),timeout=20,writable=True,rust=rust,zig=zig,label="benchmark-compile-"+name)
            if not proof_qa.clean(result):return {"status":"compile_unconfirmed","variant":name,"timing_performed":False}
            with secure_files.directory_fd(work) as fd:
                if secure_files.read_at(fd,src.name,code_qa.MAX_SOURCE)!=source:raise ValueError("Compilation changed source.")
            path=work/"program";paths[name]=path;hashes[name]=binary_hash(path);source_hashes[name]=hashlib.sha256(source).hexdigest()
        def verify_binary(name):
            if binary_hash(paths[name])!=hashes[name]:raise ValueError("Compiled artifact changed.")
            structural_search.trusted(hyperfine,expected_sha)
        def output_ok(name):
            verify_binary(name)
            r=runner(empty,["/opt/benchmark-program"],timeout=5,benchmark_program=paths[name],label="benchmark-output-"+name)
            verify_binary(name)
            return proof_qa.clean(r) and r["output"]==data["expected_output"]
        # The preflight covers both fixed read-only mounts, no project or input source in timing sandbox.
        for name in ("baseline","optimized"):
            pre=runner(empty,["/usr/bin/python3","-I","-B","-c",code_qa.PREFLIGHT,
                             os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],
                       timeout=5,adopted=tool,benchmark_program=paths[name],label="benchmark-run-preflight")
            if not proof_qa.clean(pre) or pre["output"].strip()!="GLIMMER_SANDBOX_OK":
                raise ValueError("Benchmark sandbox unavailable.")
            if not output_ok(name) or not output_ok(name):
                return {"status":"output_not_verified","variant":name,"timing_performed":False}
        samples={"baseline":[],"optimized":[]}
        for name in SCHEDULE:
            verify_binary(name)
            r=runner(empty,["/opt/adopted-binary","--style","none","--shell","none","--warmup","1",
                            "--runs",str(RUNS),"--export-json","/dev/stdout","/opt/benchmark-program"],
                     timeout=15,adopted=tool,benchmark_program=paths[name],label="benchmark-timing-"+name)
            verify_binary(name)
            if not proof_qa.clean(r):return {"status":"timing_unconfirmed","variant":name,"timing_performed":True}
            samples[name].extend(observations(r["output"]))
        for name in paths:
            if not output_ok(name):
                return {"status":"post_timing_output_not_verified","variant":name,"timing_performed":True}
        return {"status":"measured","timing_performed":True,"schedule":list(SCHEDULE),"hyperfine_sha256":expected_sha,
                "source_sha256":source_hashes,"artifact_sha256":hashes,"same_expected_output_before_after":True,
                "combined_stdout_stderr_checked":True,"output_sha256":hashlib.sha256(data["expected_output"].encode()).hexdigest(),
                "semantic_equivalence_certified":False,"network_enabled":False,"production_actions_executed":False,
                "comparison":comparison(samples["baseline"],samples["optimized"])}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hyperfine",required=True);parser.add_argument("--expected-sha",required=True)
    parser.add_argument("--rust-toolchain");parser.add_argument("--zig-toolchain");parser.add_argument("--confirm",action="store_true",required=True)
    a=parser.parse_args()
    try:
        data=model_profiles.parse_arguments(bounded_input(200000))
        result=run(data,hyperfine=a.hyperfine,expected_sha=a.expected_sha,rust_toolchain=a.rust_toolchain,zig_toolchain=a.zig_toolchain,confirm=a.confirm)
        print(json.dumps(result,ensure_ascii=True));return 0 if result["status"]=="measured" else 3
    except (ValueError,OSError,RuntimeError,TypeError,KeyError,UnicodeError,RecursionError,OverflowError):
        print("Benchmark refused or unconfirmed; no production files changed.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
