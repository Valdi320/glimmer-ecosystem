"""Rust Analyzer query over an explicitly granted project source snapshot."""
import argparse
import json
import sys
from . import project_capabilities as caps,graphify_build,rust_lsp,lsp_qa,model_profiles
from .cli import bounded_input

def validate(data):
    caps.exact(data,"paths crate_root edition file line character operation")
    paths=data["paths"]
    if not isinstance(paths,list) or not 1<=len(paths)<=lsp_qa.MAX_FILES:
        raise ValueError("Select one to eight Rust sources.")
    seen=set()
    for path in paths:
        if not isinstance(path,str) or not rust_lsp.NAME.fullmatch(path):raise ValueError("Unsupported Rust source name.")
        caps.rel(path)
        if path in seen:raise ValueError("Duplicate selected path.")
        seen.add(path)
    if not isinstance(data["crate_root"],str) or data["crate_root"] not in seen or not isinstance(data["file"],str) or data["file"] not in seen:
        raise ValueError("Crate root and target must be selected.")
    if data["edition"] not in ("2021","2024") or data["operation"] not in ("hover","definition"):
        raise ValueError("Unsupported operation.")
    if type(data["line"]) is not int or type(data["character"]) is not int or data["line"]<0 or data["character"]<0:
        raise ValueError("Invalid position.")
    return sorted(paths)

def query(registry,grant,request,*,rust_analyzer,rust_toolchain,confirm_trusted_runtime=False,runner=rust_lsp.run,expected_grant_sha=None):
    if confirm_trusted_runtime is not True:raise ValueError("Explicit trusted runtime approval required.")
    paths=validate(request)
    gsha,rows=graphify_build.read_batch(registry,grant,paths,max_bytes=lsp_qa.MAX_TOTAL,expected_grant_sha=expected_grant_sha)
    spec={k:request[k] for k in ("crate_root","edition","file","line","character","operation")}
    spec["files"]={r["path"]:r["text"] for r in rows}
    spec=rust_lsp.validate(spec)
    result=runner(spec,rust_analyzer=rust_analyzer,rust_toolchain=rust_toolchain)
    current,again=graphify_build.read_batch(registry,grant,paths,max_bytes=lsp_qa.MAX_TOTAL,expected_grant_sha=gsha)
    if current!=gsha or graphify_build.refs(rows)!=graphify_build.refs(again):
        raise ValueError("Source or grant changed during LSP query.")
    expected={r["path"]:r["sha256"] for r in rows}
    if result.get("status")=="response" and result.get("files_sha256")!=expected:
        raise ValueError("LSP response snapshot mismatch.")
    return {"status":"observed_lsp_response" if result.get("status")=="response" else "unconfirmed_lsp_response",
            "grant_id":grant,"grant_sha256":gsha,"sources":graphify_build.refs(rows),"lsp":result,
            "source_snapshot_rechecked":True,"atomic_filesystem_snapshot":False,"runtime_relationships_verified":False,
            "production_actions_executed":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry",required=True)
    parser.add_argument("--grant",required=True)
    parser.add_argument("--rust-analyzer",required=True)
    parser.add_argument("--rust-toolchain",required=True)
    parser.add_argument("--confirm-trusted-runtime",action="store_true",required=True)
    args=parser.parse_args()
    try:
        req=model_profiles.parse_arguments(bounded_input(12000))
        result=query(caps.Registry(args.registry),args.grant,req,rust_analyzer=args.rust_analyzer,
                     rust_toolchain=args.rust_toolchain,confirm_trusted_runtime=args.confirm_trusted_runtime)
        print(json.dumps(result,ensure_ascii=True))
        return 0 if result["status"]=="observed_lsp_response" else 3
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError,OverflowError):
        print("Project Rust LSP refused; inspect explicit permissions, selected sources and runtime.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
