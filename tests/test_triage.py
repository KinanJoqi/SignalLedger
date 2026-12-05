import sqlite3
import unittest

from ledger import SCHEMA, ingest
from triage.cases import detail, install, queue, sync, transition


class TriageTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript(SCHEMA)
        install(self.db)
        with open("examples/auth.jsonl") as stream:
            ingest(self.db, stream)
        sync(self.db, 300, 3)
        self.key = queue(self.db)[0]["id"]

    def test_evidence_and_retry(self):
        self.assertEqual(sync(self.db, 300, 3), {"created":0,"already_recorded":1})
        result = detail(self.db, self.key)
        self.assertEqual([x["id"] for x in result["events"]], ["a1","a2","a3"])
        self.assertEqual(len(result["history"]), 1)

    def test_review_close_reopen(self):
        for rev, state in enumerate(("reviewing","closed","reviewing")):
            transition(self.db, self.key, rev, state, "demo", "recorded decision")
        result = detail(self.db, self.key)
        self.assertEqual([x["to"] for x in result["history"]], ["open","reviewing","closed","reviewing"])
        self.assertEqual(queue(self.db, "open"), [])

    def test_invalid_moves_are_atomic(self):
        for rev, state, note in [(0,"closed","x"),(1,"reviewing","x"),(0,"reviewing"," ")]:
            with self.assertRaises(ValueError):
                transition(self.db, self.key, rev, state, "demo", note)
        self.assertEqual(detail(self.db, self.key)["revision"], 0)

    def test_multiple_detectors_keep_separate_cases(self):
        sync(self.db, 301, 3)
        self.assertEqual(len(queue(self.db)), 2)
