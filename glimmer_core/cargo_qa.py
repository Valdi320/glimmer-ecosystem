"""Bounded offline Cargo library laboratory; only explicit, synthetic sources."""
import argparse
import hashlib
import json
import os
import pathlib
import re
import sys
import tempfile
from . import code_qa, model_profiles

MAX_FILES = 12
MAX_TOTAL = 160_000
MANIFEST = """[package]
name = "glimmer_lab"
version = "0.0.0"
edition = "2024"
autobins = false
build = false
[lib]
path = "src/lib.rs"
doctest = false
"""
LOCK = """version = 4

[[package]]
name = "glimmer_lab"
version = "0.0.0"
"""
PATH = re.compile(r"src/(?:[a-z][a-z0-9_]{0,39}/){0,2}[a-z][a-z0-9_]{0,39}\.rs")
RESULT = re.compile(r"^test result: ok\. ([0-9]+) passed; 0 failed; ([0-9]+) ignored; ([0-9]+) measured; ([0-9]+) filtered out; finished in [0-9.]+s$",re.M)

def validate(spec):
    if not isinstance(spec,dict) or set(spec)!={"files","mode"}:
        raise ValueError("Invalid project specification.")
    files=spec["files"]
    if spec["mode"] not in ("check","test") or not isinstance(files,dict) or not 1<=len(files)<=MAX_FILES or "src/lib.rs" not in files:
        raise ValueError("Library source and explicit mode required.")
    total=0
    for name,value in files.items():
        if not isinstance(name,str) or not PATH.fullmatch(name) or not code_qa.safe_text(value).strip():
            raise ValueError("Restricted nonempty Rust files only.")
        total+=len(value.encode("utf-8"))
    if total>MAX_TOTAL:raise ValueError("Total source limit exceeded.")
    return {"files":dict(sorted(files.items())),"mode":spec["mode"]}

def success(step):
    return step["returncode"]==0 and not step["timeout"] and not step["output_incomplete"]

def cargo_args(zig, action):
    argv=["/opt/rust/bin/cargo",action,"--offline","--locked","--lib","--jobs","1","--color","never",
          "--config",'build.rustc="/opt/rust/bin/rustc"']
    if zig:
        argv+=["--config",'build.rustflags=["-C","linker=/work/zig-linker","-C","linker-flavor=gcc"]']
    if action=="test":argv+=["--no-run","--message-format=json"]
    return argv

def test_executable(output, work):
    """Accept only a single regular compiler artifact under the local target tree."""
    candidates=[]
    for line in output.splitlines():
        if not line.startswith("{"):continue
        row=model_profiles.parse_arguments(line)
        if not isinstance(row,dict):raise ValueError("Invalid Cargo JSON.")
        if row.get("reason")!="compiler-artifact" or row.get("executable") is None:continue
        if row.get("target",{}).get("name")!="glimmer_lab" or row.get("profile",{}).get("test") is not True:
            raise ValueError("Unexpected Cargo artifact.")
        name=row["executable"]
        if not isinstance(name,str):raise ValueError("Invalid artifact name.")
        p=pathlib.PurePosixPath(name)
        if p.is_absolute():
            p=p.relative_to("/work")
        if not p.parts or p.parts[0]!="target" or ".." in p.parts or len(p.parts)>12:
            raise ValueError("Artifact outside target.")
        local=work
        for part in p.parts:
            if not re.fullmatch(r"[a-zA-Z0-9_.-]{1,128}",part):raise ValueError("Artifact path invalid.")
            local=local/part
            if local.is_symlink():raise ValueError("Artifact symlink refused.")
        if not local.is_file() or not os.access(local,os.X_OK) or not 1<=local.stat().st_size<=code_qa.ARTIFACT_LIMIT:
            raise ValueError("Artifact invalid.")
        candidates.append("/work/"+str(p))
    if len(candidates)!=1:raise ValueError("No unique test executable.")
    return candidates[0]

def reported_count(output):
    rows=RESULT.findall(output)
    if len(rows)!=1:return 0
    passed,ignored,measured,filtered=map(int,rows[0])
    if not 1<=passed<=1000 or measured or filtered:return 0
    return passed

def run(spec,*,rust_toolchain,zig_toolchain=None,compile_seconds=10):
    spec=validate(spec)
    if type(compile_seconds) is not int or not 10<=compile_seconds<=20:
        raise ValueError("Invalid explicit wall cap.")
    code_qa.check_dependencies()
    rust=code_qa.trusted_rust_toolchain(rust_toolchain)
    if rust is None:raise ValueError("Choose a trusted Rust toolchain explicitly.")
    cargo=rust/"bin/cargo"
    if cargo.is_symlink() or not cargo.is_file() or not os.access(cargo,os.X_OK):
        raise ValueError("Cargo executable unavailable.")
    zig=code_qa.trusted_zig_toolchain(zig_toolchain)
    if spec["mode"]=="check" and zig is not None:raise ValueError("Zig only for linked tests.")
    if spec["mode"]=="test" and zig is None and not any((code_qa.SYSTEM/n).is_file() for n in ("cc","gcc")):
        raise ValueError("Explicit trusted linker required.")
    result={"status":"sandbox_unavailable","files_sha256":{n:hashlib.sha256(v.encode()).hexdigest() for n,v in spec["files"].items()},
            "steps":[],"reported_tests_passed":0,"independent_test_attestation":False}
    with tempfile.TemporaryDirectory(prefix="glimmer-offline-cargo-") as name:
        work=pathlib.Path(name)
        (work/"Cargo.toml").write_text(MANIFEST)
        (work/"Cargo.lock").write_text(LOCK)
        for n,v in spec["files"].items():
            p=work/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(v,encoding="utf-8")
        if zig:
            shim=work/"zig-linker";shim.write_text(code_qa.ZIG_LINKER,encoding="utf-8");shim.chmod(0o700)
        def phase(argv, label, timeout=compile_seconds, writable=False):
            step=code_qa.run_isolated(work,argv,timeout=timeout,writable=writable,rust=rust,zig=zig,label=label)
            result["steps"].append(step);return step
        pre=phase(["/usr/bin/python3","-I","-B","-c",code_qa.PREFLIGHT,os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],"sandbox_preflight",5)
        if not success(pre) or pre["output"].strip()!="GLIMMER_SANDBOX_OK":return result
        result["status"]="check_failure_or_infrastructure_failure"
        check=phase(cargo_args(zig,"check"),"cargo_check",writable=True)
        if not success(check):return result
        result["status"]="check_pass"
        if spec["mode"]=="check":return result
        result["status"]="test_failure_or_infrastructure_failure"
        build=phase(cargo_args(zig,"test"),"cargo_test_build",writable=True)
        if not success(build):return result
        try: executable=test_executable(build["output"],work)
        except (ValueError,OSError,TypeError,AttributeError):return result
        test=phase([executable,"--test-threads=1"],"cargo_test_run",timeout=10,writable=False)
        if not success(test):return result
        count=reported_count(test["output"])
        if count:
            result["reported_tests_passed"]=count;result["status"]="tests_reported_pass"
        return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("validate","run"))
    parser.add_argument("--rust-toolchain")
    parser.add_argument("--zig-toolchain")
    parser.add_argument("--compile-seconds",type=int,default=10)
    args=parser.parse_args()
    try:
        raw=sys.stdin.buffer.read(1_000_001)
        if len(raw)>1_000_000:raise ValueError("Input too large.")
        spec=validate(model_profiles.parse_arguments(raw.decode("utf-8")))
        if args.action=="validate":
            if args.rust_toolchain or args.zig_toolchain or args.compile_seconds!=10:raise ValueError("Run-only option.")
            data={"status":"valid_input","files":len(spec["files"])}
        else:data=run(spec,rust_toolchain=args.rust_toolchain,zig_toolchain=args.zig_toolchain,compile_seconds=args.compile_seconds)
        print(json.dumps(data,ensure_ascii=False))
        return 0 if data["status"] in ("valid_input","check_pass","tests_reported_pass") else 3
    except (ValueError,OSError,RuntimeError,TypeError,OverflowError,UnicodeError):
        print("Cargo QA unavailable or input refused. No success is claimed.",file=sys.stderr)
        return 2

if __name__=="__main__":sys.exit(main())
