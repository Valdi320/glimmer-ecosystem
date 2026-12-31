"""Bounded deterministic Proptest checks with a separate arithmetic oracle."""
import argparse,ast,hashlib,json,os,pathlib,re,sys,tempfile
from . import adopted_skills,code_qa as q,model_profiles,proof_qa,runtime_bundle,secure_files

CASES=256
CRATES=set("proptest num_traits rand_chacha regex_syntax bitflags unarray rand rand_xorshift rand_core ppv_lite86 getrandom cfg_if libc zerocopy".split())
LIB=re.compile(r"lib([a-z0-9_]+)-([a-f0-9]{16})\.rlib")
MACRO=re.compile(r"libzerocopy_derive-[a-f0-9]{16}\.so")
RUSTC="rustc 1.99.1 (58cf8f9c3 2026-10-13)"

def oracle(expression):
    if not q.safe_text(expression,400).strip() or "\n" in expression or "\r" in expression:raise ValueError("One bounded arithmetic expression required.")
    try: tree=ast.parse(expression,mode="eval")
    except (SyntaxError,RecursionError):raise ValueError("Invalid arithmetic expression.") from None
    def emit(n,depth=0):
        if depth>8:raise ValueError("Oracle too deep.")
        if isinstance(n,ast.Name) and n.id=="x":return "x"
        if isinstance(n,ast.Constant) and type(n.value) is int and 0<=n.value<=1_000_000:return str(n.value)+"i64"
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,ast.USub):return "(-"+emit(n.operand,depth+1)+")"
        if isinstance(n,ast.BinOp) and type(n.op) in (ast.Add,ast.Sub,ast.Mult):
            op={ast.Add:"+",ast.Sub:"-",ast.Mult:"*"}[type(n.op)]
            return "("+emit(n.left,depth+1)+op+emit(n.right,depth+1)+")"
        if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id in ("abs","min","max") and not n.keywords:
            vals=[emit(a,depth+1) for a in n.args]
            if n.func.id=="abs" and len(vals)==1:return "("+vals[0]+").abs()"
            if n.func.id in ("min","max") and len(vals)==2:return "std::cmp::"+n.func.id+"("+",".join(vals)+")"
        raise ValueError("Oracle supports x, bounded integers, +, -, *, abs, min, max only.")
    return emit(tree.body)

def validate(spec):
    if not isinstance(spec,dict) or set(spec)!={"source","expected","minimum","maximum","seed"}:raise ValueError("Explicit source, oracle, range and seed required.")
    if not q.safe_text(spec["source"],32000).strip():raise ValueError("Empty Rust source.")
    for key in ("minimum","maximum","seed"):
        if type(spec[key]) is not int:raise ValueError("Integers required.")
    if not -1_000_000<=spec["minimum"]<spec["maximum"]<=1_000_000 or not 0<=spec["seed"]<=255:raise ValueError("Range or seed outside bounds.")
    oracle(spec["expected"])
    return spec

def bundle(root,expected):
    if not isinstance(root,str) or not isinstance(expected,str) or not re.fullmatch(r"[a-f0-9]{64}",expected):raise ValueError("Explicit pinned library bundle required.")
    p=pathlib.Path(root)
    if not p.is_absolute() or p.as_posix()!=root or root.startswith("//") or ".." in p.parts or len(p.parts)<3 or p==pathlib.Path.home():raise ValueError("Dedicated library directory required.")
    snap=runtime_bundle.verified(p,expected)
    found={};macros=0
    for name,_ in snap[2]:
        match=LIB.fullmatch(name)
        if match and match[1] in CRATES and match[1] not in found:found[match[1]]=name
        elif MACRO.fullmatch(name):macros+=1
        else:raise ValueError("Unexpected library bundle file.")
    if snap[1] or set(found)!=CRATES or macros>1:raise ValueError("Incomplete or unexpected Proptest library set.")
    return p,snap,found["proptest"]

def harness(spec):
    e=oracle(spec["expected"])
    return """mod candidate;
use proptest::prelude::*;
use proptest::test_runner::{Config, TestRng, TestRunner, RngAlgorithm};
use std::cell::Cell;
fn main() {
 let mut c = Config::with_cases(256);
 c.failure_persistence = None;
 let mut r = TestRunner::new_with_rng(c, TestRng::from_seed(RngAlgorithm::ChaCha, &[SEEDu8;32]));
 let strategy = (LOWi64)..=(HIGHi64);
 let count=Cell::new(0u32);
 let result=r.run(&strategy, |x| {
  count.set(count.get()+1);
  let expected:i64 = ORACLE;
  let actual:i64 = candidate::evaluate(x);
  prop_assert_eq!(actual, expected);
  Ok(())
 });
 match result {
  Ok(()) if count.get()==256 => println!("GLIMMER_PROPTEST_PASS 256"),
  Ok(()) => { eprintln!("Unexpected case count"); std::process::exit(2); },
  Err(err) => { eprintln!("GLIMMER_PROPTEST_FAIL: {}",err); std::process::exit(1); }
 }
}
""".replace("SEED",str(spec["seed"])).replace("LOW",str(spec["minimum"])).replace("HIGH",str(spec["maximum"])).replace("ORACLE",e)

def classify(step):
    return "properties_pass" if proof_qa.clean(step) and step["output"].strip()=="GLIMMER_PROPTEST_PASS 256" else "failed_or_unconfirmed"

def run(spec,*,root,expected_sha,rust_toolchain,zig_toolchain=None,confirm=False):
    if confirm is not True:raise ValueError("Explicit execution approval required.")
    spec=validate(spec);p,before,lib=bundle(root,expected_sha);q.check_dependencies()
    rust=q.trusted_rust_toolchain(rust_toolchain);zig=q.trusted_zig_toolchain(zig_toolchain)
    if rust is None or rust.name!="1.99.1-x86_64-unknown-linux-gnu":raise ValueError("Explicit matching Rust 1.99.1 toolchain required.")
    if zig is None and not any((q.SYSTEM/n).is_file() for n in ("cc","gcc")):raise ValueError("Explicit trusted linker required.")
    raw=spec["source"].encode();test=harness(spec).encode()
    result={"status":"sandbox_unavailable","source_sha256":hashlib.sha256(raw).hexdigest(),"harness_sha256":hashlib.sha256(test).hexdigest(),"runtime_tree_sha256":expected_sha,"seed":spec["seed"],"range":[spec["minimum"],spec["maximum"]],"cases_expected":CASES,"cases_passed":0,"steps":[]}
    with tempfile.TemporaryDirectory(prefix="glimmer-proptest-") as directory, tempfile.TemporaryDirectory(prefix="glimmer-proptest-run-") as run_dir:
        w=pathlib.Path(directory);rw=pathlib.Path(run_dir)
        (w/"candidate.rs").write_bytes(raw);(w/"main.rs").write_bytes(test)
        if zig:
            (w/"zig-linker").write_text(q.ZIG_LINKER);(w/"zig-linker").chmod(0o700)
        def phase(work,argv,label,timeout,**kwargs):
            step=q.run_isolated(work,argv,label=label,timeout=timeout,**kwargs)
            result["steps"].append(step);return step
        preargs=["/usr/bin/python3","-I","-B","-c",q.PREFLIGHT,os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")]
        mounts=dict(rust=rust,zig=zig,adopted_bundle=p)
        pre=phase(w,preargs,"sandbox_preflight",5,**mounts)
        if not proof_qa.clean(pre) or pre["output"].strip()!="GLIMMER_SANDBOX_OK":return result
        version=phase(w,["/opt/rust/bin/rustc","--version"],"rust_version",5,**mounts)
        if not proof_qa.clean(version) or version["output"].strip()!=RUSTC:return result
        result["status"]="compile_failed_or_unconfirmed"
        argv=["/opt/rust/bin/rustc","--edition=2024","/work/main.rs","--extern","proptest=/opt/adopted-bundle/"+lib,"-L","dependency=/opt/adopted-bundle","-C","opt-level=1","-C","overflow-checks=yes","-o","/work/program"]
        if zig:argv+=["-C","linker=/work/zig-linker","-C","linker-flavor=gcc"]
        build=phase(w,argv,"proptest_compile",20,writable=True,**mounts)
        if not proof_qa.clean(build):return result
        for rel,data in (("candidate.rs",raw),("main.rs",test)):
            if secure_files.read(w/rel,64000)!=data:raise ValueError("Source or oracle changed.")
        if bundle(root,expected_sha)!=(p,before,lib):raise ValueError("Library bundle changed.")
        elf,digest=adopted_skills.read_artifact(w,pathlib.PurePosixPath("program"))
        result["artifact_sha256"]=digest
        pre=phase(rw,preargs,"artifact_preflight",5,benchmark_program=elf)
        if not proof_qa.clean(pre) or pre["output"].strip()!="GLIMMER_SANDBOX_OK":return result
        step=phase(rw,["/opt/benchmark-program"],"proptest_run",10,benchmark_program=elf)
        if adopted_skills.read_artifact(w,pathlib.PurePosixPath("program"))!=(elf,digest):raise ValueError("Artifact changed.")
        result["status"]=classify(step)
        if result["status"]=="properties_pass":result["cases_passed"]=CASES
        return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime",required=True)
    parser.add_argument("--runtime-tree-sha256",required=True)
    parser.add_argument("--rust-toolchain",required=True)
    parser.add_argument("--zig-toolchain")
    parser.add_argument("--confirm-execution",required=True,action="store_true")
    args=parser.parse_args()
    try:
        raw=sys.stdin.buffer.read(100001)
        if len(raw)>100000:raise ValueError("Input too large.")
        result=run(model_profiles.parse_arguments(raw.decode("utf-8")),root=args.runtime,expected_sha=args.runtime_tree_sha256,rust_toolchain=args.rust_toolchain,zig_toolchain=args.zig_toolchain,confirm=args.confirm_execution)
        print(json.dumps(result,ensure_ascii=True));return 0 if result["status"]=="properties_pass" else 3
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError,RecursionError):
        print("Proptest QA refused or unavailable; no host fallback.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
