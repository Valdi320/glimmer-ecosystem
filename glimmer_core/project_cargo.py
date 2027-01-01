"""Review and test selected project Rust source files in the fixed Cargo laboratory."""
import argparse,hashlib,hmac,json,pathlib,sys
from . import project_capabilities as caps,graphify_build,cargo_qa,model_profiles
from .cli import bounded_input

def validate(data):
    caps.exact(data,"paths mode")
    paths=data["paths"]
    if data["mode"] not in ("check","test") or not isinstance(paths,list) or not 1<=len(paths)<=cargo_qa.MAX_FILES:
        raise ValueError("Explicit Rust source paths and mode required.")
    seen=set()
    for path in paths:
        if not isinstance(path,str) or not cargo_qa.PATH.fullmatch(path):raise ValueError("Only bounded library source paths are allowed.")
        caps.rel(path)
        if path in seen:raise ValueError("Duplicate selected path.")
        seen.add(path)
    if "src/lib.rs" not in seen:raise ValueError("Select the library root.")
    return sorted(paths)

def path_value(value):
    if not isinstance(value,str) or not 1<=len(value)<=500 or any(ord(c)<32 for c in value):raise ValueError("Explicit runtime path required.")
    p=pathlib.Path(value)
    if not p.is_absolute() or p.as_posix()!=value or value.startswith("//") or ".." in p.parts or len(p.parts)<3:raise ValueError("Dedicated normalized runtime path required.")
    return value

def prepare(registry,grant,data,*,rust_toolchain,zig_toolchain=None,compile_seconds=10,expected_grant_sha=None):
    paths=validate(data)
    if type(compile_seconds) is not int or not 10<=compile_seconds<=20:raise ValueError("Invalid wall-time cap.")
    opts={"rust_toolchain":path_value(rust_toolchain),"zig_toolchain":None,"compile_seconds":compile_seconds}
    if zig_toolchain is not None:
        if data["mode"]!="test":raise ValueError("Zig linker only for linked tests.")
        opts["zig_toolchain"]=path_value(zig_toolchain)
    grant_sha,rows=graphify_build.read_batch(registry,grant,paths,max_bytes=cargo_qa.MAX_TOTAL,expected_grant_sha=expected_grant_sha)
    spec=cargo_qa.validate({"files":{r["path"]:r["text"] for r in rows},"mode":data["mode"]})
    refs=graphify_build.refs(rows)
    binding={"grant":grant,"grant_sha256":grant_sha,"sources":refs,"mode":data["mode"],"runtime":opts}
    review={"grant":grant,"grant_sha256":grant_sha,"sources":refs,"mode":data["mode"],
            "approval":hashlib.sha256(caps.canonical(binding)).hexdigest(),
            "runtime_sha256":hashlib.sha256(caps.canonical(opts)).hexdigest()}
    return review,spec,opts

def preview(registry,grant,data,**runtime):
    review,_,_=prepare(registry,grant,data,**runtime)
    return review|{"status":"review_ready","execution_performed":False,"runtime_verified":False}

def run(registry,grant,data,approval,*,confirm=False,runner=cargo_qa.run,**runtime):
    if confirm is not True:raise ValueError("Explicit reviewed local QA required.")
    review,spec,opts=prepare(registry,grant,data,**runtime)
    if not isinstance(approval,str) or not hmac.compare_digest(approval,review["approval"]):raise ValueError("Reviewed source or runtime changed.")
    result=runner(spec,**opts)
    again,_,_=prepare(registry,grant,data,expected_grant_sha=review["grant_sha256"],**opts)
    if again!=review:raise ValueError("Source or grant changed during QA.")
    expected={r["path"]:r["sha256"] for r in review["sources"]}
    if not isinstance(result,dict) or result.get("files_sha256")!=expected or not isinstance(result.get("status"),str):
        raise ValueError("QA result snapshot mismatch.")
    status=result["status"]
    if status not in ("sandbox_unavailable","check_failure_or_infrastructure_failure","check_pass","test_failure_or_infrastructure_failure","tests_reported_pass"):raise ValueError("Unexpected QA status.")
    if status=="check_pass" and data["mode"]!="check":raise ValueError("QA mode mismatch.")
    if status=="tests_reported_pass" and (data["mode"]!="test" or type(result.get("reported_tests_passed")) is not int or result["reported_tests_passed"]<1):raise ValueError("Missing reported tests.")
    return {"status":status,"review":review,"qa":result,"source_snapshot_rechecked":True,
            "atomic_filesystem_snapshot":False,"production_actions_executed":False,
            "independent_test_attestation":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("preview","run"))
    parser.add_argument("--registry",required=True);parser.add_argument("--grant",required=True)
    parser.add_argument("--rust-toolchain",required=True);parser.add_argument("--zig-toolchain")
    parser.add_argument("--compile-seconds",type=int,default=10)
    parser.add_argument("--approve");parser.add_argument("--confirm-execution",action="store_true")
    a=parser.parse_args()
    try:
        req=model_profiles.parse_arguments(bounded_input(16000))
        registry=caps.Registry(a.registry);opts={"rust_toolchain":a.rust_toolchain,"zig_toolchain":a.zig_toolchain,"compile_seconds":a.compile_seconds}
        if a.action=="preview":
            if a.approve or a.confirm_execution:raise ValueError("Preview does not execute.")
            result=preview(registry,a.grant,req,**opts)
        else:result=run(registry,a.grant,req,a.approve,confirm=a.confirm_execution,**opts)
        print(json.dumps(result,ensure_ascii=True))
        return 0 if result["status"] in ("review_ready","check_pass","tests_reported_pass") else 3
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError,OverflowError,RecursionError):
        print("Selected project Cargo QA refused or unconfirmed; no host fallback.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
