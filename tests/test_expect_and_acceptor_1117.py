"""Two reports of 2026-11-17/18 — the record said more, or less, than el knew.

1. `el todo done 3.2 run:'smoke → 15/18 …'` printed «expect 3.2: 2 of 2 filled» under `[run: smoke LOCAL passes]`: the slot
   read as met while the proof said the criterion failed; only the second hand caught it. el matches the kind, not what a
   proof shows — the count says so, and the question «does it show that?» gets a door for its «no». The report's ask — a
   met/not-met mark on every slot, done refused without it — is not taken: a field el cannot check the doer fills as
   easily (the owner's word, 2026-09-29); the second hand, re-running, is the check of meaning.
2. A clean-context subagent accepted with EL_MODEL='Sonnet 5.5'; the receipt and the DECISION said only «doer's model not
   given» — the model it said lived on the accepted: line alone, which a later reopen clears. The acceptor's signature
   goes to the receipt and, as a provenance line, under the DECISION."""
import os
import re
import shlex
import unittest

from elephant import grammar
from tests.test_commands import run
from tests.test_own_lines_1028 import Base


class ExpectSaysWhatItMatched(Base):
    def setUp(self):
        super().setUp()
        self.ok("phase", "open", "1", "Work", "--goal", "smoke passes [run: smoke LOCAL passes]")
        self.ok("todo", "add", "1", "run the smoke", "--expect", "[run: smoke LOCAL passes]")

    def test_the_reports_acceptance(self):
        out, err = self.ok("todo", "done", "1.1", "run:npm run smoke → 15/18 passed, 3 failed", "smoke ran: 15 of 18")
        text = out + err
        self.assertIn("expect 1.1: 1 of 1 filled — run · by kind: el matches the kind, not what it shows", text)
        self.assertIn("— does it show that?", text)
        door = re.search(r'it does not\? then 1\.1 is not done: (el todo reopen 1\.1 "what fell short")', text)
        self.assertTrue(door, text)
        self.ok(*shlex.split(door.group(1))[1:])  # the printed door, run as printed: the item is open again
        item = grammar.parse_todo(self.read("TODO.md")).phase(1).items[0]
        self.assertFalse(item.done)
        self.assertIn("15/18 passed, 3 failed", self.read("JOURNAL.md"), "the run stays as history")

    def test_the_promise_door_runs_as_printed(self):
        out, err = self.ok("todo", "done", "1.1", "run:npm run smoke → 18/18 passed", "smoke passed")
        door = re.search(r'the promise was wrong: (el todo expect 1\.1 "…")', out + err)
        self.assertTrue(door, out + err)
        self.ok(*shlex.split(door.group(1))[1:])


class AcceptorModelIsKept(Base):
    def setUp(self):
        super().setUp()
        self.ok("phase", "open", "1", "Work", "--goal", "w")
        self.ok("todo", "add", "1", "write it")
        self.ok("todo", "done", "1.1", "run:make → OK", "written")

    def test_the_reports_acceptance(self):  # doer unsigned, a subagent says its model on the call
        os.environ["EL_MODEL"] = "Sonnet 5.5"
        try:
            out, _ = self.ok("todo", "accept", "1.1", "--by", "subagent", "--run", "make → OK", "checked")
        finally:
            os.environ.pop("EL_MODEL", None)
        self.assertIn("(clean-context subagent · doer's model not given) · acceptor: ", out)
        self.assertRegex(out, r"\) · acceptor: [^\n]*Sonnet 5\.5")
        journal = self.read("JOURNAL.md")
        self.assertRegex(journal, r"принято 1\.1: subagent[^\n]*\n(?:    [^\n]*\n)*    приёмщик: [^\n]*Sonnet 5\.5")
        self.ok("todo", "reopen", "1.1", "--by", "subagent", "a second look")  # the accepted: line goes; the journal keeps it
        self.assertIn("Sonnet 5.5", self.read("JOURNAL.md"))

    def test_an_unnamed_model_adds_no_noise(self):
        out, _ = self.ok("todo", "accept", "1.1", "--by", "subagent", "--run", "make → OK", "checked")
        self.assertNotIn("acceptor:", out)
        self.assertNotIn("приёмщик:", self.read("JOURNAL.md"))

    def test_a_full_verdict_is_not_refused_for_the_provenance_line(self):
        os.environ["EL_MODEL"] = "Sonnet 5.5"
        try:
            words = "\n".join(f"checked part {k} of the work, line by line, against the brief" for k in range(1, 5))
            out, _ = self.ok("todo", "accept", "1.1", "--by", "subagent", "--run", "make → OK", words)
        finally:
            os.environ.pop("EL_MODEL", None)
        self.assertIn("acceptor: ", out, "the receipt says it even when the journal body had no room")


if __name__ == "__main__":
    unittest.main()
