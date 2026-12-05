"""Store synthetic or pseudonymous authentication events and find failure bursts."""
import argparse
import json
import sqlite3
import sys
from collections import deque
from datetime import datetime, timezone


SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
  id TEXT PRIMARY KEY, actor TEXT NOT NULL, outcome TEXT NOT NULL
  CHECK(outcome IN ('failure', 'success')), ts INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS actor_time ON events(actor, ts, id);
"""


def event_values(raw):
    obj = json.loads(raw)
    if not isinstance(obj, dict) or set(obj) != {"id", "actor", "outcome", "at"}:
        raise ValueError("expected id, actor, outcome and at")
    if not all(isinstance(v, str) and v.strip() for v in obj.values()):
        raise ValueError("all fields require nonempty strings")
    if obj["outcome"] not in ("failure", "success"):
        raise ValueError("outcome must be failure or success")
    dt = datetime.fromisoformat(obj["at"].replace("Z", "+00:00"))
    if dt.tzinfo is None or dt.microsecond:
        raise ValueError("at needs a timezone and whole seconds")
    return obj["id"], obj["actor"], obj["outcome"], int(dt.timestamp())


def ingest(db, lines):
    added = duplicates = 0
    with db:
        for i, line in enumerate(lines, 1):
            try:
                values = event_values(line)
                cursor = db.execute("INSERT INTO events VALUES (?,?,?,?) ON CONFLICT(id) DO NOTHING", values)
                if cursor.rowcount:
                    added += 1
                else:
                    existing = db.execute("SELECT id, actor, outcome, ts FROM events WHERE id=?", values[:1]).fetchone()
                    if existing != values:
                        raise ValueError(f"conflicting event ID {values[0]!r}")
                    duplicates += 1
            except ValueError as exc:
                raise ValueError(f"line {i}: {exc}") from exc
    return {"inserted": added, "duplicates": duplicates}


def utc(ts):
    return datetime.fromtimestamp(ts, timezone.utc).isoformat()


def alerts(db, window, threshold):
    """Emit once per threshold crossing, after expiration and before the next burst."""
    if threshold < 1 or window < 1:
        raise ValueError("window and threshold must be positive")
    failures = deque()
    previous_actor = None
    for actor, ts, event_id in db.execute(
        "SELECT actor, ts, id FROM events WHERE outcome='failure' ORDER BY actor, ts, id"
    ):
        if actor != previous_actor:
            failures.clear()
            previous_actor = actor
        while failures and failures[0][0] < ts - window:
            failures.popleft()
        failures.append((ts, event_id))
        if len(failures) == threshold:
            yield {"actor": actor, "start": utc(failures[0][0]), "trigger_at": utc(ts),
                   "events": [item[1] for item in failures]}
        elif len(failures) > threshold:
            # The most recent threshold events are enough to detect a future crossing.
            failures.popleft()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, help="local SQLite path")
    sub = parser.add_subparsers(dest="command", required=True)
    load = sub.add_parser("ingest")
    load.add_argument("jsonl")
    report = sub.add_parser("alerts")
    report.add_argument("--window", type=int, default=300, help="inclusive lookback in seconds")
    report.add_argument("--threshold", type=int, default=3)
    args = parser.parse_args()
    try:
        db = sqlite3.connect(args.db)
        try:
            db.executescript(SCHEMA)
            if args.command == "ingest":
                with open(args.jsonl, encoding="utf-8") as file:
                    print(json.dumps(ingest(db, file)))
            else:
                for alert in alerts(db, args.window, args.threshold):
                    print(json.dumps(alert))
        finally:
            db.close()
    except (OSError, sqlite3.Error, ValueError, OverflowError) as exc:
        print(exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
