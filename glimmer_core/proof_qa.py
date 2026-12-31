"""Portable ProofGate profile for bounded, independently specified console regressions."""
import argparse,hashlib,hmac,json,os,pathlib,re,stat,sys,tempfile
from . import code_qa,secure_files,model_profiles

STATES=("source","contract","tools","positive","negative","tests","interaction","unchanged")

def digest(raw):return hashlib.sha256(raw).hexdigest()
def canonical(value):return json.dumps(value,ensure_ascii=True,sort_keys=True,separators=(",",":")).encode()
def source_hash(source):return digest(source.encode("utf-8"))

def specification(value):
    if not isinstance(value,dict) or set(value)!={"source","mutant","contract"}:raise ValueError("Invalid proof request.")
    contract=value["contract"]
    if not isinstance(contract,dict) or not {"language","cases"}<=set(contract)<={"language","cases","timeout","standard"} or contract["language"] not in ("python","rust"):raise ValueError("Only bounded Python and Rust console contracts.")
    common={"mode":"test",**contract}
    pos=code_qa.validate({"source":value["source"],**common});neg=code_qa.validate({"source":value["mutant"],**common})
    if pos["source"]==neg["source"]:raise ValueError("Distinct mutant required.")
    cases=pos["cases"]
    if not 2<=len(cases)<=4 or len(set(c["stdin"] for c in cases))!=len(cases) or pos["timeout"]>5:raise ValueError("Two to four different explicit inputs, timeout <=5s required.")
    contract={k:pos[k] for k in ("language","mode","cases","timeout","standard")}
    return pos,neg,contract

def trusted_solver(value):
    if not isinstance(value,str) or not 1<=len(value)<=4096:raise ValueError("Explicit solver binary required.")
    p=pathlib.Path(value)
    if not p.is_absolute() or ".." in p.parts or p.name!="constraints-solver":raise ValueError("Select exact constraints solver.")
    with secure_files.directory_fd(p.parent):
        if p.is_symlink() or not p.is_file() or not os.access(p,os.X_OK):raise ValueError("Trusted real solver required.")
    return p

def file_hash(p):
    p=pathlib.Path(p).resolve(strict=True)
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW)
    try:
        st=os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or not 1<=st.st_size<=128*1024*1024:raise ValueError("Invalid tool file.")
        h=hashlib.sha256();length=0
        while True:
            x=os.read(fd,1024*1024)
            if not x:break
            length+=len(x)
            if length>128*1024*1024:raise ValueError("Tool exceeds bound.")
            h.update(x)
        after=os.fstat(fd)
        if (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns)!=(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns) or length!=st.st_size:raise ValueError("Tool changed.")
        return h.hexdigest()
    finally:os.close(fd)

def tool_snapshot(language,solver,rust_toolchain=None):
    code_qa.check_dependencies()
    paths={k:code_qa.SYSTEM/k for k in code_qa.REQUIRED}
    paths["proof_solver"]=trusted_solver(solver)
    if language=="rust":
        rust=code_qa.trusted_rust_toolchain(rust_toolchain)
        if rust is None:raise ValueError("Explicit Rust toolchain required.")
        paths["rustc"]=rust/"bin/rustc"
        paths["cc"]=code_qa.SYSTEM/"cc"
    elif rust_toolchain is not None:raise ValueError("Rust tools only for Rust.")
    return {k:file_hash(v) for k,v in sorted(paths.items())}

def binding(value,*,solver,rust_toolchain=None):
    pos,neg,contract=specification(value)
    tools=tool_snapshot(pos["language"],solver,rust_toolchain)
    b={"source_sha256":source_hash(pos["source"]),"mutant_sha256":source_hash(neg["source"]),"contract_sha256":digest(canonical(contract)),"selected_tool_sha256":tools}
    return b|{"binding_sha256":digest(canonical(b))}

def clean(step):
    return isinstance(step,dict) and type(step.get("returncode")) is int and step["returncode"]==0 and step.get("timeout") is False and step.get("output_incomplete") is False and isinstance(step.get("output"),str)

def evaluate(result,spec):
    steps=result.get("steps") if isinstance(result,dict) else None
    cases=result.get("cases") if isinstance(result,dict) else None
    expected=spec["cases"]
    pre=isinstance(steps,list) and bool(steps) and clean(steps[0]) and steps[0].get("phase")=="sandbox_preflight" and steps[0]["output"].strip()=="GLIMMER_SANDBOX_OK"
    if not isinstance(steps,list) or not isinstance(cases,list) or len(steps)!=len(expected)+2 or len(cases)!=len(expected):
        return {"complete":False,"pass":False,"mismatches":0,"sandbox":pre}
    compile_ok=clean(steps[1]) and steps[1].get("phase")=="compile"
    mismatch=0
    for i,(step,case,want) in enumerate(zip(steps[2:],cases,expected),1):
        if not clean(step) or step.get("phase")!="case_"+str(i) or not isinstance(case,dict) or case.get("case")!=i:return {"complete":False,"pass":False,"mismatches":0,"sandbox":pre}
        eq=step["output"]==want["expected_stdout"]
        if case.get("passed") is not eq:return {"complete":False,"pass":False,"mismatches":0,"sandbox":pre}
        mismatch+=not eq
    complete=pre and compile_ok and result.get("status")==("tests_pass" if not mismatch else "test_failure_or_infrastructure_failure")
    return {"complete":complete,"pass":complete and not mismatch,"mismatches":mismatch if complete else 0,"sandbox":pre}

def rust_decision(solver,states):
    binary=trusted_solver(solver)
    with tempfile.TemporaryDirectory(prefix="glimmer-proofgate-") as directory:
        w=pathlib.Path(directory)
        pre=code_qa.run_isolated(w,["/usr/bin/python3","-I","-B","-c",code_qa.PREFLIGHT,os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],timeout=5,proof_solver=binary,label="proofgate-preflight")
        if not clean(pre) or pre["output"].strip()!="GLIMMER_SANDBOX_OK":raise ValueError("Gate sandbox unavailable.")
        r=code_qa.run_isolated(w,["/opt/proof-solver","proofgate",*[str(states[k]) for k in STATES]],timeout=5,proof_solver=binary,label="proofgate")
        if not clean(r) or r["output"].strip() not in ("ADMITTED","REJECTED"):raise ValueError("Gate unavailable.")
        return r["output"].strip()=="ADMITTED"

def verify(value,*,solver,expected_binding,confirm=False,rust_toolchain=None,runner=code_qa.run,gate=rust_decision):
    if confirm is not True or not isinstance(expected_binding,str) or not re.fullmatch(r"[a-f0-9]{64}",expected_binding):raise ValueError("Explicit reviewed binding and execution approval required.")
    pos,neg,contract=specification(value)
    opts={"solver":solver,"rust_toolchain":rust_toolchain}
    before=binding(value,**opts)
    if not hmac.compare_digest(before["binding_sha256"],expected_binding):raise ValueError("Binding changed.")
    reverse={**pos,"cases":list(reversed(pos["cases"]))}
    specs=(pos,neg,reverse);results=[];obs=[]
    for spec in specs:
        r=runner(spec,rust_toolchain=rust_toolchain)
        results.append(r);obs.append(evaluate(r,spec))
    a,b,c=obs
    after=binding(value,**opts)
    flags={"source":all(r.get("source_sha256")==source_hash(s["source"]) for r,s in zip(results,specs)),
           "contract":before["contract_sha256"]==digest(canonical(contract)) and before["binding_sha256"]==expected_binding,
           "tools":before["selected_tool_sha256"]==after["selected_tool_sha256"] and all(o["sandbox"] for o in obs),
           "positive":a["pass"],"negative":b["complete"] and b["mismatches"]>0,
           "tests":all(o["complete"] for o in obs),
           "interaction":c["pass"],
           "unchanged":before==after and all(r.get("source_unchanged") is True for r in results)}
    states={k:1 if flags[k] else 2 for k in STATES}
    rust=gate(solver,states);independent=all(states[k]==1 for k in STATES)
    if type(rust) is not bool or rust!=independent:raise ValueError("Gate cross-check mismatch.")
    if binding(value,**opts)!=before:raise ValueError("Binding changed after gate.")
    return {"status":"bounded_regression_verified" if rust else "not_verified","binding":before,"states":states,"observations":{"positive":a,"mutant":b,"reordered_interaction":c},"rust_gate_agrees":True,"admitted":rust,"full_program_correctness_certified":False,"formal_proof_certified":False,"production_actions_executed":False},0 if rust else 3

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("preview","run"));parser.add_argument("--solver",required=True)
    parser.add_argument("--rust-toolchain")
    parser.add_argument("--expected-binding");parser.add_argument("--confirm-execution",action="store_true")
    a=parser.parse_args()
    try:
        raw=sys.stdin.buffer.read(1_000_001)
        if len(raw)>1_000_000:raise ValueError("Oversized input.")
        req=model_profiles.parse_arguments(raw.decode("utf-8"))
        opts={"solver":a.solver,"rust_toolchain":a.rust_toolchain}
        if a.action=="preview":
            if a.expected_binding is not None or a.confirm_execution:raise ValueError("Preview does not execute candidate.")
            print(json.dumps(binding(req,**opts),ensure_ascii=True));return 0
        r,rc=verify(req,expected_binding=a.expected_binding,confirm=a.confirm_execution,**opts)
        print(json.dumps(r,ensure_ascii=True));return rc
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError,OverflowError,RecursionError):
        print("ProofGate refused or incomplete; no correctness claim.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
