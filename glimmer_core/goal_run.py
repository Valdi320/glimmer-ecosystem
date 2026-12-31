"""Explicit bounded multi-step text goal runner; no automatic recovery or tools."""
import argparse
import hashlib
import json
import sys
from .goals import GoalStore,integer,session_id,pending_attempt,MAX_ATTEMPT_SECONDS,MAX_OPS
from .goal_worker import step
from .cli import LocalModel

MAX_STEPS=8

def operation_id(run_id,index):
    return hashlib.sha256(("glimmer-text-run-v1:"+session_id(run_id)+":"+str(index)).encode()).hexdigest()[:32]

def run_steps(factory,store,goal,run_id,revision,seconds,steps,*,confirm_local_disclosure=False):
    goal=session_id(goal);run_id=session_id(run_id)
    integer(seconds,1,MAX_ATTEMPT_SECONDS);integer(steps,1,MAX_STEPS);integer(revision,0,MAX_OPS)
    if confirm_local_disclosure is not True:raise ValueError("Explicit local model disclosure required.")
    state=store.get()
    ids={operation_id(run_id,i) for i in range(1,MAX_STEPS+1)}
    if any(a["id"] in ids for a in state.get("attempts",[])):
        return {"status":"run_id_already_used_no_call","receipts":[]},3
    if state["revision"]!=revision or not state["active"] or state["active"]["id"]!=goal or state["active"]["status"]!="running" or pending_attempt(state):
        raise ValueError("Explicit current running goal with no unresolved attempt required.")
    receipts=[]
    expected=revision
    def outcome(status,rc):
        current=store.get()
        return {"status":status,"receipts":receipts,"revision":current["revision"],"goal":current["active"] and current["active"]["id"],"remaining":current["active"] and current["active"]["remaining"]},rc
    for index in range(1,steps+1):
        current=store.get();active=current["active"]
        # Never silently adopt a changed revision or another goal.
        if current["revision"]!=expected or not active or active["id"]!=goal or active["status"]!="running" or pending_attempt(current):
            return outcome("goal_changed_or_paused",3)
        if active["remaining"]<seconds:return outcome("insufficient_remaining_budget",3)
        oid=operation_id(run_id,index)
        try:
            result,rc=step(factory(seconds),store,goal,oid,expected,seconds,confirm_local_disclosure=True)
        except (ValueError,OSError,RuntimeError,TypeError):
            return outcome("step_refused_inspect_state",3)
        if rc!=0:return outcome("step_incomplete_inspect_state",3)
        receipts.append({"attempt":oid,"result_sha256":result["result_sha256"],"remaining":result["remaining"]})
        # Reserve, record, finalize are three durable commits. Additional user
        # operations (including pause/resume) stop the chain conservatively.
        expected+=3
        current=store.get()
        if current["revision"]!=expected or not current["active"] or current["active"]["id"]!=goal:
            return outcome("goal_changed_or_paused",3)
        if current["active"]["status"]!="running":
            return outcome("goal_elapsed_or_paused",0 if current["active"]["status"]=="elapsed" else 3)
    return outcome("authorized_steps_finished",0)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store",required=True)
    parser.add_argument("--goal",required=True)
    parser.add_argument("--run-id",required=True)
    parser.add_argument("--revision",type=int,required=True)
    parser.add_argument("--seconds",type=int,required=True,help="Conservative reservation per step.")
    parser.add_argument("--steps",type=int,required=True)
    parser.add_argument("--endpoint",required=True)
    parser.add_argument("--model",required=True)
    parser.add_argument("--context",type=int,default=32768)
    parser.add_argument("--max-tokens",type=int,default=1024)
    parser.add_argument("--auth-env")
    parser.add_argument("--reasoning",action="store_true")
    parser.add_argument("--confirm-local-disclosure",action="store_true",required=True)
    args=parser.parse_args()
    args.calls=1
    try:
        # Construct a fresh bounded adapter for each independently reserved step.
        result,rc=run_steps(lambda seconds: LocalModel(args),GoalStore(args.store),args.goal,args.run_id,args.revision,args.seconds,args.steps,confirm_local_disclosure=args.confirm_local_disclosure)
        print(json.dumps(result,ensure_ascii=False));return rc
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError):
        print("Goal run refused; inspect durable status.",file=sys.stderr);return 2

if __name__=="__main__":
    sys.exit(main())
