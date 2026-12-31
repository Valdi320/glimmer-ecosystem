"""Manually grant and invoke bounded read-only project operations."""
import argparse
import json
import sys
from .project_capabilities import Registry, OPS
from .model_profiles import parse_arguments

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry",required=True)
    sub=parser.add_subparsers(dest="action",required=True)
    sub.add_parser("init")
    sub.add_parser("status")
    grant=sub.add_parser("grant")
    grant.add_argument("id")
    grant.add_argument("--root",required=True)
    grant.add_argument("--scope",required=True)
    grant.add_argument("--allow",choices=sorted(OPS),required=True,action="append")
    revoke=sub.add_parser("revoke");revoke.add_argument("id")
    schemas=sub.add_parser("schemas");schemas.add_argument("id")
    invoke=sub.add_parser("invoke");invoke.add_argument("id");invoke.add_argument("operation",choices=sorted(OPS))
    args=parser.parse_args()
    registry=Registry(args.registry)
    try:
        if args.action=="init":registry.initialize();result={"initialized":True}
        elif args.action=="status":result=registry.status()
        elif args.action=="grant":result=registry.grant(args.id,args.root,args.scope,args.allow)
        elif args.action=="revoke":registry.revoke(args.id);result={"revoked":True}
        elif args.action=="schemas":result=registry.schemas(args.id)
        else:
            raw=sys.stdin.buffer.read(10001)
            if len(raw)>10000:raise ValueError("Input too large.")
            result=registry.invoke(args.id,args.operation,parse_arguments(raw.decode("utf-8")))
        print(json.dumps(result,ensure_ascii=False))
        return 0
    except (ValueError,OSError,UnicodeError,TypeError,OverflowError):
        print("Capability refused or not verified. Check explicit grant, input and scope.",file=sys.stderr)
        return 2

if __name__=="__main__":sys.exit(main())
