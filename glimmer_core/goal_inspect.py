"""Read-only text-run recovery guidance, without model or state changes."""
import argparse
import json
import sys
from .goals import GoalStore, pending_attempt, session_id
from .goal_run import operation_id, MAX_STEPS

def inspect_run(store,goal,run_id):
    goal=session_id(goal);run_id=session_id(run_id)
    state=store.get()
    existing=([state["active"]] if state["active"] else [])+state["archive"]+state["queue"]
    record=next((x for x in existing if x["id"]==goal),None)
    if record is None:raise ValueError("Unknown goal.")
    ids={operation_id(run_id,i):i for i in range(1,MAX_STEPS+1)}
    matches=[a for a in state.get("attempts",[]) if a["id"] in ids]
    if any(a["goal"]!=goal for a in matches):
        raise ValueError("Run conflicts with a different goal; choose explicit correct identity.")
    matches.sort(key=lambda a:ids[a["id"]])
    rows=[{"index":ids[a["id"]],"attempt":a["id"],"seconds":a["seconds"],"status":a["status"],
           "result_sha256":a["result_sha256"]} for a in matches]
    pending=pending_attempt(state)
    if pending:
        recommendation=("inspect_and_explicitly_recover_recorded" if pending["status"]=="recorded" else "inspect_and_explicitly_abandon_uncertain")
        if pending["goal"]!=goal or pending["id"] not in ids:recommendation="resolve_other_pending_attempt_first"
    elif state["active"] is None or state["active"]["id"]!=goal or record["status"]!="running":recommendation="goal_not_currently_running"
    elif record["remaining"]<=0:recommendation="no_remaining_budget"
    elif rows:recommendation="use_fresh_run_id_and_explicit_new_step_budget"
    else:recommendation="no_matching_attempts_choose_explicit_run"
    return {"status":"inspection_only","goal":goal,"run_id":run_id,"revision":state["revision"],
            "goal_status":record["status"],"goal_remaining":record["remaining"],"observed_attempts":rows,
            "observed_reserved_seconds":sum(a["seconds"] for a in rows),
            "observed_finalized":sum(a["status"]=="finalized" for a in rows),
            "observed_abandoned":sum(a["status"]=="abandoned" for a in rows),
            "original_planned_steps":None,"original_run_completion_proven":False,
            "pending_attempt":({"id":pending["id"],"goal":pending["goal"],"status":pending["status"]} if pending else None),
            "recommendation":recommendation,"model_called":False,"state_changed":False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store",required=True)
    parser.add_argument("--goal",required=True)
    parser.add_argument("--run-id",required=True)
    args=parser.parse_args()
    try:
        result=inspect_run(GoalStore(args.store),args.goal,args.run_id)
        print(json.dumps(result,ensure_ascii=False));return 0
    except (ValueError,OSError,RuntimeError,TypeError,UnicodeError,KeyError):
        print("Inspection refused; no state change or model call.",file=sys.stderr);return 2

if __name__=="__main__":sys.exit(main())
