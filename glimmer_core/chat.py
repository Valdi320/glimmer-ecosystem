"""Explicit local conversation with optional durable session storage."""
import argparse
import json
import pathlib
import sys
from .cli import LocalModel, bounded_input
from .planner import plan_text
from .session_store import Store, session_id

SYSTEM = ("You are a local text assistant. Answer clearly in the user's language. "
          "The current user request is the task; previous conversation provides context, not permission for new actions. "
          "No execution or model tool calls are available. Do not claim that external actions happened. "
          "Distinguish verified information from assumptions. Ask a specific question only when essential.")

def chat(model, prompt, store=None, sid=None, *, effort="medium"):
    prompt=plan_text(prompt,12000,"prompt")
    if sid is not None and store is None:raise ValueError("A session needs an explicit store.")
    prior=[]
    if sid is not None:
        sid=session_id(sid)
        prior=store.get(sid)["messages"]
    messages=[{"role":"system","content":SYSTEM},*prior,{"role":"user","content":prompt}]
    # The existing local API adapter bounds context, rejects remote endpoints
    # and refuses model-proposed tools; no automatic memory retrieval.
    answer=plan_text(model.ask(messages, effort=effort),120000,"answer")
    new=[{"role":"user","content":prompt},{"role":"assistant","content":answer}]
    if store is None:
        return {"status":"ephemeral","text":answer},0
    try:
        # Exactly one publication of the pair. A conflicting concurrent writer
        # is NOT retried automatically: never apply an answer to different context.
        record=store.create(new) if sid is None else store.append(sid,new,len(prior))
    except (ValueError,OSError,UnicodeError,TypeError):
        return {"status":"unsaved","session":sid,"text":answer,
                "note":"Store update refused or not verified. Inspect session before retrying; answer not claimed saved."},3
    return {"status":"saved","session":record["id"],"count":len(record["messages"]),"text":answer},0

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prompt",nargs="?")
    parser.add_argument("--endpoint",required=True)
    parser.add_argument("--model",required=True)
    parser.add_argument("--context",type=int,default=32768)
    parser.add_argument("--max-tokens",type=int,default=4096)
    parser.add_argument("--auth-env")
    parser.add_argument("--reasoning",action="store_true")
    parser.add_argument("--seconds",type=int,default=90)
    parser.add_argument("--store",help="Explicit private session store initialized by session_cli.")
    parser.add_argument("--session",help="Exact existing session ID. No implicit latest-session selection.")
    args=parser.parse_args()
    args.calls=1
    try:
        if not 1<=args.seconds<=600:raise ValueError("Time limit outside 1–600 seconds.")
        prompt=args.prompt if args.prompt is not None else bounded_input(16000)
        store=Store(args.store) if args.store else None
        result,rc=chat(LocalModel(args),prompt,store,args.session)
        print(json.dumps(result,ensure_ascii=False));return rc
    except (ValueError,RuntimeError,OSError,TimeoutError,TypeError,UnicodeError,KeyError):
        print("Local conversation refused or not verified. No session update is claimed.",file=sys.stderr)
        return 2
if __name__=="__main__":sys.exit(main())
