"""Function-level Criterion observations after independent output checks."""
import argparse,hashlib,json,math,os,pathlib,re,statistics,sys,tempfile
from . import adopted_skills,code_qa as q,model_profiles,proof_qa,runtime_bundle,secure_files,proptest_qa as p,router

CRATES=set("criterion serde_json oorandom itertools anes num_traits clap serde tinytemplate ciborium regex cast criterion_plot walkdir same_file either regex_automata regex_syntax ciborium_ll ciborium_io serde_core half cfg_if zerocopy zmij itoa memchr clap_builder clap_lex anstyle".split())
MACRO=re.compile(r"lib(zerocopy_derive|serde_derive)-[a-f0-9]{16}\.so")
SAMPLES=10
ORDER=(("baseline","candidate"),("candidate","baseline"))

def validate(spec):
    if not isinstance(spec,dict) or set(spec)!={"baseline","candidate","cases","benchmark_input"}:raise ValueError("Two sources, independent cases and measured input required.")
    for key in ("baseline","candidate"):
        if not q.safe_text(spec[key],32000).strip() or router.contains_secret(spec[key]):raise ValueError("Invalid source.")
    cases=spec["cases"]
    def integer(x):return type(x) is int and -(2**63)+1<=x<=2**63-1
    if not isinstance(cases,list) or not 1<=len(cases)<=16 or any(not isinstance(c,dict) or set(c)!={"input","expected"} or not integer(c["input"]) or not integer(c["expected"]) for c in cases):raise ValueError("One to sixteen explicit integer cases required.")
    if len({c["input"] for c in cases})!=len(cases) or not integer(spec["benchmark_input"]) or spec["benchmark_input"] not in {c["input"] for c in cases}:raise ValueError("Measured input must have a unique independent expected value.")
    return spec

def bundle(root,expected):
    if not isinstance(root,str) or not isinstance(expected,str) or not re.fullmatch(r"[a-f0-9]{64}",expected):raise ValueError("Explicit pinned library bundle required.")
    t=pathlib.Path(root)
    if not t.is_absolute() or t.as_posix()!=root or root.startswith("//") or ".." in t.parts or len(t.parts)<3 or t==pathlib.Path.home():raise ValueError("Dedicated library directory required.")
    snap=runtime_bundle.verified(t,expected);found={};macros=set()
    for name,_ in snap[2]:
        match=p.LIB.fullmatch(name);m=MACRO.fullmatch(name)
        if match and match[1] in CRATES and match[1] not in found:found[match[1]]=name
        elif m and m[1] not in macros:macros.add(m[1])
        else:raise ValueError("Unexpected library bundle file.")
    if snap[1] or set(found)!=CRATES or "serde_derive" not in macros:raise ValueError("Incomplete or unexpected Criterion library set.")
    return t,snap,found["criterion"]

def harness(spec):
    tests="".join(f"assert_eq!(baseline::evaluate({c['input']}i64),{c['expected']}i64); assert_eq!(candidate::evaluate({c['input']}i64),{c['expected']}i64);\n" for c in spec["cases"])
    text="""mod baseline;
mod candidate;
use criterion::Criterion;
use std::{time::Duration,path::Path,hint::black_box};
fn verify() {
CASES
}
fn main() {
 verify();
 let mode=std::env::args().nth(1).unwrap_or_default();
 if mode=="verify" { println!("GLIMMER_CRITERION_VERIFY COUNT"); return; }
 let mut c = Criterion::default().without_plots().with_output_color(false).sample_size(10).warm_up_time(Duration::from_millis(500)).measurement_time(Duration::from_secs(1)).output_directory(Path::new("/work/criterion-results"));
 if mode=="ab" {
 c.bench_function("baseline", |b| b.iter(|| black_box(baseline::evaluate(black_box(INPUTi64)))));
 c.bench_function("candidate", |b| b.iter(|| black_box(candidate::evaluate(black_box(INPUTi64)))));
 } else if mode=="ba" {
 c.bench_function("candidate", |b| b.iter(|| black_box(candidate::evaluate(black_box(INPUTi64)))));
 c.bench_function("baseline", |b| b.iter(|| black_box(baseline::evaluate(black_box(INPUTi64)))));
 } else { std::process::exit(2); }
 verify();
 println!("GLIMMER_CRITERION_DONE COUNT");
}
"""
    return text.replace("CASES",tests).replace("COUNT",str(len(spec["cases"]))).replace("INPUT",str(spec["benchmark_input"]))

def valid_number(x):
    return type(x) in (int,float) and math.isfinite(x) and 0<x<=10**12

def observations(w,name):
    if name not in ("baseline","candidate"):raise ValueError("Unexpected benchmark name.")
    base=w/"criterion-results"/name/"new"
    s=model_profiles.parse_arguments(secure_files.read(base/"sample.json",32000).decode())
    e=model_profiles.parse_arguments(secure_files.read(base/"estimates.json",32000).decode())
    if not isinstance(s,dict) or set(s)!={"sampling_mode","iters","times"} or s["sampling_mode"] not in ("Linear","Flat"):raise ValueError("Unexpected sample format.")
    if not all(isinstance(s[x],list) and len(s[x])==SAMPLES and all(valid_number(n) for n in s[x]) for x in ("iters","times")):raise ValueError("Incomplete measurements.")
    ratios=[t/n for t,n in zip(s["times"],s["iters"])]
    if not all(valid_number(x) for x in ratios):raise ValueError("Invalid per-iteration times.")
    def metric(k):
        m=e[k];c=m["confidence_interval"];v=m["point_estimate"];lo,hi=c["lower_bound"],c["upper_bound"]
        if c["confidence_level"]!=0.95 or not all(valid_number(x) for x in (v,lo,hi)) or not lo<=v<=hi:raise ValueError("Invalid Criterion interval.")
        return {"point_ns":v,"low_ns":lo,"high_ns":hi}
    median=metric("median");mean=metric("mean")
    if not math.isclose(median["point_ns"],statistics.median(ratios),rel_tol=1e-6) or not math.isclose(mean["point_ns"],statistics.mean(ratios),rel_tol=1e-6):raise ValueError("Reported estimates disagree with raw samples.")
    return {"iterations":s["iters"],"elapsed_ns":s["times"],"ns_per_iteration":ratios,"median":median,"mean":mean}

def receipt(step,order,count):
    if not proof_qa.clean(step):return False
    o=step["output"].strip()
    if not o.endswith("GLIMMER_CRITERION_DONE "+str(count)) or o.count("GLIMMER_CRITERION_DONE")!=1:return False
    if re.findall(r"(?m)^Benchmarking (baseline|candidate)$",o)!=list(order):return False
    if re.findall(r"(?m)^Benchmarking (baseline|candidate): Collecting 10 samples ",o)!=list(order):return False
    return re.findall(r"(?m)^(baseline|candidate)\s+time:\s+\[",o)==list(order)

def compare(rounds):
    if len(rounds)!=2:raise ValueError("Require reversed-order measurements.")
    def faster(a,b):return all(r[a]["median"]["high_ns"]<r[b]["median"]["low_ns"] and r[b]["median"]["point_ns"]/r[a]["median"]["point_ns"]>=1.05 for r in rounds)
    return "candidate_faster_in_observed_samples" if faster("candidate","baseline") else "baseline_faster_in_observed_samples" if faster("baseline","candidate") else "inconclusive"

def run(spec,*,root,expected_sha,rust_toolchain,zig_toolchain=None,confirm=False):
    if confirm is not True:raise ValueError("Explicit execution approval required.")
    spec=validate(spec);t,before,lib=bundle(root,expected_sha);q.check_dependencies()
    rust=q.trusted_rust_toolchain(rust_toolchain);zig=q.trusted_zig_toolchain(zig_toolchain)
    if rust is None or rust.name!="1.99.1-x86_64-unknown-linux-gnu":raise ValueError("Matching Rust 1.99.1 required.")
    if zig is None and not any((q.SYSTEM/n).is_file() for n in ("cc","gcc")):raise ValueError("Explicit trusted linker required.")
    contents={k+".rs":spec[k].encode() for k in ("baseline","candidate")};contents["main.rs"]=harness(spec).encode()
    result={"status":"sandbox_unavailable","source_sha256":{k:hashlib.sha256(v).hexdigest() for k,v in contents.items()},"runtime_tree_sha256":expected_sha,"cases_expected":len(spec["cases"]),"benchmark_input":spec["benchmark_input"],"timing_performed":False,"production_speedup_certified":False,"steps":[]}
    with tempfile.TemporaryDirectory(prefix="glimmer-criterion-") as directory:
        w=pathlib.Path(directory)
        for k,v in contents.items():(w/k).write_bytes(v)
        if zig:(w/"zig-linker").write_text(q.ZIG_LINKER);(w/"zig-linker").chmod(0o700)
        def phase(work,argv,label,timeout,**kwargs):
            s=q.run_isolated(work,argv,label=label,timeout=timeout,**kwargs);result["steps"].append(s);return s
        preargs=["/usr/bin/python3","-I","-B","-c",q.PREFLIGHT,os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")]
        mounts=dict(rust=rust,zig=zig,adopted_bundle=t)
        pre=phase(w,preargs,"sandbox_preflight",5,**mounts)
        if not proof_qa.clean(pre) or pre["output"].strip()!="GLIMMER_SANDBOX_OK":return result
        v=phase(w,["/opt/rust/bin/rustc","--version"],"rust_version",5,**mounts)
        if not proof_qa.clean(v) or v["output"].strip()!=p.RUSTC:return result
        result["status"]="compile_failed_or_unconfirmed"
        argv=["/opt/rust/bin/rustc","--edition=2024","/work/main.rs","--extern","criterion=/opt/adopted-bundle/"+lib,"-L","dependency=/opt/adopted-bundle","-C","opt-level=1","-C","overflow-checks=yes","-o","/work/program"]
        if zig:argv+=["-C","linker=/work/zig-linker","-C","linker-flavor=gcc"]
        build=phase(w,argv,"criterion_compile",20,writable=True,**mounts)
        if not proof_qa.clean(build):return result
        for rel,data in contents.items():
            if secure_files.read(w/rel,64000)!=data:raise ValueError("Source or harness changed.")
        if bundle(root,expected_sha)!=(t,before,lib):raise ValueError("Library bundle changed.")
        elf,digest=adopted_skills.read_artifact(w,pathlib.PurePosixPath("program"));result["artifact_sha256"]=digest
        def verify_artifact():
            if adopted_skills.read_artifact(w,pathlib.PurePosixPath("program"))!=(elf,digest):raise ValueError("Artifact changed.")
        def verify_output():
            with tempfile.TemporaryDirectory(prefix="glimmer-criterion-check-") as d:
                r=phase(pathlib.Path(d),["/opt/benchmark-program","verify"],"criterion_verify",5,benchmark_program=elf)
                return proof_qa.clean(r) and r["output"].strip()=="GLIMMER_CRITERION_VERIFY "+str(len(spec["cases"]))
        with tempfile.TemporaryDirectory(prefix="glimmer-criterion-preflight-") as d:
            pre=phase(pathlib.Path(d),preargs,"artifact_preflight",5,benchmark_program=elf)
        if not proof_qa.clean(pre) or pre["output"].strip()!="GLIMMER_SANDBOX_OK":return result
        result["status"]="output_not_verified"
        if not verify_output():return result
        rounds=[];result["status"]="timing_unconfirmed";result["timing_performed"]=True
        for mode,order in zip(("ab","ba"),ORDER):
            verify_artifact()
            with tempfile.TemporaryDirectory(prefix="glimmer-criterion-timing-") as d:
                rw=pathlib.Path(d);s=phase(rw,["/opt/benchmark-program",mode],"criterion_"+mode,15,benchmark_program=elf,writable=True)
                if not receipt(s,order,len(spec["cases"])):return result
                try:rounds.append({name:observations(rw,name) for name in order})
                except (ValueError,OSError,TypeError,KeyError,AttributeError,OverflowError):return result
        verify_artifact()
        if not verify_output():result["status"]="post_timing_output_not_verified";return result
        result.update(status="measured",schedule=ORDER,rounds=rounds,verdict=compare(rounds),same_expected_output_before_after=True)
        return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime",required=True);parser.add_argument("--runtime-tree-sha256",required=True)
    parser.add_argument("--rust-toolchain",required=True);parser.add_argument("--zig-toolchain")
    parser.add_argument("--confirm-execution",required=True,action="store_true");args=parser.parse_args()
    try:
        raw=sys.stdin.buffer.read(100001)
        if len(raw)>100000:raise ValueError("Input too large.")
        result=run(model_profiles.parse_arguments(raw.decode()),root=args.runtime,expected_sha=args.runtime_tree_sha256,rust_toolchain=args.rust_toolchain,zig_toolchain=args.zig_toolchain,confirm=args.confirm_execution)
        print(json.dumps(result,ensure_ascii=True));return 0 if result["status"]=="measured" else 3
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError,OverflowError):
        print("Criterion QA refused or unavailable; no host fallback.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
