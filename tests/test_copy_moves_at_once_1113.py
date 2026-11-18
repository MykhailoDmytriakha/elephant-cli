"""A feedback of 2026-11-13: `done N.M file:<copy>` — the copy made while the live file was unchanged, same bytes — ADDED
a second proof; after the live file was edited, `check` said F20 and its door «done N.M file:<the copy> moves the proof
there»; that second done moved it, and printed «result renewed» — the accepted item's result became the words about the
move. The same bytes are the same proof: the copy takes the line at once, and a move is not a new claim, so it does not
restate the result either — the words given with it go to the journal."""
import re
import shlex
import shutil
import unittest

from elephant import grammar
from tests.test_commands import run
from tests.test_proof_version_1002 import Base, DOER


class CopyMovesAtOnce(Base):
    def setUp(self):
        super().setUp()
        code, err = self.accept()
        self.assertEqual(code, 0, err)
        self.as_(DOER)
        shutil.copy(self.case() / "docs/note.txt", self.case() / "docs/note.v1.txt")  # same bytes, live file unchanged

    def item(self):
        return grammar.parse_todo(self.todo()).phase(1).items[0]

    def files(self):
        return [pr for k, pr in self.item().evidence if k == "file"]

    def test_the_reports_acceptance(self):  # cp A B; done N.M file:B → only B; A edited → check clean; result unchanged
        code, out, err = run("todo", "done", "1.1", "file:docs/note.v1.txt", "proof is the kept snapshot")
        self.assertEqual(code, 0, err)
        self.assertIn("1.1: the proof moved to docs/note.v1.txt", out + err)
        self.assertEqual(len(self.files()), 1, self.todo())
        self.assertIn("note.v1.txt", self.files()[0])
        item = self.item()
        self.assertEqual(item.result, "Note written", "a move does not restate the result")
        self.assertTrue(item.accepted, "the bytes accepted are the bytes that prove it")
        self.assertIn(DOER, item.done_by)
        self.assertNotIn("result renewed", out + err)
        self.assertIn("proof is the kept snapshot", (self.case() / "JOURNAL.md").read_text(encoding="utf-8"),
                      "the words about the move go to the journal")
        # the restate door printed after the move runs as printed (the acceptor's round, 2026-11-18: `<a proof it has>`)
        m = re.search(r'words with no new proof restate it: (el todo done 1\.1 .+? "…")', out + err)
        self.assertTrue(m, out + err)
        self.assertNotIn("<", m.group(1))
        code, out2, err2 = run(*shlex.split(m.group(1))[1:])
        self.assertEqual(code, 0, out2 + err2)
        self.write("Version B: the live file goes on.\n")
        code, out, err = run("check")
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("changed since done", run("order")[1])

    def test_a_move_from_two_lines_keeps_the_result(self):
        # the state the old el left — both proofs stand, the live one changed — and the door F20 printed: the move keeps
        # the result (a fresh done with both files is the one way to that state now)
        code, _, err = run("todo", "reopen", "1.1", "round two")
        self.assertEqual(code, 0, err)
        code, _, err = run("todo", "done", "1.1", "file:docs/note.txt", "file:docs/note.v1.txt", "Note written")
        self.assertEqual(code, 0, err)
        self.assertEqual(len(self.files()), 2, self.todo())
        self.write("Version B: the live file goes on.\n")
        code, out, err = run("todo", "done", "1.1", "file:docs/note.v1.txt", "moved to the kept copy")
        self.assertEqual(code, 0, err)
        self.assertIn("1.1: the proof moved to docs/note.v1.txt", out + err)
        self.assertNotIn("result renewed", out + err)
        self.assertEqual(self.item().result, "Note written")
        self.assertEqual(len(self.files()), 1)
        self.assertIn("moved to the kept copy", (self.case() / "JOURNAL.md").read_text(encoding="utf-8"))

    def test_the_restate_door_names_a_proof_that_is_there(self):  # the acceptor's round 2, 2026-11-18
        self.write("Other proof.\n", "docs/other.txt")
        self.ok_("todo", "done", "1.1", "file:docs/other.txt", "second proof")
        (self.case() / "docs/note.txt").unlink()  # the first proof's file is gone
        shutil.copy(self.case() / "docs/other.txt", self.case() / "docs/kept.txt")
        out = self.ok_("todo", "done", "1.1", "file:docs/kept.txt", "Move caption")
        m = re.search(r'words with no new proof restate it: (el todo done 1\.1 .+? "…")', out)
        self.assertTrue(m, out)
        self.assertIn("kept.txt", m.group(1))
        self.ok_(*shlex.split(m.group(1))[1:])

    def test_two_copies_of_the_same_bytes_name_the_one_kept(self):  # the acceptor's round 3, 2026-11-18
        for name in ("b.txt", "c.txt"):
            shutil.copy(self.case() / "docs/note.txt", self.case() / "docs" / name)
        out = self.ok_("todo", "done", "1.1", "file:docs/b.txt", "file:docs/c.txt", "Move caption")
        files = self.files()
        self.assertEqual(len(files), 1, self.todo())
        m = re.search(r'words with no new proof restate it: (el todo done 1\.1 .+? "…")', out)
        self.assertTrue(m, out)
        kept = re.search(r"\(docs/(\w)\.txt\)", files[0]).group(1)
        self.assertIn(f"docs/{kept}.txt", m.group(1))
        out = self.ok_(*shlex.split(m.group(1).replace('"…"', '"restated words"'))[1:])
        self.assertNotIn("the proof moved", out, "the printed door restates; it does not move the proof again")
        self.assertEqual(self.item().result, "restated words")

    def test_the_restate_door_never_names_a_changed_file(self):  # the acceptor's round 4, 2026-11-18
        self.write("Other proof.\n", "docs/other.txt")
        self.ok_("todo", "done", "1.1", "file:docs/other.txt", "second proof")
        self.write("Version B: changed.\n")  # the first proof's file no longer holds its version
        shutil.copy(self.case() / "docs/other.txt", self.case() / "docs/b.txt")
        out = self.ok_("todo", "done", "1.1", "file:docs/b.txt", "file:docs/other.txt", "Move caption")
        m = re.search(r'words with no new proof restate it: (el todo done 1\.1 .+? "…")', out)
        self.assertTrue(m, out)
        self.assertNotIn("note.txt", m.group(1))
        accepted = self.item().accepted
        out = self.ok_(*shlex.split(m.group(1).replace('"…"', '"restated words"'))[1:])
        self.assertNotIn("new version", out)
        self.assertEqual(self.item().accepted, accepted, "a restate keeps the acceptance")
        self.assertEqual(self.item().result, "restated words")

    def ok_(self, *argv):
        code, out, err = run(*argv)
        self.assertEqual(code, 0, out + err)
        return out + err

    def test_words_with_no_move_still_restate_the_result(self):  # the old door stays: the same proof, new words
        code, out, err = run("todo", "done", "1.1", "file:docs/note.txt", "Note written and checked")
        self.assertEqual(code, 0, err)
        self.assertIn("result renewed", out + err)
        self.assertEqual(self.item().result, "Note written and checked")


if __name__ == "__main__":
    unittest.main()
