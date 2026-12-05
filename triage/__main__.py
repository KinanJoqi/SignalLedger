import argparse
import json
import sqlite3
import sys
from contextlib import closing

from ledger import SCHEMA
from .cases import TRANSITIONS, detail, install, queue, sync, transition


def main():
    parser = argparse.ArgumentParser(description="Review local SignalLedger investigations")
    parser.add_argument("--db", required=True)
    sub = parser.add_subparsers(dest="command", required=True)
    generate = sub.add_parser("sync")
    generate.add_argument("--window", type=int, default=300)
    generate.add_argument("--threshold", type=int, default=3)
    sub.add_parser("queue").add_argument("--state", choices=TRANSITIONS)
    sub.add_parser("show").add_argument("case")
    edit = sub.add_parser("move")
    edit.add_argument("case")
    edit.add_argument("target", choices=TRANSITIONS)
    edit.add_argument("--revision", required=True, type=int)
    edit.add_argument("--operator", required=True)
    edit.add_argument("--note", required=True)
    args = parser.parse_args()
    try:
        with closing(sqlite3.connect(args.db)) as db:
            db.executescript(SCHEMA)
            install(db)
            if args.command == "sync":
                result = sync(db, args.window, args.threshold)
            elif args.command == "move":
                result = transition(db, args.case, args.revision, args.target, args.operator, args.note)
            elif args.command == "show":
                with db:
                    db.execute("BEGIN")
                    result = detail(db, args.case)
            else:
                result = queue(db, args.state)
            print(json.dumps(result, indent=2, ensure_ascii=False))
    except (ValueError, OSError, sqlite3.Error) as exc:
        print(exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
