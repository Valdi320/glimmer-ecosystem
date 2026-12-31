"""Portable durable goal state machine. Explicit records only, no execution."""
import copy
import hashlib
import json
import re
from .session_store import Store, session_id
from . import secure_files
from .model_profiles import parse_arguments

LIMIT=250_000
MAX_OPS=512
MAX_GOALS=64
MAX_QUEUE=16
MAX_CHECKPOINTS=64
MAX_SECONDS=12*3600
TERMINAL={"cancelled","elapsed","completed","replaced"}
STATUSES=TERMINAL|{"queued","paused","running"}
HASH=re.compile(r"[a-f0-9]{64}\Z")
FILE="goals.json"
MAX_ATTEMPTS=64
MAX_GOAL_ATTEMPTS=16
MAX_ATTEMPT_SECONDS=120
MAX_RESULT=3000
PENDING={"reserved","recorded"}
RESERVE_NOTE="Text attempt reserved; full seconds charged before call."


def text(value, maximum):
    if not isinstance(value,str) or not 1<=len(value.strip())<=maximum or any(ord(c)<32 and c not in "\n\t" for c in value):
        raise ValueError("Invalid text.")
    value.encode("utf-8")
    return value.strip()


def integer(value, low, high):
    if type(value) is not int or not low<=value<=high:
        raise ValueError("Invalid integer.")
    return value


def exact(obj,keys):
    if not isinstance(obj,dict) or set(obj)!=set(keys.split()):
        raise ValueError("Invalid fields.")


def canonical(obj):
    raw=json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")
    if len(raw)>LIMIT:raise ValueError("Goal store full; state remains intact.")
    return raw


def validate_goal(goal):
    exact(goal,"id objective budget remaining status checkpoints")
    session_id(goal["id"]);text(goal["objective"],2000)
    integer(goal["budget"],60,MAX_SECONDS)
    integer(goal["remaining"],0,goal["budget"])
    status=goal["status"]
    if status not in STATUSES:raise ValueError("Invalid goal state.")
    cps=goal["checkpoints"]
    if not isinstance(cps,list) or len(cps)>MAX_CHECKPOINTS:raise ValueError("Invalid checkpoint list.")
    elapsed=0; seen=set()
    for cp in cps:
        exact(cp,"id elapsed note")
        sid=session_id(cp["id"])
        if sid in seen:raise ValueError("Duplicate checkpoint.")
        seen.add(sid)
        elapsed+=integer(cp["elapsed"],1,goal["budget"])
        text(cp["note"],1000)
    if goal["budget"]-elapsed!=goal["remaining"]:
        raise ValueError("Invalid remaining budget.")
    if (status=="elapsed") != (goal["remaining"]==0):
        raise ValueError("Invalid elapsed state.")
    if status=="queued" and cps:raise ValueError("Queued goal cannot have checkpoints.")
    return seen


def validate_state(state):
    if not isinstance(state,dict) or type(state.get("format")) is not int or state["format"] not in (1,2):raise ValueError("Unknown format.")
    exact(state,"format revision active queue archive operations"+(" attempts" if state["format"]==2 else ""))
    integer(state["revision"],0,MAX_OPS)
    queue,archive,ops=state["queue"],state["archive"],state["operations"]
    if not isinstance(queue,list) or len(queue)>MAX_QUEUE or not isinstance(archive,list) or not isinstance(ops,list) or len(ops)!=state["revision"]:
        raise ValueError("Invalid collections.")
    active=state["active"]
    goals=queue+archive+([active] if active is not None else [])
    if len(goals)>MAX_GOALS:raise ValueError("Goal history full.")
    seen=set(); checkpoints=set()
    for goal in goals:
        cp_ids=validate_goal(goal)
        if goal["id"] in seen or cp_ids & checkpoints:raise ValueError("Duplicate goal/checkpoint.")
        seen.add(goal["id"]);checkpoints.update(cp_ids)
    if any(x["status"]!="queued" for x in queue) or any(x["status"] not in TERMINAL for x in archive):
        raise ValueError("Invalid queue/archive state.")
    if active is not None and active["status"]=="queued":raise ValueError("Invalid active state.")
    op_ids=set()
    for i,op in enumerate(ops,1):
        exact(op,"id fingerprint revision goal")
        oid=session_id(op["id"])
        if oid in op_ids or type(op["revision"]) is not int or op["revision"]!=i or not isinstance(op["fingerprint"],str) or not HASH.fullmatch(op["fingerprint"]):
            raise ValueError("Invalid operation ledger.")
        if op["goal"] is not None and session_id(op["goal"]) not in seen:
            raise ValueError("Unknown operation goal.")
        op_ids.add(oid)
    if not checkpoints<=op_ids:raise ValueError("Unrecorded checkpoint.")
    if state["format"]==2:validate_attempts(state,goals,ops)
    return state


def operation_hash(action,args,revision):
    return hashlib.sha256(canonical({"action":action,"args":args,"expected_revision":revision})).hexdigest()


def text_hash(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def validate_attempts(state,goals,ops):
    attempts=state["attempts"]
    if not isinstance(attempts,list) or len(attempts)>MAX_ATTEMPTS:raise ValueError("Invalid attempt ledger.")
    by_goal={x["id"]:x for x in goals};by_op={x["id"]:x for x in ops}
    seen=set();linked=set();pending=0;counts={}
    for a in attempts:
        exact(a,"id goal seconds status result result_sha256 record_id finish_id")
        aid=session_id(a["id"]);gid=session_id(a["goal"]);seconds=integer(a["seconds"],1,MAX_ATTEMPT_SECONDS)
        if aid in seen or gid not in by_goal:raise ValueError("Duplicate or unknown attempt.")
        seen.add(aid);counts[gid]=counts.get(gid,0)+1
        if counts[gid]>MAX_GOAL_ATTEMPTS:raise ValueError("Goal attempt limit.")
        cp=next((x for x in by_goal[gid]["checkpoints"] if x["id"]==aid),None)
        if not cp or cp["elapsed"]!=seconds or cp["note"]!=RESERVE_NOTE or by_op.get(aid,{}).get("goal")!=gid:
            raise ValueError("Attempt without charged reservation.")
        if by_op[aid]["fingerprint"]!=operation_hash("reserve-attempt",{"goal":gid,"seconds":seconds},by_op[aid]["revision"]-1):
            raise ValueError("Reservation operation mismatch.")
        state_name=a["status"]
        if state_name not in {"reserved","recorded","finalized","abandoned"}:raise ValueError("Invalid attempt status.")
        if state_name in PENDING:
            pending+=1
            if state["active"] is None or state["active"]["id"]!=gid:raise ValueError("Pending attempt not active.")
        if state_name in ("recorded","finalized"):
            result=text(a["result"],MAX_RESULT)
            if result!=a["result"] or text_hash(result)!=a["result_sha256"]:raise ValueError("Invalid attempt receipt.")
            rid=session_id(a["record_id"])
            if rid in linked or rid==aid or by_op.get(rid,{}).get("goal")!=gid or by_op[rid]["revision"]<=by_op[aid]["revision"]:
                raise ValueError("Invalid result operation.")
            if by_op[rid]["fingerprint"]!=operation_hash("record-attempt",{"attempt":aid,"result":result},by_op[rid]["revision"]-1):
                raise ValueError("Result operation mismatch.")
            linked.add(rid)
        elif any(a[k] is not None for k in ("result","result_sha256","record_id")):
            raise ValueError("Unrecorded attempt has result.")
        if state_name in ("finalized","abandoned"):
            fid=session_id(a["finish_id"])
            prev=a["record_id"] if state_name=="finalized" else aid
            if fid in linked or fid==aid or by_op.get(fid,{}).get("goal")!=gid or by_op[fid]["revision"]<=by_op[prev]["revision"]:
                raise ValueError("Invalid finish operation.")
            action="finalize-attempt" if state_name=="finalized" else "abandon-attempt"
            if by_op[fid]["fingerprint"]!=operation_hash(action,{"attempt":aid},by_op[fid]["revision"]-1):
                raise ValueError("Finish operation mismatch.")
            linked.add(fid)
        elif a["finish_id"] is not None:raise ValueError("Pending attempt has finish ID.")
    if pending>1 or seen&linked:raise ValueError("Ambiguous pending/duplicate operation.")
    for goal in goals:
        for cp in goal["checkpoints"]:
            if cp["note"]==RESERVE_NOTE and cp["id"] not in seen:raise ValueError("Orphan attempt reservation.")


def pending_attempt(state):
    return next((a for a in state.get("attempts",[]) if a["status"] in PENDING),None)


def require_capacity(state):
    # Reserve room for a bounded result and both closing ledger entries. Manual
    # updates cannot consume that room while a worker is pending.
    pending=pending_attempt(state)
    raw=canonical(state)
    if pending:
        reserve_bytes,reserve_ops=(16000,2) if pending["status"]=="reserved" else (1000,1)
        # Preserve one user pause/cancel slot while a running attempt is pending.
        if state["active"]["status"]=="running":
            reserve_bytes+=1000;reserve_ops+=1
        if len(raw)>LIMIT-reserve_bytes or len(state["operations"])+reserve_ops>MAX_OPS:
            raise ValueError("Insufficient durable space for attempt closure.")
    return raw


def attempt_transition(state,action,args,opid):
    s=copy.deepcopy(state)
    active=s["active"]
    if action=="reserve-attempt":
        exact(args,"goal seconds")
        target=session_id(args["goal"])
        if not active or active["id"]!=target or active["status"]!="running" or pending_attempt(s):
            raise ValueError("Explicit running goal without pending attempt required.")
        seconds=integer(args["seconds"],1,min(MAX_ATTEMPT_SECONDS,active["remaining"]))
        if len(active["checkpoints"])>=MAX_CHECKPOINTS:raise ValueError("Checkpoint limit.")
        attempts=s.setdefault("attempts",[])
        if len(attempts)>=MAX_ATTEMPTS or sum(a["goal"]==target for a in attempts)>=MAX_GOAL_ATTEMPTS:
            raise ValueError("Attempt limit.")
        s["format"]=2
        active["checkpoints"].append({"id":opid,"elapsed":seconds,"note":RESERVE_NOTE})
        active["remaining"]-=seconds
        if active["remaining"]==0:active["status"]="elapsed"
        attempts.append({"id":opid,"goal":target,"seconds":seconds,"status":"reserved",
                         "result":None,"result_sha256":None,"record_id":None,"finish_id":None})
        return s,target
    if action not in ("record-attempt","finalize-attempt","abandon-attempt"):raise ValueError("Unknown attempt action.")
    exact(args,"attempt result" if action=="record-attempt" else "attempt")
    aid=session_id(args["attempt"])
    a=pending_attempt(s)
    if not a or a["id"]!=aid:raise ValueError("No matching pending attempt.")
    if action=="record-attempt":
        if a["status"]!="reserved":raise ValueError("Attempt result already recorded.")
        result=text(args["result"],MAX_RESULT)
        a.update(status="recorded",result=result,result_sha256=text_hash(result),record_id=opid)
    elif action=="finalize-attempt":
        if a["status"]!="recorded":raise ValueError("Only persisted receipts may finalize.")
        a.update(status="finalized",finish_id=opid)
    else:
        if a["status"]!="reserved":raise ValueError("Recorded receipt must finalize, not abandon.")
        a.update(status="abandoned",finish_id=opid)
    return s,a["goal"]


def initial():
    return {"format":1,"revision":0,"active":None,"queue":[],"archive":[],"operations":[]}


def new_goal(args,status,goal_id):
    exact(args,"objective seconds")
    budget=integer(args["seconds"],60,MAX_SECONDS)
    return {"id":session_id(goal_id),"objective":text(args["objective"],2000),
            "budget":budget,"remaining":budget,"status":status,"checkpoints":[]}


def transition(state, action, args, opid):
    """Pure state transition. Caller must publish only after validation."""
    if action in ("reserve-attempt","record-attempt","finalize-attempt","abandon-attempt"):
        return attempt_transition(state,action,args,opid)
    s=copy.deepcopy(state)
    active=s["active"]
    if pending_attempt(s) and action in ("next","replace","complete","checkpoint"):
        raise ValueError("Resolve the pending text attempt before changing the goal.")
    if action=="create":
        if active is not None:raise ValueError("Use explicit next or replace.")
        s["active"]=new_goal(args,"paused",opid)
        return s,s["active"]["id"]
    if action=="enqueue":
        if len(s["queue"])>=MAX_QUEUE:raise ValueError("Queue full.")
        goal=new_goal(args,"queued",opid);s["queue"].append(goal)
        return s,goal["id"]
    if action=="next":
        exact(args,"")
        if active and active["status"] not in TERMINAL:raise ValueError("Active goal must finish or be cancelled first.")
        if not s["queue"]:raise ValueError("Queue empty.")
        if active:s["archive"].append(active)
        new=s["queue"].pop(0);new["status"]="paused";s["active"]=new
        return s,new["id"]
    if action=="replace":
        if not active:raise ValueError("No active goal to replace.")
        exact(args,"goal objective seconds")
        if session_id(args["goal"])!=active["id"]:raise ValueError("Stale goal.")
        new=new_goal({"objective":args["objective"],"seconds":args["seconds"]},"paused",opid)
        if active["status"] not in TERMINAL:active["status"]="replaced"
        s["archive"].append(active);s["active"]=new
        return s,new["id"]
    if action=="drop-queued":
        exact(args,"goal")
        wanted=session_id(args["goal"])
        for i,goal in enumerate(s["queue"]):
            if goal["id"]==wanted:
                goal=s["queue"].pop(i);goal["status"]="cancelled";s["archive"].append(goal)
                return s,wanted
        raise ValueError("No matching queued goal.")
    if not active or not isinstance(args,dict) or session_id(args.get("goal"))!=active["id"]:
        raise ValueError("Explicit current goal required.")
    status=active["status"]
    if action=="resume":
        exact(args,"goal")
        if status!="paused":raise ValueError("Only paused goals may resume.")
        active["status"]="running"
    elif action=="pause":
        exact(args,"goal")
        if status!="running":raise ValueError("Only running goals may pause.")
        active["status"]="paused"
    elif action=="cancel":
        exact(args,"goal")
        if status not in ("running","paused"):raise ValueError("Only active goals may be cancelled.")
        active["status"]="cancelled"
    elif action=="complete":
        exact(args,"goal")
        if status not in ("running","paused"):raise ValueError("Only active goals may be marked complete.")
        # Caller declares completion; no verification or execution claim.
        active["status"]="completed"
    elif action=="checkpoint":
        exact(args,"goal elapsed note")
        if status!="running":raise ValueError("Only running goals accept checkpoints.")
        if len(active["checkpoints"])>=MAX_CHECKPOINTS:raise ValueError("Checkpoint limit reached.")
        elapsed=integer(args["elapsed"],1,active["remaining"])
        note=text(args["note"],1000)
        if note==RESERVE_NOTE:raise ValueError("Reserved checkpoint marker.")
        active["checkpoints"].append({"id":opid,"elapsed":elapsed,"note":note})
        active["remaining"]-=elapsed
        if active["remaining"]==0:active["status"]="elapsed"
    else:
        raise ValueError("Unknown operation.")
    return s,active["id"]


class GoalStore:
    def __init__(self,path):
        self.base=Store(path)

    def initialize(self):
        self.base.initialize()
        with self.base.lock():
            secure_files.write_new(self.base.path/FILE,canonical(initial()))

    def read_at(self,parent):
        raw,st=secure_files.read_at(parent,FILE,LIMIT,private=True,with_stat=True)
        if st.st_nlink!=1:raise ValueError("Hardlinked goal state refused.")
        return validate_state(parse_arguments(raw.decode("utf-8"))),raw

    def get(self):
        with self.base.lock() as parent:
            state,_=self.read_at(parent)
            # Do not expose operation fingerprints to status output.
            return {k:v for k,v in state.items() if k!="operations"}

    def _apply_locked(self,old,raw,action,args,operation_id,expected_revision):
        operation_id=session_id(operation_id)
        integer(expected_revision,0,MAX_OPS)
        fingerprint=operation_hash(action,args,expected_revision)
        for op in old["operations"]:
            if op["id"]==operation_id:
                if op["fingerprint"]!=fingerprint:raise ValueError("Operation ID reused for different inputs.")
                return {"duplicate":True,"applied_revision":op["revision"],
                        "current_revision":old["revision"],"goal":op["goal"]}
        if old["revision"]!=expected_revision:raise ValueError("Stale revision.")
        if len(old["operations"])>=MAX_OPS:raise ValueError("Operation ledger full; no IDs evicted.")
        new,goal=transition(old,action,args,operation_id)
        revision=old["revision"]+1
        new["revision"]=revision
        new["operations"].append({"id":operation_id,"fingerprint":fingerprint,
                                  "revision":revision,"goal":goal})
        validate_state(new)
        data=require_capacity(new)
        secure_files.replace(self.base.path/FILE,raw,data)
        return {"duplicate":False,"applied_revision":revision,"current_revision":revision,"goal":goal}

    def apply(self,action,args,operation_id,expected_revision):
        with self.base.lock() as parent:
            old,raw=self.read_at(parent)
            return self._apply_locked(old,raw,action,args,operation_id,expected_revision)

    def commit_worker_receipt(self,action,args,operation_id):
        # Called by the separately locked worker. Re-read current revision atomically
        # so a concurrent user pause/cancel does not discard an already observed result.
        if action not in ("record-attempt","finalize-attempt"):raise ValueError("Invalid worker receipt action.")
        with self.base.lock() as parent:
            old,raw=self.read_at(parent)
            return self._apply_locked(old,raw,action,args,operation_id,old["revision"])
