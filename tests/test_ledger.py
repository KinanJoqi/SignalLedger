import json
import sqlite3
import unittest

from ledger import SCHEMA, alerts, ingest


def event(key, second, actor="a", outcome="failure"):
    return json.dumps(dict(id=key, actor=actor, outcome=outcome, at=f"2026-01-01T10:00:{second:02}Z"))


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript(SCHEMA)

    def test_duplicates_and_rollback(self):
        one = event("one", 0)
        self.assertEqual(ingest(self.db, [one, one]), {"inserted": 1, "duplicates": 1})
        with self.assertRaisesRegex(ValueError, "line 2"):
            ingest(self.db, [event("two", 12), event("one", 1)])
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM events").fetchone()[0], 1)

    def test_crossing_expiry_and_isolation(self):
        seq = [0, 1, 2, 3, 4, 17, 18, 19]
        ingest(self.db, [event(str(n), n) for n in reversed(seq)] +
               [event("b", 3, "other"), event("s", 2, outcome="success")])
        self.assertEqual([x["events"] for x in alerts(self.db, 5, 3)],
                         [["0", "1", "2"], ["17", "18", "19"]])

    def test_exact_boundary_and_rearmed_crossing(self):
        ingest(self.db, [event(str(n), n) for n in (0, 5, 10)])
        self.assertEqual(len(list(alerts(self.db, 5, 2))), 2)

    def test_timezone_normalized_and_reject_bad_record(self):
        one = event("one", 0)
        self.assertEqual(ingest(self.db, [one, one.replace("10:00:00Z", "11:00:00+01:00")])["duplicates"], 1)
        with self.assertRaises(ValueError):
            ingest(self.db, [one.replace("Z", "")])
