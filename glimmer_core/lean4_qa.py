"""Fixed Lean 4 Nat-core theorem checks with actual axiom-dependency receipts."""
import argparse,hashlib,json,os,pathlib,re,sys,tempfile
from . import code_qa as q,model_profiles,proof_qa,runtime_bundle,secure_files,router
VERSION="Lean (version 4.37.1, x86_64-unknown-linux-gnu, commit 6be762c4573d467cf3159beda61a8e74cc269a36, Release)"
PREFIX="prelude\nimport Init.Data.Nat.Basic\n"
BANNED=re.compile(r"\b(?:axiom|sorry|sorryAx|admit|unsafe|partial|set_option|run_tac|run_elab|elab|macro|syntax|import|prelude|namespace|section|initialize|builtin_initialize|extern|implemented_by|native_decide|ofReduceBool|trustCompiler|glimmerProof[0-9]*)\b",re.I)

def fragment(text,maximum,inline=False):
    v=q.safe_text(text,maximum)
    if router.contains_secret(v) or BANNED.search(v) or any(x in v for x in ("#","/-","-/","--","@[")) or (inline and any(x in v for x in "\r\n;")):
        raise ValueError("Restricted standalone core without directives, unsafe proofs or explicit axioms.")
    return v

def validate(spec):
    if not isinstance(spec,dict) or set(spec)!={"source","mode","cases"}:raise ValueError("Explicit source, mode and cases required.")
    source=fragment(spec["source"],32000);mode=spec["mode"];cases=spec["cases"]
    if mode not in ("check","test","prove") or not isinstance(cases,list) or len(cases)>16 or (mode=="check" and (cases or not source.strip())) or (mode!="check" and not cases):raise ValueError("Check requires source and no cases; test/prove requires one to sixteen distinct cases.")
    for case in cases:
        if mode=="test":
            if not isinstance(case,dict) or set(case)!={"function","arguments","expected"} or not isinstance(case["function"],str) or not re.fullmatch(r"[a-z][A-Za-z0-9_]{0,39}",case["function"]) or BANNED.search(case["function"]):raise ValueError("Explicit natural-number function required.")
            if not isinstance(case["arguments"],list) or not 1<=len(case["arguments"])<=4 or any(type(x) is not int or not 0<=x<=1000 for x in case["arguments"]) or type(case["expected"]) is not int or not 0<=case["expected"]<=10000:raise ValueError("Natural-number bounds exceeded.")
        elif not isinstance(case,dict) or set(case)!={"statement","proof"} or not all(fragment(case[x],1000,inline=True).strip() for x in ("statement","proof")):
            raise ValueError("Separately stated proposition and one-line proof required.")
    if len({json.dumps(x,sort_keys=True) for x in cases})!=len(cases):raise ValueError("Duplicate cases.")
    return spec

def bundle(root,expected):
    if not isinstance(root,str) or not isinstance(expected,str) or not re.fullmatch(r"[a-f0-9]{64}",expected):raise ValueError("Explicit pinned runtime required.")
    p=pathlib.Path(root)
    if not p.is_absolute() or p.as_posix()!=root or root.startswith("//") or ".." in p.parts or len(p.parts)<3 or p==pathlib.Path.home():raise ValueError("Dedicated core runtime required.")
    snapshot=runtime_bundle.verified(p,expected)
    for n in ("bin/lean","lib/lean/libleanshared.so","lib/lean/Init/Data/Nat/Basic.olean","lib/lean/Init/Data/Nat/Basic.olean.private","lib/lean/Init/Data/Nat/Basic.olean.server"):
        if not (p/n).is_file() or (p/n).is_symlink():raise ValueError("Required Nat-core files missing.")
    if not os.access(p/"bin/lean",os.X_OK):raise ValueError("Fixed Lean executable required.")
    return p,snapshot

def harness(spec):
    lines=[]
    for i,case in enumerate(spec["cases"],1):
        name=f"glimmerProof{i:02}"
        if spec["mode"]=="test":
            statement=f"({case['function']} {' '.join(map(str,case['arguments']))} : Nat) = {case['expected']}"
            proof="rfl"
        else:statement=case["statement"];proof=case["proof"]
        lines.extend((f"theorem {name} : {statement} := {proof}",f"#print axioms {name}"))
    return "\n".join(lines)+"\n"

def classify(step,count):
    if not proof_qa.clean(step):return "failed_or_unconfirmed"
    expected="\n".join(f"'glimmerProof{i:02}' does not depend on any axioms" for i in range(1,count+1))
    return ("proofs_pass" if count else "check_pass") if step["output"].strip()==expected else "failed_or_unconfirmed"

def run(spec,*,root,expected_sha,confirm=False):
    if confirm is not True:raise ValueError("Explicit local check approval required.")
    spec=validate(spec);p,before=bundle(root,expected_sha);q.check_dependencies()
    raw=spec["source"].encode();tests=harness(spec).encode();main=PREFIX.encode()+raw+b"\n"+tests
    result={"status":"sandbox_unavailable","source_sha256":hashlib.sha256(raw).hexdigest(),"assertions_sha256":hashlib.sha256(tests).hexdigest(),"runtime_tree_sha256":expected_sha,"expected_count":len(spec["cases"]),"confirmed_count":0,"steps":[]}
    with tempfile.TemporaryDirectory(prefix="glimmer-lean4-") as directory:
        w=pathlib.Path(directory);(w/"Main.lean").write_bytes(main)
        def phase(argv,label,timeout):
            s=q.run_isolated(w,argv,label=label,timeout=timeout,adopted_bundle=p);result["steps"].append(s);return s
        pre=phase(["/usr/bin/python3","-I","-B","-c",q.PREFLIGHT,os.readlink("/proc/self/ns/net"),os.readlink("/proc/self/ns/pid")],"sandbox_preflight",5)
        if not proof_qa.clean(pre) or pre["output"].strip()!="GLIMMER_SANDBOX_OK":return result
        v=phase(["/opt/adopted-bundle/bin/lean","--version"],"lean_version",5)
        if not proof_qa.clean(v) or v["output"].strip()!=VERSION:return result
        s=phase(["/opt/adopted-bundle/bin/lean","-M","640","-j","1","-t","0","Main.lean"],"lean_check_axioms",20)
        if secure_files.read(w/"Main.lean",64000)!=main or bundle(root,expected_sha)!=(p,before):raise ValueError("Source or runtime changed.")
        result["status"]=classify(s,len(spec["cases"]))
        if result["status"]=="proofs_pass":result["confirmed_count"]=len(spec["cases"])
        return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime",required=True);parser.add_argument("--runtime-tree-sha256",required=True);parser.add_argument("--confirm-execution",required=True,action="store_true");args=parser.parse_args()
    try:
        raw=sys.stdin.buffer.read(100001)
        if len(raw)>100000:raise ValueError("Input too large.")
        result=run(model_profiles.parse_arguments(raw.decode()),root=args.runtime,expected_sha=args.runtime_tree_sha256,confirm=args.confirm_execution)
        print(json.dumps(result,ensure_ascii=True));return 0 if result["status"] in ("check_pass","proofs_pass") else 3
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError):
        print("Lean QA refused or unavailable; no host fallback.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
