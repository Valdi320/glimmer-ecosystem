"""Fixed Kani bounded verification with independent named reachable assertions."""
import argparse,hashlib,json,os,pathlib,re,sys,tempfile
from . import code_qa as q,model_profiles,proof_qa,runtime_bundle,secure_files,router
VERSION="Kani Rust Verifier 0.68.0 (standalone)\nCBMC 6.11.0"
RUSTC="rustc 1.100.0-nightly (8925ea358 2026-08-20)"
TOOLCHAIN="nightly-2026-08-21-x86_64-unknown-linux-gnu"
TYPES={"bool","u8","u16","u32","i8","i16","i32"}
BANNED=re.compile(r"\b(?:kani|assume|admit|unsafe|unreachable_unchecked|unchecked_add|unchecked_sub|unchecked_mul|extern|macro_rules|include|include_str|include_bytes|env|option_env|glimmer_proof_[0-9]+|GLIMMER_PROOF_[0-9]+)\b",re.I)
PARAM=re.compile(r"[a-z][a-z0-9_]{0,20}")

def fragment(text,maximum,inline=False):
    v=q.safe_text(text,maximum)
    if not v.isascii() or BANNED.search(v) or router.contains_secret(v) or any(x in v for x in ("#","//","/*","*/",'"',"'")) or (inline and (any(x in v for x in "\r\n;{},") or re.search(r"\b(?:return|break|continue|panic|unreachable)\b",v))):
        raise ValueError("Limited standalone safe Rust source; no assumptions or source directives.")
    depth=0
    for ch in v:
        if ch=="{":depth+=1
        if ch=="}":depth-=1
        if depth<0:raise ValueError("Unbalanced source.")
    if depth:raise ValueError("Unbalanced source.")
    return v

def validate(spec):
    if not isinstance(spec,dict) or set(spec)!={"source","proofs"}:raise ValueError("Explicit source and proofs required.")
    fragment(spec["source"],32000);proofs=spec["proofs"]
    if not isinstance(proofs,list) or not 1<=len(proofs)<=4:raise ValueError("One to four independent proofs required.")
    for p in proofs:
        if not isinstance(p,dict) or set(p)!={"parameters","statement"} or not isinstance(p["parameters"],list) or not 1<=len(p["parameters"])<=4:raise ValueError("Bounded finite parameters required.")
        names=set()
        for a in p["parameters"]:
            if not isinstance(a,dict) or set(a)!={"name","type"} or not isinstance(a["name"],str) or not PARAM.fullmatch(a["name"]) or a["name"] in names or BANNED.search(a["name"]) or a["type"] not in TYPES:raise ValueError("Invalid proof parameter.")
            names.add(a["name"])
        if not fragment(p["statement"],1000,inline=True).strip():raise ValueError("Nonempty unconditional assertion required.")
    if len({json.dumps(x,sort_keys=True) for x in proofs})!=len(proofs):raise ValueError("Duplicate proofs.")
    return spec

def bundle(root,expected):
    if not isinstance(root,str) or not isinstance(expected,str) or not re.fullmatch(r"[a-f0-9]{64}",expected):raise ValueError("Explicit pinned runtime required.")
    p=pathlib.Path(root)
    if not p.is_absolute() or p.as_posix()!=root or root.startswith("//") or ".." in p.parts or len(p.parts)<3 or p==pathlib.Path.home():raise ValueError("Dedicated Kani distribution required.")
    snap=runtime_bundle.verified(p,expected)
    for n in ("bin/kani-driver","bin/kani-compiler","bin/cbmc","bin/goto-instrument","lib/libkani.rlib","lib/libkani_macros.so","rustc-version","rust-toolchain-version"):
        if not (p/n).is_file() or (p/n).is_symlink():raise ValueError("Incomplete Kani runtime.")
    if not all(os.access(p/n,os.X_OK) for n in ("bin/kani-driver","bin/kani-compiler","bin/cbmc","bin/goto-instrument")):raise ValueError("Executable Kani distribution required.")
    if secure_files.read(p/"rustc-version",200).decode().strip()!=RUSTC or secure_files.read(p/"rust-toolchain-version",200).decode().strip()!=TOOLCHAIN:raise ValueError("Wrong pinned Kani compiler.")
    return p,snap

def harness(spec):
    out=[spec["source"]]
    for i,p in enumerate(spec["proofs"],1):
        out.extend(("#[kani::proof]",f"fn glimmer_proof_{i:02}() {{"))
        for a in p["parameters"]:out.append(f"let {a['name']}:{a['type']} = kani::any();")
        out.extend((f'assert!({p["statement"]}, "GLIMMER_PROOF_{i:02}");',"}"))
    return "\n".join(out)+"\n"

def classify(step,index):
    if not proof_qa.clean(step):return False
    o=step["output"];name=f"glimmer_proof_{index:02}";label=f"GLIMMER_PROOF_{index:02}"
    if re.findall(r"(?m)^Checking harness (.+)\.\.\.$",o)!=[name] or o.count("VERIFICATION:- SUCCESSFUL")!=1:return False
    if not o.strip().endswith("Manual Harness Summary:\nComplete - 1 successfully verified harnesses, 0 failures, 1 total."):return False
    if o.count("RESULTS:")!=1 or o.count("SUMMARY:")!=1:return False
    rows=o.split("RESULTS:",1)[1].split("SUMMARY:",1)[0]
    checks=re.findall(r"(?m)^Check ([0-9]+): (.+)$",rows)
    statuses=re.findall(r"(?m)^\s*- Status: ([A-Z_]+)$",rows)
    summary=re.findall(r"(?m)^ \*\* 0 of ([0-9]+) failed$",o)
    if len(summary)!=1 or int(summary[0])<1 or len(checks)!=int(summary[0]) or len(statuses)!=len(checks) or any(x!="SUCCESS" for x in statuses):return False
    if [int(n) for n,_ in checks]!=list(range(1,len(checks)+1)):return False
    # Require the caller's own assertion, not only compiler-produced safety checks.
    pattern=rf"(?m)^Check [0-9]+: {name}\.assertion\.[0-9]+\n\s*- Status: SUCCESS\n\s*- Description: \"\"{label}\"\"$"
    return len(re.findall(pattern,rows))==1

def run(spec,*,root,expected_sha,rust_toolchain,confirm=False):
    if confirm is not True:raise ValueError("Explicit local proof approval required.")
    spec=validate(spec);p,before=bundle(root,expected_sha);q.check_dependencies()
    rust=q.trusted_rust_toolchain(rust_toolchain)
    if rust is None or rust.name!=TOOLCHAIN:raise ValueError("Matching nightly Rust toolchain required.")
    raw=harness(spec).encode()
    result={"status":"sandbox_unavailable","source_sha256":hashlib.sha256(spec["source"].encode()).hexdigest(),"harness_sha256":hashlib.sha256(raw).hexdigest(),"runtime_tree_sha256":expected_sha,"expected_count":len(spec["proofs"]),"verified_count":0,"unwind":12,"steps":[]}
    with tempfile.TemporaryDirectory(prefix="glimmer-kani-") as directory:
        w=pathlib.Path(directory)
        def phase(work,argv,label,timeout,write=False):
            r=q.run_isolated(work,argv,label=label,timeout=timeout,adopted_bundle=p,rust=rust,writable=write);result["steps"].append(r);return r
        pre=phase(w,["/usr/bin/python3","-I","-B","-c",q.PREFLIGHT,os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],"sandbox_preflight",5)
        if not proof_qa.clean(pre) or pre["output"].strip()!="GLIMMER_SANDBOX_OK":return result
        r=phase(w,["/opt/rust/bin/rustc","--version"],"rust_version",5)
        if not proof_qa.clean(r) or r["output"].strip()!=RUSTC:return result
        base=["/usr/bin/env","LD_LIBRARY_PATH=/opt/rust/lib","PATH=/opt/adopted-bundle/bin:/opt/rust/bin:/usr/bin","RUSTC=/opt/rust/bin/rustc","RUSTUP_TOOLCHAIN="+TOOLCHAIN,"KANI_HOME=/opt/adopted-bundle","CARGO_NET_OFFLINE=true","RAYON_NUM_THREADS=1","/opt/adopted-bundle/bin/kani-driver"]
        v=phase(w,base+["--version"],"kani_version",5)
        if not proof_qa.clean(v) or v["output"].strip()!=VERSION:return result
        result["status"]="failed_or_unconfirmed"
        for i in range(1,len(spec["proofs"])+1):
            d=w/f"case{i:02}";d.mkdir();(d/"proof.rs").write_bytes(raw)
            s=phase(d,base+["/work/proof.rs","--harness",f"glimmer_proof_{i:02}","--exact","--unwind","12"],f"kani_proof_{i:02}",20,write=True)
            if secure_files.read(d/"proof.rs",64000)!=raw or bundle(root,expected_sha)!=(p,before):raise ValueError("Source or runtime changed.")
            if not classify(s,i):return result
            result["verified_count"]+=1
        result["status"]="proofs_pass";return result

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--runtime",required=True);parser.add_argument("--runtime-tree-sha256",required=True);parser.add_argument("--rust-toolchain",required=True);parser.add_argument("--confirm-execution",required=True,action="store_true");args=parser.parse_args()
    try:
        raw=sys.stdin.buffer.read(100001)
        if len(raw)>100000:raise ValueError("Input too large.")
        result=run(model_profiles.parse_arguments(raw.decode()),root=args.runtime,expected_sha=args.runtime_tree_sha256,rust_toolchain=args.rust_toolchain,confirm=args.confirm_execution)
        print(json.dumps(result,ensure_ascii=True));return 0 if result["status"]=="proofs_pass" else 3
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError):
        print("Kani QA refused or unavailable; no host fallback.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
