"""Fixed Verus proof harness with explicit no-cheating and whole-crate receipts."""
import argparse,hashlib,json,os,pathlib,re,sys,tempfile
from . import code_qa as q,model_profiles,proof_qa,runtime_bundle,secure_files,router
VERSION="0.2026.12.20.7c69201"
COMMIT="7c69201dc9760da87be2306d74fc2f281a4fbf50"
RUSTC="rustc 1.100.1 (20ddd0171 2026-11-25)"
BANNED=re.compile(r"\b(?:assume|admit|external_body|external_fn_specification|assume_specification|axiom|unsafe|verus|macro_rules|glimmer_proof_[0-9]+|verifier|broadcast|inline_air_stmt|requires|recommends|decreases_when)\b",re.I)
FILES={"cargo-verus","libverus_builtin_macros.so","libverus_builtin.rlib","libverus_state_machines_macros.so","libvstd.rlib","rust_verify","version.json","verus","vstd.vir","z3"}
PARAM=re.compile(r"[a-z][a-z0-9_]{0,20}")

def fragment(text,maximum,inline=False):
    v=q.safe_text(text,maximum)
    if not v.isascii() or BANNED.search(v) or router.contains_secret(v) or any(x in v for x in ("#","//","/*","*/",'"',"'")) or (inline and any(x in v for x in "\r\n;{},")):
        raise ValueError("Restricted standalone proof fragment; no unchecked assumptions, attributes or source directives.")
    # Keep generated proof boundaries unambiguous. Strings/comments are not accepted.
    depth=0
    for ch in v:
        if ch=="{":depth+=1
        if ch=="}":depth-=1
        if depth<0:raise ValueError("Unbalanced proof fragment.")
    if depth:raise ValueError("Unbalanced proof fragment.")
    return v

def validate(spec):
    if not isinstance(spec,dict) or set(spec)!={"source","proofs"}:raise ValueError("Explicit source and proofs required.")
    fragment(spec["source"],32000)
    proofs=spec["proofs"]
    if not isinstance(proofs,list) or not 1<=len(proofs)<=4:raise ValueError("One to four independent proofs required.")
    for p in proofs:
        if not isinstance(p,dict) or set(p)!={"parameters","statement","body"} or not isinstance(p["parameters"],list) or len(p["parameters"])>4:raise ValueError("Explicit bounded proof parameters required.")
        names=set()
        for a in p["parameters"]:
            if not isinstance(a,dict) or set(a)!={"name","type"} or not isinstance(a["name"],str) or not PARAM.fullmatch(a["name"]) or a["name"] in names or BANNED.search(a["name"]) or a["type"] not in ("int","nat","bool"):raise ValueError("Invalid proof parameter.")
            names.add(a["name"])
        if not fragment(p["statement"],1000,inline=True).strip():raise ValueError("Nonempty unconditional proposition required.")
        fragment(p["body"],4000)
    if len({json.dumps(x,sort_keys=True) for x in proofs})!=len(proofs):raise ValueError("Duplicate proofs.")
    return spec

def bundle(root,expected):
    if not isinstance(root,str) or not isinstance(expected,str) or not re.fullmatch(r"[a-f0-9]{64}",expected):raise ValueError("Explicit runtime pin required.")
    p=pathlib.Path(root)
    if not p.is_absolute() or p.as_posix()!=root or root.startswith("//") or ".." in p.parts or len(p.parts)<3 or p==pathlib.Path.home():raise ValueError("Dedicated Verus distribution required.")
    snap=runtime_bundle.verified(p,expected)
    if snap[1] or set(n for n,_ in snap[2])!=FILES or not all(os.access(p/n,os.X_OK) for n in ("rust_verify","z3")):raise ValueError("Exact reviewed runtime layout required.")
    return p,snap

def harness(spec):
    out=["use vstd::prelude::*;","verus! {",spec["source"]]
    for i,p in enumerate(spec["proofs"],1):
        params=", ".join(a["name"]+":"+a["type"] for a in p["parameters"])
        out.extend((f"proof fn glimmer_proof_{i:02}({params})",f"ensures {p['statement']}", "{",p["body"],"}"))
    return "\n".join(out+["}","fn main() {}",""])

def version(data):
    v=data.get("verus") if isinstance(data,dict) else None
    return isinstance(v,dict) and v.get("version")==VERSION and v.get("commit")==COMMIT and v.get("profile")=="release" and v.get("platform")=={"os":"linux","arch":"x86_64"}

def classify(step,count):
    if not proof_qa.clean(step):return 0
    try:
        d=model_profiles.parse_arguments(step["output"])
        if not version(d):return 0
        r=d["verification-results"];f=d["func-details"]
        if not isinstance(r,dict) or not isinstance(f,dict) or r.get("success") is not True or r.get("encountered-error") is not False or r.get("encountered-vir-error") is not False or r.get("is-verifying-entire-crate") is not True:return 0
        if type(r.get("errors")) is not int or r["errors"]!=0 or type(r.get("verified")) is not int or not count<=r["verified"]<=100:return 0
        names={k for k in f if k.startswith("proof::glimmer_proof_")}
        if names!={f"proof::glimmer_proof_{i:02}" for i in range(1,count+1)}:return 0
        if any(not isinstance(f[n],dict) or f[n].get("failed_proof_notes")!=[] for n in names):return 0
        return r["verified"]
    except (ValueError,TypeError,KeyError,AttributeError):return 0

def run(spec,*,root,expected_sha,rust_toolchain,confirm=False):
    if confirm is not True:raise ValueError("Explicit local proof approval required.")
    spec=validate(spec);p,before=bundle(root,expected_sha);q.check_dependencies()
    rust=q.trusted_rust_toolchain(rust_toolchain)
    if rust is None or rust.name!="1.100.1-x86_64-unknown-linux-gnu":raise ValueError("Matching Rust 1.100.1 required.")
    raw=harness(spec).encode()
    result={"status":"sandbox_unavailable","source_sha256":hashlib.sha256(spec["source"].encode()).hexdigest(),"harness_sha256":hashlib.sha256(raw).hexdigest(),"runtime_tree_sha256":expected_sha,"expected_count":len(spec["proofs"]),"verified_count":0,"steps":[]}
    with tempfile.TemporaryDirectory(prefix="glimmer-verus-") as directory:
        w=pathlib.Path(directory);(w/"proof.rs").write_bytes(raw)
        def phase(argv,label,timeout,write=False):
            r=q.run_isolated(w,argv,label=label,timeout=timeout,adopted_bundle=p,rust=rust,writable=write);result["steps"].append(r);return r
        pre=phase(["/usr/bin/python3","-I","-B","-c",q.PREFLIGHT,os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],"sandbox_preflight",5)
        if not proof_qa.clean(pre) or pre["output"].strip()!="GLIMMER_SANDBOX_OK":return result
        r=phase(["/opt/rust/bin/rustc","--version"],"rust_version",5)
        if not proof_qa.clean(r) or r["output"].strip()!=RUSTC:return result
        base=["/usr/bin/env","LD_LIBRARY_PATH=/opt/rust/lib","VERUS_Z3_PATH=/opt/adopted-bundle/z3","PATH=/opt/rust/bin:/usr/bin","/opt/adopted-bundle/rust_verify"]
        v=phase(base+["--version","--output-json"],"verus_version",5)
        if not proof_qa.clean(v) or not version(model_profiles.parse_arguments(v["output"])):return result
        s=phase(base+["/work/proof.rs","--no-cheating","--num-threads","1","--rlimit","5","--output-json","--sysroot","/opt/rust"],"verus_verify",20,write=True)
        if secure_files.read(w/"proof.rs",64000)!=raw or bundle(root,expected_sha)!=(p,before):raise ValueError("Source or runtime changed.")
        result["verified_count"]=classify(s,result["expected_count"])
        result["status"]="proofs_pass" if result["verified_count"] else "failed_or_unconfirmed"
        return result

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--runtime",required=True);parser.add_argument("--runtime-tree-sha256",required=True);parser.add_argument("--rust-toolchain",required=True);parser.add_argument("--confirm-execution",required=True,action="store_true");args=parser.parse_args()
    try:
        raw=sys.stdin.buffer.read(100001)
        if len(raw)>100000:raise ValueError("Input too large.")
        result=run(model_profiles.parse_arguments(raw.decode()),root=args.runtime,expected_sha=args.runtime_tree_sha256,rust_toolchain=args.rust_toolchain,confirm=args.confirm_execution)
        print(json.dumps(result,ensure_ascii=True));return 0 if result["status"]=="proofs_pass" else 3
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError):
        print("Verus QA refused or unavailable; no host fallback.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
