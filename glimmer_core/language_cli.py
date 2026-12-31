"""List and explicitly enable/read portable language guides; never executes them."""
import argparse
import json
import sys
from .languages import Registry,catalog

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry")
    sub=parser.add_subparsers(dest="action",required=True)
    for act in ("catalog","init","status"):sub.add_parser(act)
    for act in ("enable","disable","show"):sub.add_parser(act).add_argument("id")
    args=parser.parse_args()
    try:
        if args.action=="catalog":result={"guides":catalog()}
        else:
            if not args.registry:raise ValueError("Explicit local registry required.")
            registry=Registry(args.registry)
            if args.action=="init":registry.initialize();result={"initialized":True}
            elif args.action=="status":result=registry.status()
            elif args.action=="enable":result=registry.enable(args.id)
            elif args.action=="disable":registry.disable(args.id);result={"disabled":True}
            else:result=registry.show(args.id)
        print(json.dumps(result,ensure_ascii=False))
        return 0
    except (ValueError,OSError,UnicodeError,TypeError,OverflowError):
        print("Guide lookup or registration refused.",file=sys.stderr)
        return 2
if __name__=="__main__":sys.exit(main())
