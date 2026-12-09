"""A feedback of 2026-12-07: `el case use <nested>`, then `cd .cases/<parent>`, then `el todo note 1.4.1 "…"` — exit 0,
the note went into the nested case under its own 1.4.1 (both cases have one), and the tag on the output's first line
went unread; only the next command showed the wrong case. Two things the agent did point two ways — the case it took in
hand, the case it stands in — and el does not guess: a write through the hand from inside another case's folder is
refused with the three doors, and each runs as printed.
"""
import os
import shlex
import tempfile
import unittest
from pathlib import Path

from tests.test_commands import run


def named(err: str):
    """The doors the refusal names: `el --case <here>` and `el --case <hand>` for the same call, `el case use` when printed."""
    import re
    rec = err.split("recovery: ", 1)[1].strip()
    here = re.search(r"the one you stand in: (el --case \S+) <the same call>", rec).group(1)
    hand = re.search(r"the one in hand: (el --case \S+) <the same call>", rec).group(1)
    use = re.search(r"el case use \S+", rec)
    return here, hand, (use.group(0) if use else None)


class StoodElsewhere(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = os.getcwd()
        os.chdir(self.tmp.name)
        self.saved = {k: os.environ.get(k) for k in ("EL_HINTS", "EL_SESSION", "EL_CASE", "EL_HANDS_DIR")}
        os.environ.pop("EL_CASE", None)
        os.environ.update(EL_HINTS="0", EL_SESSION="stood1207", EL_HANDS_DIR=str(Path(self.tmp.name) / "hands"))
        self.ok("case", "new", "household", "--goal", "Keep the household papers")
        self.ok("phase", "open", "1", "Papers", "--goal", "papers in order")
        self.ok("todo", "add", "1", "Collect the statements")
        self.ok("spawn", "insurance facts", "--goal", "Facts for the insurance")
        self.parent = next(Path(self.tmp.name, ".cases").glob("*-household"))
        self.child = next(self.parent.glob("*-insurance-facts"))
        self.ok("--case", self.child.name, "phase", "open", "1", "Facts", "--goal", "facts gathered")
        self.ok("--case", self.child.name, "todo", "add", "1", "Ask the insurer")
        self.ok("case", "use", self.child.name)

    def tearDown(self):
        os.chdir(self.old)
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def ok(self, *args):
        code, out, err = run(*args)
        self.assertEqual(code, 0, out + err)
        return out

    def todo(self, case: Path) -> str:
        return (case / "TODO.md").read_text(encoding="utf-8")

    def test_the_reports_repro_is_refused_and_writes_nothing(self):
        os.chdir(self.parent)
        before = self.todo(self.child), self.todo(self.parent)
        code, out, err = run("todo", "note", "1.1", "for the household")
        self.assertEqual(code, 4, out + err)
        self.assertIn("you stand in the folder of the case", err)
        self.assertIn(self.parent.name, err)
        self.assertIn(self.child.name, err)
        self.assertEqual((self.todo(self.child), self.todo(self.parent)), before, "nothing was written")

    def test_each_door_runs_as_named(self):
        os.chdir(self.parent)
        call = ("todo", "note", "1.1", "for the household")
        _, _, err = run(*call)
        here, hand, use = named(err)
        self.ok(*shlex.split(here)[1:], *call)
        self.assertIn("for the household", self.todo(self.parent))
        self.assertNotIn("for the household", self.todo(self.child))
        self.ok(*shlex.split(hand)[1:], *call)
        self.assertIn("for the household", self.todo(self.child), "the door to the case in hand writes there")
        self.ok(*shlex.split(use)[1:])
        self.ok("todo", "note", "1.1", "now it is held")  # the hand moved to where the agent stands: no conflict left
        self.assertIn("now it is held", self.todo(self.parent))

    def test_no_conflict_no_refusal(self):
        os.chdir(self.child)  # standing in the case in hand
        self.ok("todo", "note", "1.1", "inside the child")
        os.chdir(self.tmp.name)  # the project root: no case folder
        self.ok("todo", "note", "1.1", "from the root")
        os.chdir(self.parent)
        self.ok("--case", self.child.name, "todo", "note", "1.1", "named by the call")
        self.ok("todo")  # a look is no write
        self.ok()

    def test_a_brief_that_draws_a_sample_is_a_write(self):  # Codex acceptance, 2026-12-09
        self.ok("todo", "done", "1.1", "owner", "the insurer answered")
        os.chdir(self.parent)
        before = (self.child / "JOURNAL.md").read_text(encoding="utf-8")
        code, out, err = run("todo", "brief", "1.1", "--sample", "1")
        self.assertEqual(code, 4, out + err)
        self.assertIn("you stand in the folder of the case", err)
        self.assertEqual((self.child / "JOURNAL.md").read_text(encoding="utf-8"), before)
        self.ok("todo", "brief", "1.1")  # without a draw it is a look

    def test_a_rename_through_the_hand_is_refused_before_the_folder_moves(self):  # Codex acceptance, 2026-12-09
        os.chdir(self.parent)
        code, out, err = run("case", "rename", "retitled", "--by", "owner", "yes, rename it")
        self.assertEqual(code, 4, out + err)
        self.assertIn("you stand in the folder of the case", err)
        self.assertTrue(self.child.is_dir(), "the folder did not move")

    def test_the_call_is_not_echoed_so_no_word_of_it_can_change(self):  # Codex acceptance, round 2: zsh `=pwd`
        os.chdir(self.parent)
        _, _, err = run("todo", "note", "1.1", "=pwd")
        self.assertNotIn("=pwd", err.split("recovery: ", 1)[1])
        here, _, _ = named(err)
        self.ok(*shlex.split(here)[1:], "todo", "note", "1.1", "=pwd")
        self.assertIn("- note: =pwd", self.todo(self.parent))

    def test_a_refusal_inside_the_command_does_not_lead_into_the_wrong_case(self):  # Codex acceptance, round 2
        self.ok("--case", self.child.name, "todo", "done", "1.1", "file:README.md", "proof ready")
        os.chdir(self.parent)
        code, out, err = run("todo", "done", "1.1", "file:README.md", "proof again")
        self.assertEqual(code, 4, out + err)
        self.assertIn("you stand in the folder of the case", err, "the hand conflict comes first, before any door of the command")

    def test_readme_from_a_file_is_checked_before_it_reads_the_file(self):  # Codex acceptance, round 3
        os.chdir(self.parent)
        code, out, err = run("readme", "--file", "missing.md")
        self.assertEqual(code, 4, out + err)
        self.assertIn("you stand in the folder of the case", err)

    def test_piped_text_is_named_not_replayed(self):  # Codex acceptance, round 3: the door replayed argv, the text was lost
        os.chdir(self.parent)
        import io
        import sys
        stdin, sys.stdin = sys.stdin, io.StringIO((self.parent / "README.md").read_text(encoding="utf-8"))
        try:
            code, out, err = run("readme")
        finally:
            sys.stdin = stdin
        self.assertEqual(code, 4, out + err)
        self.assertIn("with the same text piped in", err)

    def test_case_reopen_asks_the_hand_first(self):  # Codex acceptance, round 3
        os.chdir(self.parent)
        code, out, err = run("case", "reopen", "work resumed")
        self.assertEqual(code, 4, out + err)
        self.assertIn("you stand in the folder of the case", err)

    def test_readme_from_stdin_by_dash_is_named_as_piped(self):  # Codex acceptance, round 4
        os.chdir(self.parent)
        code, out, err = run("readme", "--file", "-")
        self.assertEqual(code, 4, out + err)
        self.assertIn("with the same text piped in", err)

    def test_reopen_names_no_door_that_cannot_run(self):  # Codex acceptance, round 4
        self.ok("case", "new", "ledger", "--goal", "Keep the ledger")
        ledger = next(Path(self.tmp.name, ".cases").glob("*-ledger"))
        self.ok("case", "cancel", "not needed now")
        self.ok("case", "use", self.child.name)
        os.chdir(ledger)
        code, out, err = run("case", "reopen", "work resumed")
        self.assertEqual(code, 4, out + err)
        self.assertNotIn("el case use", err.split("recovery: ", 1)[1], "the hand holds open cases only")
        here, _, _ = named(err)
        self.ok(*shlex.split(here)[1:], "case", "reopen", "work resumed")

    def test_a_closed_case_you_stand_in_is_named_closed(self):  # Codex acceptance, round 5
        self.ok("case", "new", "ledger", "--goal", "Keep the ledger")
        ledger = next(Path(self.tmp.name, ".cases").glob("*-ledger"))
        self.ok("case", "cancel", "not needed now")
        self.ok("case", "use", self.child.name)
        os.chdir(ledger)
        code, out, err = run("phase", "plan", "2", "More", "--goal", "keep going")
        self.assertEqual(code, 4, out + err)
        rec = err.split("recovery: ", 1)[1]
        self.assertIn("is closed — what it takes now is its own rule", rec, "named, not a rebuilt retry (round 6)")
        self.assertNotIn("el case use", rec)

    def test_piped_text_is_asked_before_the_write(self):  # Codex acceptance, round 7: a denied write spoke first
        import io
        import sys
        os.chdir(self.parent)
        self.child.chmod(0o555)
        stdin, sys.stdin = sys.stdin, io.StringIO((self.parent / "README.md").read_text(encoding="utf-8"))
        try:
            code, out, err = run("readme")
        finally:
            sys.stdin = stdin
            self.child.chmod(0o755)
        self.assertEqual(code, 4, out + err)
        self.assertIn("you stand in the folder of the case", err)


if __name__ == "__main__":
    unittest.main()
