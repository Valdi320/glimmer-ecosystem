"""Bounded Rust Analyzer hover/definition for explicit dependency-free crate snapshots."""
import argparse
import hashlib
import json
import os
import pathlib
import re
import sys
import tempfile
import unicodedata
from . import code_qa,lsp_qa,model_profiles,router,secure_files

NAME=re.compile(r"(?:[a-zA-Z0-9_-]{1,40}/){0,3}[a-zA-Z0-9_-]{1,40}\.rs")

def validate(spec):
    if not isinstance(spec,dict) or set(spec)!={"files","crate_root","edition","file","line","character","operation"}:
        raise ValueError("Invalid Rust LSP request.")
    files=spec["files"]
    if not isinstance(files,dict) or not 1<=len(files)<=lsp_qa.MAX_FILES:
        raise ValueError("Explicit Rust source files required.")
    total=0
    for name,value in files.items():
        if not isinstance(name,str) or not NAME.fullmatch(name) or not code_qa.safe_text(value).strip() or router.contains_secret(value) or any(unicodedata.category(c) in ("Cc","Cf","Zl","Zp") and c not in "\n\t" for c in value):
            raise ValueError("Invalid Rust source.")
        total+=len(value.encode("utf-8"))
    if total>lsp_qa.MAX_TOTAL or not isinstance(spec["crate_root"],str) or spec["crate_root"] not in files or not isinstance(spec["file"],str) or spec["file"] not in files:
        raise ValueError("Invalid crate or source target.")
    if spec["edition"] not in ("2021","2024") or spec["operation"] not in ("hover","definition"):
        raise ValueError("Unsupported edition or operation.")
    if not lsp_qa.valid_position({"line":spec["line"],"character":spec["character"]},files[spec["file"]]):
        raise ValueError("Invalid UTF-16 position.")
    return dict(spec,files=dict(sorted(files.items())))

def trusted_analyzer(path):
    if not isinstance(path,str) or not 1<=len(path)<=4096:raise ValueError("Explicit Rust Analyzer executable required.")
    p=pathlib.Path(path)
    if not p.is_absolute() or ".." in p.parts or p.name!="rust-analyzer":
        raise ValueError("Select exact trusted Rust Analyzer executable.")
    with secure_files.directory_fd(p.parent):
        if p.is_symlink() or not p.is_file() or not os.access(p,os.X_OK):raise ValueError("Trusted real Rust Analyzer binary required.")
    return p

def run(spec,*,rust_analyzer,rust_toolchain):
    spec=validate(spec)
    ra=trusted_analyzer(rust_analyzer);rust=code_qa.trusted_rust_toolchain(rust_toolchain)
    if rust is None:raise ValueError("Select explicit Rust toolchain.")
    with secure_files.directory_fd(rust/"lib/rustlib/src/rust/library"):pass
    code_qa.check_dependencies()
    with tempfile.TemporaryDirectory(prefix="glimmer-rust-lsp-") as directory:
        work=pathlib.Path(directory)
        for n,v in spec["files"].items():
            f=work/n;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(v,encoding="utf-8")
        (work/"rust-project.json").write_text(json.dumps({"sysroot":"/opt/rust","sysroot_src":"/opt/rust/lib/rustlib/src/rust/library",
              "crates":[{"root_module":"/work/"+spec["crate_root"],"edition":spec["edition"],"deps":[],"is_workspace_member":True}]}))
        (work/"request.json").write_text(json.dumps({**spec,"files":list(spec["files"])}))
        for filename in ("lsp_worker.py","rust_lsp_worker.py"):
            (work/filename).write_bytes(pathlib.Path(__file__).with_name(filename).read_bytes())
        pre=code_qa.run_isolated(work,["/usr/bin/python3","-I","-B","-c",code_qa.PREFLIGHT,
                         os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],timeout=5,rust=rust,rust_analyzer=ra,label="rust-lsp-preflight")
        if pre["returncode"]!=0 or pre["timeout"] or pre["output_incomplete"] or pre["output"].strip()!="GLIMMER_SANDBOX_OK":
            return {"status":"sandbox_unavailable"}
        step=code_qa.run_isolated(work,["/usr/bin/python3","-I","-B","/work/rust_lsp_worker.py"],timeout=20,rust=rust,rust_analyzer=ra,label="rust-lsp-readonly")
        if step["returncode"]!=0 or step["timeout"] or step["output_incomplete"]:return {"status":"unconfirmed"}
        try: answer=lsp_qa.normalize(spec,model_profiles.parse_arguments(step["output"].strip()))
        except (ValueError,UnicodeError,TypeError):return {"status":"unconfirmed"}
        return {**answer,"files_sha256":{n:hashlib.sha256(v.encode()).hexdigest() for n,v in spec["files"].items()},
                "diagnostics_certified":False,"runtime_relationships_verified":False,"cargo_dependencies_resolved":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rust-analyzer",required=True)
    parser.add_argument("--rust-toolchain",required=True)
    args=parser.parse_args()
    try:
        raw=sys.stdin.buffer.read(200001)
        if len(raw)>200000:raise ValueError("Input too large.")
        result=run(model_profiles.parse_arguments(raw.decode("utf-8")),rust_analyzer=args.rust_analyzer,rust_toolchain=args.rust_toolchain)
        print(json.dumps(result,ensure_ascii=True))
        return 0 if result["status"]=="response" else 3
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError,OverflowError):
        print("Rust LSP refused; inspect explicit source, trusted tools and sandbox.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
