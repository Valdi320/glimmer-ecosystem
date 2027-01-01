"""Draft verified-code candidates without exposing or altering the caller's oracle."""
import argparse,copy,hashlib,hmac,json,sys
from . import quality_dispatch as dispatch,model_profiles,router
from .cli import LocalModel,bounded_input
from .planner import plan_text

# Each adapter owns its validator and harness. The model supplies one source
# field, not evidence, runtime settings, expected outputs, tests or proofs.
DRAFTS={
    "kani":("source","fn draft() {}","Standalone safe Rust function(s). No attributes, macros, comments, strings, assumptions, unsafe or I/O. Use the exact signature stated in the objective."),
    "proptest":("source","pub fn evaluate(x:i64)->i64 {x}","Exactly a standalone Rust public function evaluate(x:i64)->i64, no I/O, no dependencies."),
    "criterion":("candidate","pub fn evaluate(x:i64)->i64 {x}","Exactly a standalone Rust public function evaluate(x:i64)->i64. Optimize the objective without changing semantics, no I/O, no dependencies."),
}
SYSTEM=("Draft the requested standalone code only. You have no tools or ability to execute. "
        'Return exactly JSON {"source": "..."} without markdown or other fields. '
        "Do not invent test results, tests, proof statements, runtime paths or commands. "
        "The validation contract is restrictive. The independent oracle is not supplied to you.")

def prepare(request):
    if not isinstance(request,dict) or set(request)!={"tool","objective","oracle"}:
        raise ValueError("Explicit tool, objective and independent oracle required.")
    tool=request["tool"]
    if not isinstance(tool,str) or tool not in DRAFTS:raise ValueError("Unsupported guided adapter.")
    objective=plan_text(request["objective"],4000,"objective")
    if router.contains_secret(objective):raise ValueError("Potentially sensitive objective.")
    oracle=request["oracle"]
    if not isinstance(oracle,dict):raise ValueError("Independent oracle object required.")
    field,placeholder,_=DRAFTS[tool]
    if field in oracle:raise ValueError("The oracle cannot supply the drafted field.")
    # Validate exactly the same shape as the downstream adapter, using only
    # a harmless source placeholder. The runtime remains outside this call.
    spec=copy.deepcopy(oracle);spec[field]=placeholder
    dispatch.TOOLS[tool][0].validate(spec)
    bound={"tool":tool,"objective":objective,"oracle":copy.deepcopy(oracle)}
    if len(dispatch.canonical(bound))>95000:raise ValueError("Request too large.")
    return {"tool":tool,"objective":objective,"oracle_sha256":dispatch.digest(oracle),
            "approval":dispatch.digest(bound),"execution_performed":False}

def propose(model,request,approval,*,confirm_local_disclosure=False):
    if confirm_local_disclosure is not True:raise ValueError("Explicit local model disclosure required.")
    p=prepare(request)
    if not isinstance(approval,str) or not hmac.compare_digest(approval,p["approval"]):
        raise ValueError("Reviewed request changed.")
    tool=p["tool"];field,_,contract=DRAFTS[tool]
    # The model never receives the caller's oracle, baseline, runtime, paths or hashes.
    oracle=copy.deepcopy(request["oracle"])
    body=json.dumps({"objective":p["objective"],"contract":contract},ensure_ascii=False)
    answer=model_profiles.parse_arguments(model.ask([{"role":"system","content":SYSTEM},{"role":"user","content":body}],effort="high"))
    if not isinstance(answer,dict) or set(answer)!={"source"} or not isinstance(answer["source"],str):
        raise ValueError("Exactly one source field required.")
    source=answer["source"]
    if not source.strip() or source.lstrip().startswith("```") or router.contains_secret(source):
        raise ValueError("Invalid or potentially sensitive source.")
    if prepare(request)!=p:raise ValueError("Reviewed request changed during proposal.")
    spec=copy.deepcopy(oracle);spec[field]=source
    spec=dispatch.TOOLS[tool][0].validate(spec)
    if dispatch.digest({k:v for k,v in spec.items() if k!=field})!=p["oracle_sha256"]:
        raise ValueError("Independent oracle changed.")
    return {"status":"draft_only","tool":tool,"spec":spec,"source_sha256":hashlib.sha256(source.encode()).hexdigest(),
            "oracle_sha256":p["oracle_sha256"],"proposal_sha256":dispatch.digest({"tool":tool,"spec":spec}),
            "execution_performed":False,"verified":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("preview","propose"))
    parser.add_argument("--approve")
    parser.add_argument("--confirm-local-disclosure",action="store_true")
    parser.add_argument("--endpoint");parser.add_argument("--model")
    parser.add_argument("--context",type=int,default=32768)
    parser.add_argument("--max-tokens",type=int,default=1024)
    parser.add_argument("--auth-env");parser.add_argument("--reasoning",action="store_true")
    parser.add_argument("--seconds",type=int,default=60)
    a=parser.parse_args();a.calls=1
    try:
        req=model_profiles.parse_arguments(bounded_input(100000))
        if a.action=="preview":
            if a.approve or a.confirm_local_disclosure or a.endpoint or a.model or a.auth_env or a.reasoning:
                raise ValueError("Preview does not contact a model.")
            result=prepare(req)|{"status":"review_ready"}
        else:
            if not (a.endpoint and a.model and 1<=a.seconds<=180):raise ValueError("Explicit local model and bounded deadline required.")
            result=propose(LocalModel(a),req,a.approve,confirm_local_disclosure=a.confirm_local_disclosure)
        print(json.dumps(result,ensure_ascii=True));return 0
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError,OverflowError,RecursionError):
        print("Quality candidate refused or unconfirmed; no execution.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
