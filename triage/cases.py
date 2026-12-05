import hashlib
import json

from ledger import alerts

SCHEMA = """
CREATE TABLE IF NOT EXISTS investigations (
    id TEXT PRIMARY KEY, actor TEXT NOT NULL, trigger_at TEXT NOT NULL, window INTEGER NOT NULL,
    threshold INTEGER NOT NULL, evidence TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'open',
    revision INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS investigations_queue ON investigations(state, trigger_at);
CREATE TABLE IF NOT EXISTS case_history (
    case_id TEXT NOT NULL REFERENCES investigations(id), revision INTEGER NOT NULL,
    actor TEXT NOT NULL, from_state TEXT, to_state TEXT NOT NULL, note TEXT NOT NULL,
    recorded_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    PRIMARY KEY(case_id, revision)
);
"""
TRANSITIONS = {"open": {"reviewing"}, "reviewing": {"open", "closed"}, "closed": {"reviewing"}}


def install(db):
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(SCHEMA)


def sync(db, window, threshold):
    """Retain the exact evidence and detector configuration for each observed crossing."""
    new = known = 0
    with db:
        db.execute("BEGIN IMMEDIATE")
        for item in alerts(db, window, threshold):
            evidence = json.dumps(item["events"], separators=(",", ":"), ensure_ascii=False)
            key = json.dumps([1, item["actor"], window, threshold, item["events"]], ensure_ascii=False)
            case_id = hashlib.sha256(key.encode()).hexdigest()
            added = db.execute("""
                INSERT INTO investigations(id, actor, trigger_at, window, threshold, evidence)
                VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(id) DO NOTHING
            """, (case_id, item["actor"], item["trigger_at"], window, threshold, evidence)).rowcount
            if added:
                db.execute("""
                    INSERT INTO case_history(case_id,revision,actor,from_state,to_state,note)
                    VALUES (?,0,'detector',NULL,'open','Threshold crossing')
                """, (case_id,))
                new += 1
            else:
                known += 1
    return {"created": new, "already_recorded": known}


def queue(db, state=None):
    if state is not None and state not in TRANSITIONS:
        raise ValueError("unknown state")
    sql = "SELECT id, actor, trigger_at, state, revision FROM investigations"
    params = ()
    if state:
        sql += " WHERE state=?"
        params = (state,)
    keys = ("id", "actor", "trigger_at", "state", "revision")
    return [dict(zip(keys, row)) for row in db.execute(sql + " ORDER BY trigger_at, id", params)]


def detail(db, case_id):
    row = db.execute("""
        SELECT actor,trigger_at,window,threshold,evidence,state,revision FROM investigations WHERE id=?
    """, (case_id,)).fetchone()
    if not row:
        raise ValueError("unknown case")
    actor, at, window, threshold, evidence, state, revision = row
    events = []
    for key in json.loads(evidence):
        event = db.execute("SELECT id,actor,outcome,ts FROM events WHERE id=?", (key,)).fetchone()
        if event is None:
            raise ValueError("case references a missing event")
        events.append(dict(zip(("id","actor","outcome","epoch"), event)))
    keys = ("revision", "operator", "from", "to", "note", "recorded_at")
    history = [dict(zip(keys, record)) for record in db.execute("""
        SELECT revision, actor, from_state, to_state, note, recorded_at FROM case_history
        WHERE case_id=? ORDER BY revision
    """, (case_id,))]
    return dict(id=case_id, actor=actor, trigger_at=at, window=window, threshold=threshold,
                events=events, state=state, revision=revision, history=history)


def transition(db, case_id, expected_revision, target, operator, note):
    if not operator.strip() or not note.strip():
        raise ValueError("operator and reason are required")
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT state,revision FROM investigations WHERE id=?", (case_id,)).fetchone()
        if not row:
            raise ValueError("unknown case")
        old, rev = row
        if rev != expected_revision:
            raise ValueError(f"stale revision: current revision is {rev}")
        if target not in TRANSITIONS[old]:
            raise ValueError(f"invalid transition from {old} to {target}")
        db.execute("UPDATE investigations SET state=?,revision=? WHERE id=?", (target, rev+1, case_id))
        db.execute("""
            INSERT INTO case_history(case_id,revision,actor,from_state,to_state,note)
            VALUES (?,?,?,?,?,?)
        """, (case_id, rev+1, operator.strip(), old, target, note.strip()))
    return {"case_id": case_id, "state": target, "revision": rev+1}
