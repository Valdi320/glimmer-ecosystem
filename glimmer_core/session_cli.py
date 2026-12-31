"""Explicit local session commands; no network or implicit prompt injection."""
import argparse
import json
import sys
from .session_store import Store, LIMIT
from .model_profiles import parse_arguments
from . import memory_search


def stdin_messages():
    raw = sys.stdin.buffer.read(LIMIT+1)
    if len(raw) > LIMIT:
        raise ValueError("Input too large.")
    obj = parse_arguments(raw.decode("utf-8"))
    if set(obj) != {"messages"}:
        raise ValueError("Expected a messages-only object.")
    return obj["messages"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", required=True, help="Dedicated private directory; never auto-selected.")
    sub = parser.add_subparsers(dest="action", required=True)
    for name in ("init", "new", "list"):
        sub.add_parser(name)
    for name in ("get", "recover"):
        sub.add_parser(name).add_argument("id")
    append = sub.add_parser("append")
    append.add_argument("id")
    append.add_argument("--expected-count", type=int, required=True)
    sub.add_parser("import-legacy").add_argument("source")
    search = sub.add_parser("search")
    scope = search.add_mutually_exclusive_group(required=True)
    scope.add_argument("--session")
    scope.add_argument("--all", action="store_true")
    search.add_argument("--exact", action="store_true")
    search.add_argument("--role", choices=("user","assistant"))
    search.add_argument("--limit", type=int, default=20)
    # Query from stdin to avoid exposing potentially private text in argv.
    source = sub.add_parser("source")
    source.add_argument("reference")
    source.add_argument("sha256")
    source.add_argument("--start",type=int,default=0)
    source.add_argument("--length",type=int,default=1600)
    sub.add_parser("topics").add_argument("id")
    args = parser.parse_args()
    store = Store(args.store)
    try:
        if args.action == "init":
            store.initialize()
            result = {"status": "initialized"}
        elif args.action == "new":
            record = store.create(stdin_messages())
            result = {"id": record["id"], "count": len(record["messages"])}
        elif args.action == "append":
            record = store.append(args.id, stdin_messages(), args.expected_count)
            result = {"id": record["id"], "count": len(record["messages"])}
        elif args.action == "get":
            result = store.get(args.id)
        elif args.action == "list":
            result = store.inspect()
        elif args.action == "recover":
            record = store.recover_previous(args.id)
            result = {"id": record["id"], "count": len(record["messages"])}
        elif args.action == "search":
            raw=sys.stdin.buffer.read(4*memory_search.MAX_QUERY+5)
            if len(raw)>4*memory_search.MAX_QUERY+4:
                raise ValueError("Query too large.")
            result=memory_search.search(store,raw.decode("utf-8").strip(),
                                        session=args.session,all_sessions=args.all,
                                        exact=args.exact,role=args.role,limit=args.limit)
        elif args.action == "source":
            result=memory_search.source(store,args.reference,args.sha256,
                                        start=args.start,length=args.length)
        elif args.action == "topics":
            result=memory_search.topics(store,args.id)
        else:
            record = store.import_legacy(args.source)
            result = {"id": record["id"], "count": len(record["messages"])}
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (ValueError, OSError, UnicodeError, TypeError, OverflowError):
        # Never echo arbitrary payload contents from a parser exception.
        print("Session operation refused; inspect inputs and private directory. No successful operation is claimed.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
