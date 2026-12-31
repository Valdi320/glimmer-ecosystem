"""One explicit reviewed entry point for the eleven bounded quality tools."""
import argparse,hashlib,hmac,json,pathlib,re,sys
from . import (model_profiles,kani_qa,verus_qa,lean4_qa,idris2_qa,roc_qa,
               proptest_qa,criterion_qa,flix_qa,koka_qa,experimental_qa)

BASE={"root","expected_sha"}
RUST=BASE|{"rust_toolchain"}
LINK={"zig_toolchain"}
# Only fixed, reviewed adapters; no dynamic module imports, executable names,
# model-supplied argv, or unrestricted shell dispatch.
TOOLS={
 "kani":(kani_qa,RUST,set(),"Bounded finite-type Rust assertions",{"source":"str","proofs":"list"}),
 "verus":(verus_qa,RUST,set(),"Unconditional mathematical Rust proofs",{"source":"str","proofs":"list"}),
 "lean4":(lean4_qa,BASE,set(),"Standalone Nat-core axiom-free propositions",{"source":"str","mode":"check/test/prove","cases":"list"}),
 "idris2":(idris2_qa,BASE,set(),"Total type and natural-number equality checks",{"source":"str","mode":"check/test","cases":"list"}),
 "roc":(roc_qa,{"binary","expected_sha"},set(),"Standalone pure expectations",{"module":"str","source":"str","mode":"check/test","expectations":"list"}),
 "proptest":(proptest_qa,RUST,LINK,"Seeded 256-case integer Rust property checks",{"source":"str","expected":"arithmetic expression","minimum":"int","maximum":"int","seed":"int"}),
 "criterion":(criterion_qa,RUST,LINK,"Correctness-gated Rust function benchmarks",{"baseline":"str","candidate":"str","cases":"list","benchmark_input":"int"}),
 "flix":(flix_qa,BASE,set(),"Standalone type and named assertion checks",{"source":"str","mode":"check/test","cases":"list"}),
 "koka":(koka_qa,{"koka","koka_sha","linker","linker_sha"},set(),"Standalone compile and exact output checks",{"source":"str","mode":"check/test","expected_stdout":"str/null"}),
 "bend2":(experimental_qa,BASE,set(),"Pure CPU check and exact output",{"language":"bend2","source":"str","mode":"check/test","expected_stdout":"str/null"}),
 "lobster":(experimental_qa,BASE,set(),"Standalone CPU check and exact output",{"language":"lobster","source":"str","mode":"check/test","expected_stdout":"str/null"}),
}
PASS={"check_pass","tests_pass","proofs_pass","properties_pass","measured"}
SHA_KEYS={"expected_sha","koka_sha","linker_sha"}
HASH=re.compile(r"[a-f0-9]{64}")

def canonical(x):
    return json.dumps(x,ensure_ascii=True,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")
def digest(x):return hashlib.sha256(canonical(x)).hexdigest()

def catalog():
    return [{"tool":name,"purpose":purpose,"spec_fields":fields,"required_runtime":sorted(req),"optional_runtime":sorted(opt)}
            for name,(_,req,opt,purpose,fields) in TOOLS.items()]

def validate(request):
    if not isinstance(request,dict) or set(request)!={"tool","spec","runtime"} or not isinstance(request["tool"],str) or request["tool"] not in TOOLS:
        raise ValueError("Explicit selected quality tool, spec and runtime required.")
    tool=request["tool"];module,required,optional,_,_=TOOLS[tool]
    runtime=request["runtime"]
    if not isinstance(runtime,dict) or not required<=set(runtime)<=required|optional:raise ValueError("Exact adapter runtime fields required.")
    for key,value in runtime.items():
        if not isinstance(value,str) or not 1<=len(value)<=4096 or "\0" in value or "\n" in value or "\r" in value:raise ValueError("Invalid runtime field.")
        if key in SHA_KEYS:
            if not HASH.fullmatch(value):raise ValueError("Explicit runtime digest required.")
        else:
            p=pathlib.Path(value)
            if not p.is_absolute() or p.as_posix()!=value or value.startswith("//") or ".." in p.parts or len(p.parts)<3:raise ValueError("Explicit normalized absolute runtime path required.")
    spec=module.validate(request["spec"])
    if tool in ("bend2","lobster") and spec["language"]!=tool:raise ValueError("Selected experimental language differs from spec.")
    if len(canonical(request))>150000:raise ValueError("Request too large.")
    return {"tool":tool,"spec":spec,"runtime":runtime}

def preview(request):
    p=validate(request)
    return {"status":"review_ready","tool":p["tool"],"spec_sha256":digest(p["spec"]),
            "runtime_sha256":digest(p["runtime"]),"approval":digest(p),
            "runtime_verified":False,"execution_performed":False}

def run(request,approval,*,confirm=False):
    if confirm is not True:raise ValueError("Explicit reviewed local execution required.")
    p=validate(request)
    if not isinstance(approval,str) or not hmac.compare_digest(approval,digest(p)):raise ValueError("Reviewed request changed.")
    module=TOOLS[p["tool"]][0]
    # Every adapter independently verifies the runtime pin and sandbox, and
    # checks the exact observed result. No adapter result is promoted here.
    result=module.run(p["spec"],confirm=True,**p["runtime"])
    if not isinstance(result,dict) or not isinstance(result.get("status"),str):raise ValueError("Adapter did not return a valid result.")
    return {"status":result["status"],"tool":p["tool"],"approval":approval,
            "execution_performed":True,"adapter_result":result,
            "universal_correctness_certified":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("catalog","preview","run"))
    parser.add_argument("--approve")
    parser.add_argument("--confirm-execution",action="store_true")
    a=parser.parse_args()
    try:
        if a.action=="catalog":
            if a.approve or a.confirm_execution:raise ValueError("Catalog is informational.")
            print(json.dumps({"tools":catalog(),"execution_performed":False},ensure_ascii=True));return 0
        raw=sys.stdin.buffer.read(150001)
        if len(raw)>150000:raise ValueError("Input too large.")
        request=model_profiles.parse_arguments(raw.decode("utf-8"))
        if a.action=="preview":
            if a.approve or a.confirm_execution:raise ValueError("Preview does not execute.")
            result=preview(request)
        else:result=run(request,a.approve,confirm=a.confirm_execution)
        print(json.dumps(result,ensure_ascii=True))
        return 0 if result["status"] in PASS|{"review_ready"} else 3
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError,OverflowError,RecursionError):
        print("Quality verification refused or unconfirmed; no host fallback.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
