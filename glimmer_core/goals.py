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
    exact(state,"format revision active queue archive operations")
    if type(state["format"]) is not int or state["format"]!=1:raise ValueError("Unknown format.")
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
    return state


def initial():
    return {"format":1,"revision":0,"active":None,"queue":[],"archive":[],"operations":[]}


def new_goal(args,status,goal_id):
    exact(args,"objective seconds")
    budget=integer(args["seconds"],60,MAX_SECONDS)
    return {"id":session_id(goal_id),"objective":text(args["objective"],2000),
            "budget":budget,"remaining":budget,"status":status,"checkpoints":[]}


def transition(state, action, args, opid):
    """Pure state transition. Caller must publish only after validation."""
    s=copy.deepcopy(state)
    active=s["active"]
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
        active["checkpoints"].append({"id":opid,"elapsed":elapsed,"note":text(args["note"],1000)})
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

    def apply(self,action,args,operation_id,expected_revision):
        operation_id=session_id(operation_id)
        integer(expected_revision,0,MAX_OPS)
        fingerprint=hashlib.sha256(canonical({"action":action,"args":args,
                                              "expected_revision":expected_revision})).hexdigest()
        with self.base.lock() as parent:
            old,raw=self.read_at(parent)
            # Retried operations acknowledge the original result, never reapply.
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
            data=canonical(new)
            secure_files.replace(self.base.path/FILE,raw,data)
            return {"duplicate":False,"applied_revision":revision,"current_revision":revision,"goal":goal}
