"""The radio, Codex #238, 2026-11-12: `el todo note` was refused F4 — 201 of 200 lines of the agent's text, 82 in one open
phase — and the refusal's first door said «a pocket that holds a story points at a file of the case instead (el todo note
N.M --edit K "[name](docs/x.md)")». A note rewritten as a link is still one line: the door freed none, and the phase could
not close yet. The refusal names the doors that free lines: the node that holds the most notes, folded into one file of the
case — note 1 keeps the link, note 2 is dropped until one is left — and each printed command runs as printed.

The acceptor's round, 2026-11-18: the count came from the write refused — a note added under the same item made «7 notes»
and `--drop 7` over six saved; one saved note printed `--drop 2`; notes under a sub-item, a Later line or a phase got no
door; `el phase close N` and `el todo cancel N.M` were placeholders that fail run as printed. Round 2: an item added with
three notes and refused was named as the node to fold — the doors are read from TODO as saved, never from the write."""
import re
import shlex
import unittest

from elephant import grammar, stamp, store
from tests.test_commands import run
from tests.test_own_lines_1028 import Base

NOTE_DOOR = re.compile(r"(el (?:todo|phase) note \S+) --edit 1 \"\[name\]\(docs/x\.md\)\" — then drop note 2 until one is "
                       r"left: (el (?:todo|phase) note \S+) --drop 2 \(")


class RoomDoors(Base):
    def _full(self, head: str, notes_at: str, n: int):
        """Phase 1 open, `head` lines first (the node that holds `n` notes), then items with a why each — up to the limit."""
        self.ok("phase", "open", "1", "Work", "--goal", "w")
        body, _ = stamp.split(self.read("TODO.md"))
        lines = body.rstrip("\n").split("\n")
        later = ""
        if head.startswith("  - [ ] L"):  # a Later line lives under its own head, after the phases
            later, head = "\n## Later\n" + head + "".join(f"{notes_at}note: step {k}\n" for k in range(1, n + 1)), ""
        elif head == "phase":
            lines[-1] += "\n" + "".join(f"{notes_at}note: step {k}\n" for k in range(1, n + 1)).rstrip("\n")
            head = ""
        else:
            head += "".join(f"{notes_at}note: step {k}\n" for k in range(1, n + 1))
        body = "\n".join(lines) + "\n" + head
        own = lambda: grammar.todo_lines(f"{body}{later}".rstrip("\n").split("\n"))[0]
        m = 2
        while own() < grammar.TODO_MAX_LINES:
            body += f"  - [ ] 1.{m} item {m}\n" if own() == grammar.TODO_MAX_LINES - 1 else f"  - [ ] 1.{m} item {m}\n    - why: why {m}\n"
            m += 1
        store.write(self.case(), "TODO.md", body + later)
        self.assertEqual(grammar.todo_lines(stamp.split(self.read("TODO.md"))[0].rstrip("\n").split("\n"))[0], grammar.TODO_MAX_LINES)

    def refused(self, *argv):
        code, _, err = run(*argv)
        self.assertEqual(code, 3, err)
        return err

    def follow(self, err: str, notes: int):
        """Run the printed doors as printed: the file first, note 1 as its link, note 2 dropped until one is left."""
        m = NOTE_DOOR.search(err)
        self.assertTrue(m, err)
        (self.case() / "docs").mkdir(exist_ok=True)
        (self.case() / "docs" / "x.md").write_text("# setup\nsummary: the bench setup steps\n", encoding="utf-8")
        self.ok(*shlex.split(f'{m.group(1)} --edit 1 "[name](docs/x.md)"')[1:])
        for _ in range(notes - 1):
            self.ok(*shlex.split(f"{m.group(2)} --drop 2")[1:])

    def test_the_reports_acceptance(self):
        self._full("  - [ ] 1.1 set up the bench\n", "    - ", 6)
        err = self.refused("todo", "note", "1.50", "one more")
        self.assertIn("1.1 holds the most notes", err)
        self.assertIn("a note rewritten as a link frees none", err)
        self.follow(err, 6)
        self.ok("todo", "note", "1.50", "one more")  # the lines freed are real
        self.assertEqual(grammar.parse_todo(self.read("TODO.md")).phase(1).items[0].notes, ["[name](docs/x.md)"])

    def test_a_note_refused_under_the_same_item_names_no_note_it_does_not_have(self):
        self._full("  - [ ] 1.1 set up the bench\n", "    - ", 6)
        err = self.refused("todo", "note", "1.1", "overflow")
        self.assertNotIn("--drop 7", err)
        self.follow(err, 6)

    def test_a_refused_write_is_not_read_for_the_doors(self):  # the acceptor's round 2, 2026-11-18
        self._full("  - [ ] 1.1 set up the bench\n", "    - ", 0)
        err = self.refused("todo", "add", "1", "Unsaved item", "--note", "alpha", "--note", "beta", "--note", "gamma")
        self.assertNotIn("--edit", err)
        self.assertNotIn("holds the most notes", err)
        self.assertTrue(err.rstrip("\n").endswith("(el help cancel)"), err)

    def test_two_saved_notes_fold_to_one(self):
        self._full("  - [ ] 1.1 set up the bench\n", "    - ", 2)
        err = self.refused("todo", "note", "1.1", "a third")
        self.follow(err, 2)
        self.ok("todo", "note", "1.1", "a third")

    def test_one_saved_note_gets_no_fold_door(self):
        self._full("  - [ ] 1.1 set up the bench\n", "    - ", 1)
        err = self.refused("todo", "note", "1.1", "a second")
        self.assertNotIn("--drop", err)
        self.assertNotIn("--edit", err)

    def test_a_sub_item_a_later_line_and_a_phase_get_their_own_door(self):
        for head, at, ref in (("  - [ ] 1.1 set up\n    - [ ] 1.1.1 the bench\n", "      - ", "el todo note 1.1.1"),
                              ("  - [ ] L1 an idea — since: 2026-11-01\n", "    - ", "el todo note L1"),
                              ("phase", "  - ", "el phase note 1")):
            with self.subTest(ref=ref):
                self.tearDown()
                self.setUp()
                self._full(head, at, 5)
                err = self.refused("todo", "add", "1", "one more item")
                self.assertIn(f"{ref} --edit 1", err)
                self.follow(err, 5)
                self.ok("todo", "add", "1", "one more item")

    def test_no_placeholder_command_ends_the_refusal(self):
        self._full("  - [ ] 1.1 set up the bench\n", "    - ", 6)
        err = self.refused("todo", "note", "1.50", "one more")
        self.assertNotIn("el phase close N", err)
        self.assertNotIn("el todo cancel N.M", err)
        self.assertIn("phase 1 Work holds", err)
        last = err.rstrip("\n").split("\n")[-1]
        self.assertTrue(last.endswith("(el help cancel)"), last)
        self.ok("help", "cancel")

    def test_the_re_run_question_names_the_same_doors(self):
        self._full("  - [ ] 1.1 set up the bench\n", "    - ", 6)
        out, _ = self.ok("todo", "done", "1.2", "run:make test → OK", "the second is done")
        self.assertIn("TODO holds 300 of 300 lines of your text: make room first — 1 finished item(s) hold 1 lines of why, notes and expect "
                      "— el todo fold", out)
        self.assertIn(" · 1.1 holds the most notes", out)


if __name__ == "__main__":
    unittest.main()
