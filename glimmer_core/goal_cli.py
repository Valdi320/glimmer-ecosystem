"""Explicit durable goal state changes, no automatic execution."""
import argparse
import json
import sys
from .goals import GoalStore
from .model_profiles import parse_arguments

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store",required=True)
    sub=parser.add_subparsers(dest="action",required=True)
    sub.add_parser("init")
    sub.add_parser("status")
    for action in ("create","enqueue","next","replace","drop-queued","resume","pause","cancel","complete","checkpoint"):
        p=sub.add_parser(action)
        p.add_argument("--operation",required=True,help="Unique 32 lowercase hex characters; reuse for exact retry.")
        p.add_argument("--revision",type=int,required=True)
    args=parser.parse_args()
    store=GoalStore(args.store)
    try:
        if args.action=="init":
            store.initialize();result={"initialized":True}
        elif args.action=="status":
            result=store.get()
        else:
            raw=sys.stdin.buffer.read(20001)
            if len(raw)>20000:raise ValueError("Input too large.")
            data=parse_arguments(raw.decode("utf-8"))
            result=store.apply(args.action,data,args.operation,args.revision)
        print(json.dumps(result,ensure_ascii=False))
        return 0
    except (ValueError,OSError,TypeError,OverflowError,UnicodeError):
        print("Goal operation refused or not verified; inspect status and retry the same operation ID only with identical input.",file=sys.stderr)
        return 2

if __name__=="__main__":sys.exit(main())
