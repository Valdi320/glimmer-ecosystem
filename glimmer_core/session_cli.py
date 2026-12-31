"""Explicit local session commands; no network or implicit prompt injection."""
import argparse
import json
import sys
from .session_store import Store, LIMIT
from .model_profiles import parse_arguments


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
