"""Batch 71 — seven reports of 2026-11-30…12-03: el asked for a word twice, read a form wrong, lost a word or a path, and
called live work over.

1. A done proven by the owner's word alone stood [/], and the close asked `accept --by owner` with the same words (11-30):
   that word is the acceptance — nothing for a second hand to re-run; accepted in the same write, counted as his word.
2. `el todo add 4.6 "…"` — the number the agent wanted the new item to take (12-01): the refusal names the form and prints
   the add for the phase with the same words; a refused add of the session only where the number skips the next free one.
3. `el phase agree 5 "…"` before phase 5 was planned (12-02): «plan it first» lost the owner's words and the order.
4. `el mv` rewrote the links and left `[file: <old path>]` in an expect (12-02): a promise of the file follows it.
5. The first of five adds refused, the four after it took 2.1–2.4, the agent had them as 2.2–2.5 (12-02): the add that
   takes the refused number says so, once.
6. `next: accept 2.1–2.7` was called behind you while all seven stood [/] (12-03): under two hands an item ends at its
   acceptance.
7. Two items expecting `[file: evidence/…]` were called one artifact (12-03): a placeholder names none.

Every door a refusal prints is run here as printed."""
import os
import re
import shlex
from pathlib import Path

from tests.test_commands import run
from tests.test_own_lines_1028 import Base

TWO_HANDS = "rule: two hands — the owner agrees each phase's scope, a fresh session accepts each done item"


def _door(text: str, pattern: str) -> list:
    m = re.search(pattern, text, re.M)  # a refusal may carry a second line (the same-wall question)
    assert m, text
    return shlex.split(m.group(1))[1:]  # without the leading `el`


class OwnerWordIsTheAcceptance(Base):
    def setUp(self):
        super().setUp()
        self.ok("readme", "add", "context", TWO_HANDS)
        self.ok("phase", "open", "1", "Architecture", "--goal", "the architecture accepted [owner]")
        self.ok("phase", "agree", "1", "the owner agreed")
        self.ok("todo", "add", "1", "the owner accepts the architecture", "--expect", "[owner]")

    def test_the_reports_acceptance(self):  # done owner, then close — no second record of the same word
        out, _ = self.ok("todo", "done", "1.1", "owner", "the owner at noon: «yes, this is accepted»")
        self.assertIn("accepted: 1.1 by the owner's word", out)
        self.assertIn("- [x] 1.1 the owner accepts the architecture", self.read("TODO.md"))
        self.assertIn("accepted: owner · the owner's word", self.read("TODO.md"))
        out, _ = self.ok("phase", "close", "1", "accepted by the owner", "--reflect", "r", "--align", "a")
        self.assertIn("1 of 1 done accepted — the owner's word 1", out)

    def test_a_file_beside_the_word_waits_for_a_second_hand(self):
        (self.case() / "board.png").write_bytes(b"png")
        self.ok("todo", "done", "1.1", "owner", "file:board.png", "the owner saw the board")
        self.assertIn("- [/] 1.1", self.read("TODO.md"), "a file is something a second hand can open")

    def test_a_file_added_later_joins_the_record_as_for_any_accepted_item(self):
        self.ok("todo", "done", "1.1", "owner", "the owner: accepted")
        (self.case() / "board.png").write_bytes(b"png")
        self.ok("todo", "done", "1.1", "file:board.png", "the board behind it")  # a proof for an old tick: an edit
        self.assertIn("- [x] 1.1", self.read("TODO.md"))
        (self.case() / "board.png").write_bytes(b"png v2")  # a new version of it is a new claim
        self.ok("todo", "done", "1.1", "file:board.png", "the board redrawn")
        self.assertIn("- [/] 1.1", self.read("TODO.md"))

    def test_without_the_rule_nothing_is_drawn_for_acceptance(self):
        self.ok("readme", "drop", "context", "1")
        out, _ = self.ok("todo", "done", "1.1", "owner", "the owner: accepted")
        self.assertNotIn("by the owner's word", out)
        self.assertNotIn("accepted:", self.read("TODO.md"))


class AddWithTheNumberItWants(Base):
    def setUp(self):
        super().setUp()
        self.ok("phase", "open", "4", "Routes", "--goal", "the routes")
        for k in range(5):
            self.ok("todo", "add", "4", f"step {k + 1}")

    def test_the_reports_acceptance(self):  # the next free number: the form, the door, no old refusal
        code, _, err = run("todo", "add", "4", "x " * 60)  # an add refused by length, long before
        self.assertEqual(code, 3)
        self.ok("todo", "add", "4", "step 5 again, shorter")  # redone: 4.6
        code, out, err = run("todo", "add", "4.7", "маршрут по разделу: шаги, части текста, экраны", "--why", "his word")
        self.assertEqual(code, 4, out + err)
        text = out + err
        self.assertIn("no item 4.7 to put a sub-item under", text)
        self.assertIn("`el todo add N.M` adds a sub-item to item N.M", text)
        self.assertIn("the next free number of phase 4 is 4.7", text)
        self.assertNotIn("refused `el todo add 4`", text, "the next number: an old refusal is no cause here")
        self.ok(*_door(text, r": (el todo add 4 .*)$"))
        self.assertIn("4.7 маршрут по разделу: шаги, части текста, экраны", self.read("TODO.md"))
        self.assertIn("why: his word", self.read("TODO.md"))

    def test_a_number_past_the_next_names_a_refused_add(self):
        code, _, _ = run("todo", "add", "4", "y " * 60)
        self.assertEqual(code, 3)
        code, out, err = run("todo", "add", "4.7", "the seventh")
        self.assertEqual(code, 4)
        self.assertIn("4.6", out + err)
        self.assertIn("refused `el todo add 4` 1 time(s)", out + err, "a gap: a lost add may be what it counts")

    def test_a_long_text_prints_no_door_that_would_be_refused(self):
        code, out, err = run("todo", "add", "4.6", "z " * 60)
        self.assertEqual(code, 4)
        self.assertIn("rephrase it first", out + err)

    # the second hand, round 1 (Codex, 2026-12-03): a printed add was refused as printed, or lost --before
    def test_a_pocket_over_its_limit_prints_no_ready_add(self):
        for flag in ("--expect", "--why"):
            code, out, err = run("todo", "add", "4.6", "Text fits", flag, "x" * 153)
            self.assertEqual(code, 4)
            self.assertIn("as given it would be refused too", out + err, flag)
            self.assertNotIn('el todo add 4 "Text fits"', out + err, flag)

    def test_a_dead_after_prints_no_ready_add(self):
        code, out, err = run("todo", "add", "4.6", "Text fits — after: 4.9")
        self.assertIn("as given it would be refused too: no item 4.9 to be after", out + err)

    def test_before_is_kept_and_the_door_runs_as_printed(self):
        code, out, err = run("todo", "add", "4.6", "Insert before second", "--before", "4.2")
        self.assertEqual(code, 4)
        self.ok(*_door(out + err, r"is 4\.6: (el todo add 4 .*)$"))
        todo = self.read("TODO.md")
        self.assertLess(todo.index("4.6 Insert before second"), todo.index("4.2 step 2"))

    def test_a_number_given_before_is_named_so_not_as_a_refused_add(self):
        run("todo", "add", "4", "q " * 60)  # a refused add in the session
        self.ok("todo", "cancel", "4.5", "not needed")
        code, out, err = run("todo", "add", "4.5", "Reuse neither")
        self.assertIn("4.5 was given before and is gone", out + err)
        self.assertNotIn("refused `el todo add 4`", out + err)

    def test_a_missing_phase_names_the_form_and_its_plan(self):
        code, out, err = run("todo", "add", "7.2", "Wanted words")
        self.assertEqual(code, 4)
        self.assertIn("`el todo add N.M` adds a sub-item", out + err)
        self.assertIn("el phase plan", out + err)

    # the second hand, round 2 (Codex, 2026-12-03): a value starting with `-`, `--before 03.02`, a missing phase
    def test_a_dashed_value_prints_a_door_that_runs(self):
        code, out, err = run("todo", "add", "4.6", "Text fits", "--why=--required", "--expect", "[owner]")
        self.assertEqual(code, 4)
        self.ok(*_door(out + err, r"is 4\.6: (el todo add 4 .*)$"))
        self.assertIn("why: --required", self.read("TODO.md"))
        code, out, err = run("todo", "add", "4.7", "--", "-dashed text")
        self.ok(*_door(out + err, r"is 4\.7: (el todo add 4 .*)$"))
        self.assertIn("4.7 -dashed text", self.read("TODO.md"))

    def test_before_as_the_add_reads_it(self):
        code, out, err = run("todo", "add", "4.6", "Insert", "--before", "04.02")
        self.ok(*_door(out + err, r"is 4\.6: (el todo add 4 .*)$"))
        todo = self.read("TODO.md")
        self.assertLess(todo.index("4.6 Insert"), todo.index("4.2 step 2"))

    def test_a_missing_phase_then_names_the_add_for_the_phase(self):  # Codex, round 10: not another phase's number
        code, out, err = run("todo", "add", "7.2", "Wanted words", "--expect", "[owner]")
        chain = re.search(r"(?m)then the add: (el phase plan 7 .*)$", out + err).group(1).split(" && ")
        self.ok("phase", "plan", "7", "Seven", "--goal", "s")
        self.ok(*shlex.split(chain[1])[1:])
        self.assertIn("7.1 Wanted words", self.read("TODO.md"))

    def test_a_dashed_text_with_a_space_is_words(self):  # Codex, round 4: argparse reads `-dry run` as words
        code, out, err = run("todo", "add", "4.6", "-dry run", "--expect", "[owner]")
        self.ok(*_door(out + err, r"is 4\.6: (el todo add 4 .*)$"))
        self.assertIn("4.6 -dry run", self.read("TODO.md"))

    def test_item_zero_was_never_given(self):  # Codex, round 4: «1.0 was given before»
        code, out, err = run("todo", "add", "4.0", "A new proof")
        self.assertNotIn("was given before", out + err)

    def test_the_parser_decides_what_is_an_option(self):  # Codex, round 5: `--expect=…` is an option, `-5` is words
        code, out, err = run("todo", "add", "4.6", "--", "--expect=ship now")
        self.ok(*_door(out + err, r"is 4\.6: (el todo add 4 .*)$"))
        self.assertIn("4.6 --expect=ship now", self.read("TODO.md"))
        code, out, err = run("todo", "add", "4.7", "-5", "--expect", "[owner]")
        self.ok(*_door(out + err, r"is 4\.7: (el todo add 4 .*)$"))
        self.assertIn("4.7 -5", self.read("TODO.md"))

    def test_the_words_as_the_add_stores_them(self):  # Codex, round 6: a line break, an empty argument
        code, out, err = run("todo", "add", "4.6", "First line\nSecond line", "--expect", "[owner]")
        self.assertEqual(len([ln for ln in err.split("\n") if "el todo add 4" in ln]), 1, err)
        self.ok(*_door(out + err, r"is 4\.6: (el todo add 4 .*)$"))
        self.assertIn("4.6 First line Second line", self.read("TODO.md"))
        code, out, err = run("todo", "add", "4.7", "Publish", "", "notes", "--expect", "[owner]")
        self.ok(*_door(out + err, r"is 4\.7: (el todo add 4 .*)$"))
        self.assertIn("4.7 Publish notes", self.read("TODO.md"))

    def test_words_that_read_as_a_pocket_print_no_ready_door(self):  # Codex, round 7: `'' 'note: Publish'`
        code, out, err = run("todo", "add", "4.6", "", "note: Publish", "--expect", "[owner]")
        self.assertIn("as given it would be refused too: the words begin as a pocket line", out + err)

    def test_a_pocket_word_with_a_date_is_words(self):  # Codex, round 8: `note — due: …` is the add's words
        code, out, err = run("todo", "add", "4.6", "note — due: 2026-12-04", "--expect", "[owner]")
        self.ok(*_door(out + err, r"is 4\.6: (el todo add 4 .*)$"))
        self.assertIn("4.6 note — due: 2026-12-04", self.read("TODO.md"))

    def test_option_like_words_with_options_print_a_door_that_runs(self):  # Codex, round 7
        code, out, err = run("todo", "--expect", "[owner]", "add", "4.6", "--", "--release")
        self.ok(*_door(out + err, r"is 4\.6: (el todo .*)$"))
        self.assertIn("4.6 --release", self.read("TODO.md"))
        self.assertIn("expect: [owner]", self.read("TODO.md"))

    def test_an_add_without_words_prints_no_ready_door(self):  # Codex, round 3
        code, out, err = run("todo", "add", "4.9", "--expect", "[owner]")
        self.assertIn("as given it would be refused too: the item has no words", out + err)

    def test_an_item_that_is_there_still_takes_a_sub_item(self):
        out, _ = self.ok("todo", "add", "4.2", "a probe")
        self.assertIn("added: 4.2.1", out)


class AgreeBeforePlan(Base):
    def test_the_reports_acceptance(self):
        words = "the owner at ten: «the stack first, then the code»"
        code, out, err = run("phase", "agree", "5", words)
        self.assertEqual(code, 4)
        self.assertIn("plan it, then agree again — the words wait for it", out + err)
        door = re.search(r"&& (el phase agree 5 .*)$", out + err).group(1)
        self.ok("phase", "plan", "5", "First version", "--goal", "a working app")
        self.ok(*shlex.split(door)[1:])
        self.assertIn(f"объём фазы 5 утверждён владельцем: «{words}»", self.read("JOURNAL.md"))

    def test_a_note_over_its_limit_prints_no_chain(self):  # Codex, round 1: the plan ran, the note was refused
        code, out, err = run("phase", "note", "3", "x" * 153)
        self.assertEqual(code, 4)
        self.assertNotIn("&&", out + err)
        self.assertIn("as given it would be refused too: note: is 153 visible chars", out + err)

    def test_after_a_refused_plan_the_call_keeps_its_words(self):  # Codex, round 1
        code, _, _ = run("phase", "plan", "3", "Work", "--goal", "word " * 25)
        self.assertNotEqual(code, 0)
        for verb in ("agree", "note"):
            code, out, err = run("phase", verb, "3", "Keep these exact words")
            self.assertEqual(code, 4)
            self.assertIn(f'then this one: el phase {verb} 3 "Keep these exact words"', out + err, verb)

    def test_dashed_words_print_a_chain_that_runs(self):  # Codex, round 2: `"--force"` was read as an option
        for verb, n in (("agree", "3"), ("note", "4")):
            code, out, err = run("phase", verb, n, "--", "--force words")
            self.assertEqual(code, 4, verb)
            chain = re.search(rf"(?m)(el phase plan {n} .*)$", out + err).group(1).split(" && ")
            self.ok("phase", "plan", n, "Work", "--goal", "w")
            self.ok(*shlex.split(chain[1])[1:])
        self.assertIn("«--force words»", self.read("JOURNAL.md"))
        self.assertIn("--force words", self.read("TODO.md"))

    def test_a_note_keeps_its_words_the_same_way(self):
        code, out, err = run("phase", "note", "3", "the permit expires 12-20")
        self.assertEqual(code, 4)
        self.assertIn('&& el phase note 3 "the permit expires 12-20"', out + err)


class PromiseFollowsTheFile(Base):
    def setUp(self):
        super().setUp()
        (self.case() / "docs" / "calls").mkdir(parents=True)
        (self.case() / "docs" / "calls" / "a.md").write_text("# A\nsummary: a call sheet\n", encoding="utf-8")
        self.ok("phase", "open", "1", "Calls", "--goal", "the sheet ready [file: docs/calls/a.md]")
        self.ok("todo", "add", "1", "the call sheet", "--expect", "done [file: docs/calls/a.md] · read [file: the sheet]")
        self.ok("phase", "plan", "2", "Next", "--goal", "sent [file: docs/calls/a.md]")

    def test_the_reports_acceptance(self):
        out, _ = self.ok("mv", "docs/calls/a.md", "docs/calls/2026-12-02-a.md")
        self.assertEqual(self.read("TODO.md").count("docs/calls/a.md"), 0, self.read("TODO.md"))
        self.assertIn("expect: done [file: docs/calls/2026-12-02-a.md] · read [file: the sheet]", self.read("TODO.md"))
        self.assertIn("sent [file: docs/calls/2026-12-02-a.md]", self.read("TODO.md"))
        phase_file = (self.case() / "phases" / "1-calls.md").read_text(encoding="utf-8")
        self.assertIn("[file: docs/calls/2026-12-02-a.md]", phase_file)

    def test_relink_mends_a_promise_left_behind(self):
        os.replace(self.case() / "docs" / "calls" / "a.md", self.case() / "docs" / "b.md")  # moved without el
        self.ok("relink", "docs/calls/a.md", "docs/b.md")
        self.assertEqual(self.read("TODO.md").count("docs/calls/a.md"), 0)

    def test_every_way_of_writing_the_path(self):  # Codex, round 1: backticks with ./, a space, several slots in a goal
        rel = f".cases/{self.case().name}/docs/calls/a.md"
        (self.case() / "docs" / "space old.md").write_text("# s\nsummary: s\n", encoding="utf-8")
        (self.case() / "docs" / "example.md").write_text(
            "# ex\nsummary: ex\n\n`[file: docs/calls/a.md]`\n\n[file: `docs/calls/a.md`] [file: `./docs/calls/a.md`]\n",
            encoding="utf-8")
        for slot in ("[file: `./docs/calls/a.md`]", f"[file: {rel}]", "[file: docs/space old.md]"):
            self.ok("todo", "add", "1", f"slot {len(slot)}", "--expect", slot)
        self.ok("mv", "docs/calls/a.md", "docs/b.md")
        out, _ = self.ok("mv", "docs/space old.md", "docs/space new.md")
        self.assertNotIn("no links pointed at it", out)
        todo = self.read("TODO.md")
        for gone in ("docs/calls/a.md", "space old"):
            self.assertNotIn(gone, todo)
        self.assertIn(f"[file: .cases/{self.case().name}/docs/b.md]", todo, "the writer's form from the project is kept")
        self.assertIn("[file: `./docs/b.md`]", todo)
        example = (self.case() / "docs" / "example.md").read_text(encoding="utf-8")
        self.assertIn("[file: `docs/calls/a.md`] [file: `./docs/calls/a.md`]", example,
                      "a document's slot is the writer's text: el reads promises in expect, a goal and Context only")

    def test_the_kind_is_never_rewritten(self):  # Codex, round 2: `[file: file]` became `[out.txt: file]`
        (self.case() / "file").write_text("x\n", encoding="utf-8")
        self.ok("todo", "add", "1", "a file named file", "--expect", "[file: file]")
        self.ok("mv", "file", "out.txt")
        self.assertIn("expect: [file: out.txt]", self.read("TODO.md"))
        self.assertNotIn("[out.txt:", self.read("TODO.md"))

    def test_the_case_file_is_the_one_meant(self):  # Codex, round 3: a project file of the same path moved
        root = Path(self.tmp.name)
        (root / "docs" / "calls").mkdir(parents=True)
        (root / "docs" / "calls" / "a.md").write_text("# project a\n", encoding="utf-8")
        os.replace(root / "docs" / "calls" / "a.md", root / "docs" / "calls" / "b.md")
        self.ok("relink", str(root / "docs" / "calls" / "a.md"), str(root / "docs" / "calls" / "b.md"))
        self.assertIn("done [file: docs/calls/a.md]", self.read("TODO.md"), "the promise names the case's own file")

    def test_written_so_that_el_reads_the_moved_file(self):  # Codex, round 4: the case has docs/new.md of its own
        root = Path(self.tmp.name)
        (root / "docs").mkdir()
        (root / "docs" / "old.md").write_text("# project old\n", encoding="utf-8")
        (self.case() / "docs" / "new.md").write_text("# case new\nsummary: the case's own\n", encoding="utf-8")
        self.ok("todo", "add", "1", "the project file", "--expect", "[file: docs/old.md]")
        os.replace(root / "docs" / "old.md", root / "docs" / "new.md")
        self.ok("relink", str(root / "docs" / "old.md"), str(root / "docs" / "new.md"))
        self.assertIn("[file: ../../docs/new.md]", self.read("TODO.md"), "from the case: el reads the case first")

    def test_a_folder_of_the_case_is_no_file(self):  # Codex, round 4: as `_evidence_file` reads — a FILE first
        root = Path(self.tmp.name)
        (root / "docs").mkdir()
        (root / "docs" / "old.md").write_text("# project old\n", encoding="utf-8")
        (self.case() / "docs" / "old.md").mkdir()
        self.ok("todo", "add", "1", "the project file", "--expect", "[file: docs/old.md]")
        os.replace(root / "docs" / "old.md", root / "docs" / "moved.md")
        self.ok("relink", str(root / "docs" / "old.md"), str(root / "docs" / "moved.md"))
        self.assertIn("[file: docs/moved.md]", self.read("TODO.md"))

    def test_a_name_with_a_bracket_keeps_the_promise_and_says_so(self):  # Codex, round 3
        code, out, err = run("mv", "docs/calls/a.md", "docs/report[final].md")
        self.assertEqual(code, 0, err)
        self.assertIn("stays as written — the new path cannot stand in the promise (a `]` would end the promise", out + err)
        self.assertIn("[file: docs/calls/a.md]", self.read("TODO.md"))
        self.assertNotIn("[file: docs/report[final", self.read("TODO.md"))

    def test_a_backtick_in_the_name_keeps_the_promise(self):  # Codex, round 5: read back as quoting, lost on the next move
        out, err = self.ok("mv", "docs/calls/a.md", "docs/report.md`")
        self.assertIn("a backtick would be read as quoting", out + err)
        self.assertIn("[file: docs/calls/a.md]", self.read("TODO.md"))

    def test_a_long_new_path_never_turns_the_move_into_a_refusal(self):  # Codex, round 5: F22 on el's own rewrite
        long = "docs/" + "l" * 145 + ".md"
        out, err = self.ok("mv", "docs/calls/a.md", long)
        self.assertIn("the write door would refuse the line", out + err)
        self.assertTrue((self.case() / long).is_file())
        self.assertIn("expect: done [file: docs/calls/a.md]", self.read("TODO.md"))

    def test_a_line_break_in_the_name_keeps_the_promise(self):  # Codex, round 6: the phase file broke
        out, err = self.ok("mv", "docs/calls/a.md", "docs/report\nfinal.md")
        self.assertIn("el reads a line with its spaces run together", out + err)
        code, out, err = run("check")
        self.assertEqual(code, 0, out + err)

    def test_each_promise_is_laid_on_its_own(self):  # Codex, round 6: one too long kept its neighbour old too
        self.ok("todo", "add", "1", "short one", "--expect", "[file: docs/calls/a.md]")
        filler = "word " * 22  # 110 chars: with a 120-char new path this expect passes 150, the short one does not
        self.ok("todo", "expect", "1.1", f"{filler.strip()} [file: docs/calls/a.md]")
        long = "docs/" + "m" * 40 + ".md"
        out, err = self.ok("mv", "docs/calls/a.md", long)
        todo = self.read("TODO.md")
        self.assertIn(f"expect: [file: {long}]", todo, "the short promise follows")
        self.assertIn("the write door would refuse the line", out + err)

    def test_a_run_of_spaces_keeps_the_promise(self):  # Codex, round 7: two spaces read as one named another file
        out, err = self.ok("mv", "docs/calls/a.md", "docs/report  final.md")
        self.assertIn("el reads a line with its spaces run together", out + err)
        self.assertIn("[file: docs/calls/a.md]", self.read("TODO.md"))

    def test_any_space_el_runs_together_keeps_the_promise(self):  # Codex, round 8: U+2028, NBSP
        for k, sep in enumerate(("\u2028", "\u00a0")):
            src = "docs/calls/a.md" if k == 0 else "docs/calls/a.md"
            out, err = self.ok("mv", src, f"docs/report{sep}final.md")
            self.assertIn("el reads a line with its spaces run together", out + err, repr(sep))
            self.assertIn("[file: docs/calls/a.md]", self.read("TODO.md"))
            self.ok("mv", f"docs/report{sep}final.md", "docs/calls/a.md")

    def test_a_link_name_with_nested_brackets_and_a_reference_link(self):  # Codex, round 8
        (self.case() / "other.md").write_text("# other\nsummary: other\n", encoding="utf-8")
        self.ok("todo", "note", "1.1", "[See [file: docs/calls/a.md]](other.md)")
        self.ok("todo", "note", "1.1", "[file: docs/calls/a.md][evidence]")
        self.ok("mv", "docs/calls/a.md", "docs/b.md")
        todo = self.read("TODO.md")
        self.assertIn("[See [file: docs/calls/a.md]](other.md)", todo)
        self.assertIn("[file: docs/calls/a.md][evidence]", todo)

    def test_a_name_of_a_reference_link_and_a_target_with_a_space(self):  # Codex, round 9
        self.ok("todo", "note", "1.1", "[See [file: docs/calls/a.md]][evidence]")
        self.ok("todo", "note", "1.1", "[See [file: docs/calls/a.md]](docs/calls/a.md)")
        self.ok("mv", "docs/calls/a.md", "docs/new final.md")
        todo = self.read("TODO.md")
        self.assertIn("[See [file: docs/calls/a.md]][evidence]", todo)
        self.assertIn("[See [file: docs/calls/a.md]](", todo)
        self.assertIn("expect: done [file: docs/new final.md]", todo, "the promise itself follows")

    def test_a_bracket_in_code_hides_no_promise(self):
        self.ok("todo", "expect", "1.1", "`arr[0` read [file: docs/calls/a.md]")
        self.ok("mv", "docs/calls/a.md", "docs/b.md")
        self.assertIn("expect: `arr[0` read [file: docs/b.md]", self.read("TODO.md"))

    def test_an_unpaired_bracket_makes_no_link(self):  # Codex, round 10: «Draft [ [file: …]» stayed old
        self.ok("todo", "add", "1", "verify", "--expect", "Draft [ [file: docs/calls/a.md]")
        self.ok("mv", "docs/calls/a.md", "docs/new final.md")
        self.assertIn("expect: Draft [ [file: docs/new final.md]", self.read("TODO.md"))

    def test_an_escaped_backslash_leaves_a_real_bracket(self):  # Codex, round 10: `\\[See [file: …]](other)`
        (self.case() / "other.md").write_text("# other\nsummary: other\n", encoding="utf-8")
        self.ok("todo", "note", "1.1", "\\\\[See [file: docs/calls/a.md]](other.md)")
        self.ok("mv", "docs/calls/a.md", "docs/b.md")
        self.assertIn("[See [file: docs/calls/a.md]](other.md)", self.read("TODO.md"))

    def test_a_link_opened_by_the_slots_own_bracket(self):  # Codex, round 11: `[file: a[b.md] x](other.md)`
        (self.case() / "docs" / "report[final.md").write_text("# r\nsummary: r\n", encoding="utf-8")
        (self.case() / "other.md").write_text("# other\nsummary: other\n", encoding="utf-8")
        self.ok("todo", "note", "1.1", "[file: docs/report[final.md] details](other.md)")
        self.ok("mv", "docs/report[final.md", "docs/new.md")
        self.assertIn("[file: docs/report[final.md] details](other.md)", self.read("TODO.md"), "the link is not broken")

    def test_a_link_name_is_the_writers(self):  # Codex, round 7: `[file: docs/calls/a.md](other.md)`
        (self.case() / "other.md").write_text("# other\nsummary: other\n", encoding="utf-8")
        self.ok("todo", "note", "1.1", "see [file: docs/calls/a.md](other.md)")
        self.ok("mv", "docs/calls/a.md", "docs/b.md")
        self.assertIn("see [file: docs/calls/a.md](other.md)", self.read("TODO.md"))

    def test_a_document_holds_no_promise(self):  # round 12: el reads promises where it reads them — expect, goal, Context
        p = self.case() / "docs" / "calls" / "a.md"
        p.write_text("# A\nsummary: a call sheet\n\nthis sheet: [file: docs/calls/a.md]\n", encoding="utf-8")
        self.ok("mv", "docs/calls/a.md", "docs/c.md")
        self.assertIn("this sheet: [file: docs/calls/a.md]", (self.case() / "docs" / "c.md").read_text(encoding="utf-8"))
        self.assertIn("expect: done [file: docs/c.md]", self.read("TODO.md"))

    def test_a_context_promise_follows_and_a_rule_line_does_not(self):
        self.ok("readme", "add", "context", "the case delivers the sheet [file: docs/calls/a.md]")
        self.ok("mv", "docs/calls/a.md", "docs/c.md")
        self.assertIn("the case delivers the sheet [file: docs/c.md]", self.read("README.md"))

    def test_the_promise_done_will_read_names_the_moved_file(self):  # the principle: the reader of the line decides
        from elephant import grammar
        for expect in ("[file: docs/calls/a.md](other.md)", "`[file: docs/calls/a.md]` read", "[file: docs/calls/a.md][owner]"):
            self.ok("todo", "expect", "1.1", expect)
            self.ok("mv", "docs/calls/a.md", "docs/c.md")
            line = next(ln for ln in self.read("TODO.md").split("\n") if ln.strip().startswith("- expect:"))
            kinds = grammar.expected_kinds(line.split("- expect: ", 1)[1])
            self.assertIn(("file", "docs/c.md"), kinds, expect)
            self.ok("mv", "docs/c.md", "docs/calls/a.md")

    def test_the_goal_is_the_line_the_phase_file_reader_reads(self):  # Codex, round 13: `goal:` without a space
        pf = self.case() / "phases" / "1-calls.md"
        lines = pf.read_text(encoding="utf-8").split("\n")
        lines[1] = "goal:Deliver [file: docs/calls/a.md]"
        pf.write_text("\n".join(lines) + "\ngoal: an example in the body [file: docs/calls/a.md]\n", encoding="utf-8")
        self.ok("mv", "docs/calls/a.md", "docs/c.md")
        text = pf.read_text(encoding="utf-8")
        self.assertIn("goal:Deliver [file: docs/c.md]", text)
        self.assertIn("goal: an example in the body [file: docs/calls/a.md]", text, "the body is the writer's text")

    def test_a_closed_phase_line_is_els_drawing(self):  # Codex, round 13: the TODO line of a closed phase is its result
        from elephant import commands
        todo = ("# TODO — x\n\n- [x] 1 Calls — sheet ready [file: docs/a.md] · 2026-12-03\n- [ ] 2 Next — sent [file: docs/a.md]\n"
                "- [~] 3 Paused — held [file: docs/a.md]\n  - [ ] 2.1 step\n    - expect: [file: docs/a.md]\n    - note: [file: docs/a.md]\n")
        flags = commands._promise_line_flags(todo, "todo")
        lines = todo.split("\n")
        self.assertEqual([ln for ln, f in zip(lines, flags) if f],
                         ["- [ ] 2 Next — sent [file: docs/a.md]", "- [~] 3 Paused — held [file: docs/a.md]",
                          "    - expect: [file: docs/a.md]"])

    def test_a_path_in_other_case_names_the_file_where_case_is_ignored(self):  # Codex, round 13
        probe = self.case() / "docs" / "calls" / "A.md"
        if not probe.exists():
            self.skipTest("the file system here keeps case apart")
        self.ok("todo", "add", "1", "upper", "--expect", "[file: docs/calls/A.md]")
        self.ok("mv", "docs/calls/a.md", "docs/c.md")
        self.assertNotIn("docs/calls/A.md", self.read("TODO.md"))

    def test_case_is_asked_where_the_new_name_has_no_letters(self):  # Codex, round 14: `docs/123`
        probe = self.case() / "docs" / "calls" / "A.md"
        if not probe.exists():
            self.skipTest("the file system here keeps case apart")
        self.ok("todo", "add", "1", "upper", "--expect", "[file: docs/calls/A.md]")
        self.ok("mv", "docs/calls/a.md", "docs/123")
        self.assertNotIn("docs/calls/A.md", self.read("TODO.md"))

    def test_a_lone_backtick_is_part_of_the_name(self):  # Codex, round 14: a file named `a.md`` is another file
        (self.case() / "docs" / "calls" / "a.md`").write_text("other\n", encoding="utf-8")
        self.ok("todo", "add", "1", "tick", "--expect", "[file: docs/calls/a.md`]")
        self.ok("mv", "docs/calls/a.md", "docs/c.md")
        self.assertIn("[file: docs/calls/a.md`]", self.read("TODO.md"))

    def test_a_paused_phase_keeps_its_hold_words(self):  # Codex, round 14: el's ` — hold: …` is no goal
        from elephant import commands
        ln = "- [~] 3 Work — ship [file: docs/a.md] — hold: phase 4 Fix — moved [file: docs/a.md]"
        limit = commands._promise_line_flags(ln, "todo")[0]
        self.assertEqual(ln[:limit], "- [~] 3 Work — ship [file: docs/a.md]")

    def test_a_link_label_stays_a_label_when_its_target_moves(self):  # Codex, round 14: `new(final.md`
        self.ok("readme", "add", "context", "Link label [file: docs/calls/a.md](docs/calls/a.md)")
        self.ok("mv", "docs/calls/a.md", "docs/new(final.md")
        line = next(ln for ln in self.read("README.md").split("\n") if "Link label" in ln)
        self.assertIn("[file: docs/calls/a.md]", line, "the label was no promise before the move")

    def test_a_label_and_a_promise_of_one_path_on_one_line(self):  # Codex, round 15
        self.ok("readme", "add", "context", "Example [file: docs/calls/a.md](docs/calls/a.md) and deliver [file: docs/calls/a.md]")
        self.ok("mv", "docs/calls/a.md", "docs/c.md")
        line = next(ln for ln in self.read("README.md").split("\n") if "and deliver" in ln)
        self.assertIn("Example [file: docs/calls/a.md](", line, "the label is the writer's")
        self.assertIn("and deliver [file: docs/c.md]", line, "the promise follows")

    def test_a_path_with_a_colon_and_slashes_is_a_path(self):  # Codex, round 15: `docs/release://old.md`
        (self.case() / "docs" / "release:").mkdir(parents=True)
        (self.case() / "docs" / "release:" / "old.md").write_text("# o\nsummary: o\n", encoding="utf-8")
        self.ok("todo", "add", "1", "colon", "--expect", "[file: docs/release://old.md]")
        self.ok("mv", "docs/release:/old.md", "docs/c.md")
        self.assertNotIn("[file: docs/release://old.md]", self.read("TODO.md"))
        self.assertIn("expect: [file: docs/c.md]", self.read("TODO.md"))

    def test_a_path_in_backticks_and_its_twin_both_follow(self):  # Codex, round 16: the old backtick replace ran first
        self.ok("todo", "add", "1", "twin", "--expect", "[file: `docs/calls/a.md`] and [file: docs/calls/a.md]")
        self.ok("mv", "docs/calls/a.md", "docs/c.md")
        self.assertIn("expect: [file: `docs/c.md`] and [file: docs/c.md]", self.read("TODO.md"))

    def test_laid_one_by_one_the_second_slot_of_a_line_follows(self):  # Codex, round 16
        self.ok("todo", "add", "1", "double", "--expect", "[file: docs/calls/a.md] and [file: ./docs/calls/a.md]")
        self.ok("todo", "add", "1", "oversized", "--expect", "x" * 110 + " [file: docs/calls/a.md]")
        long = "docs/" + "n" * 40 + ".md"
        out, err = self.ok("mv", "docs/calls/a.md", long)
        self.assertIn(f"expect: [file: {long}] and [file: ./{long}]", self.read("TODO.md"))
        self.assertIn("the write door would refuse the line", out + err)

    def test_a_link_target_that_makes_a_slot_is_named(self):  # Codex, round 16: `docs/[owner].md`
        self.ok("readme", "add", "context", "Open [proof](docs/calls/a.md) and deliver [file: docs/calls/a.md]")
        out, err = self.ok("mv", "docs/calls/a.md", "docs/[owner].md")
        self.assertIn("the link rewrite changed the brackets of the line", out + err)

    def test_another_unicode_form_of_the_name(self):  # Codex, round 17: café in NFC on disk, NFD in the promise
        import unicodedata
        nfc, nfd = "docs/caf\u00e9.md", "docs/cafe\u0301.md"
        (self.case() / nfc).write_text("# c\nsummary: c\n", encoding="utf-8")
        if not (self.case() / nfd).exists():
            self.skipTest("the file system here keeps Unicode forms apart")
        self.ok("todo", "add", "1", "form", "--expect", f"[file: {nfd}]")
        self.ok("mv", nfc, "docs/new.md")
        self.assertIn("expect: [file: docs/new.md]", self.read("TODO.md"))
        self.assertNotIn(unicodedata.normalize("NFC", nfd), unicodedata.normalize("NFC", self.read("TODO.md")))

    def test_relink_says_when_it_cannot_ask_the_file_system(self):  # round 17: the old file is gone before relink
        nfc, nfd = "docs/caf\u00e9.md", "docs/cafe\u0301.md"
        (self.case() / nfc).write_text("# c\nsummary: c\n", encoding="utf-8")
        if not (self.case() / nfd).exists():
            self.skipTest("the file system here keeps Unicode forms apart")
        self.ok("todo", "add", "1", "form", "--expect", f"[file: {nfd}]")
        os.replace(self.case() / nfc, self.case() / "docs" / "new.md")
        out, err = self.ok("relink", nfc, "docs/new.md")
        self.assertIn("el cannot ask the file system here", out + err)

    def test_a_path_the_file_system_walks_otherwise(self):  # Codex, round 18: `ghost/..` exists in the project only
        root = Path(self.tmp.name)
        (root / "docs" / "ghost").mkdir(parents=True)
        (root / "docs" / "old.md").write_text("# project\n", encoding="utf-8")
        (self.case() / "docs" / "old.md").write_text("# case\nsummary: c\n", encoding="utf-8")
        self.ok("todo", "add", "1", "ghost", "--expect", "[file: docs/ghost/../old.md]")
        self.ok("mv", "docs/old.md", "docs/new.md")
        self.assertIn("[file: docs/ghost/../old.md]", self.read("TODO.md"), "it named the project's file, not the moved one")

    def test_relink_warns_only_for_the_files_promise_in_reading_order(self):  # Codex, round 18
        root = Path(self.tmp.name)
        (root / "docs").mkdir()
        (root / "docs" / "old.md").write_text("# project\n", encoding="utf-8")
        (self.case() / "docs" / "old.md").write_text("# case\nsummary: c\n", encoding="utf-8")
        self.ok("readme", "add", "context", "Open [proof](../../docs/old.md) then deliver [file: docs/old.md]")
        os.replace(root / "docs" / "old.md", root / "docs" / "[owner].md")
        out, err = self.ok("relink", str(root / "docs" / "old.md"), str(root / "docs" / "[owner].md"))
        self.assertNotIn("[file: docs/old.md] stays as written", out + err, "the promise reads the case's file")

    def test_relink_leaves_a_promise_that_reads_a_file_there(self):  # Codex, round 19: `ghost/..` of the project
        root = Path(self.tmp.name)
        (root / "docs" / "ghost").mkdir(parents=True)
        (root / "docs" / "old.md").write_text("# project\n", encoding="utf-8")
        (self.case() / "docs" / "old.md").write_text("# case\nsummary: c\n", encoding="utf-8")
        self.ok("todo", "add", "1", "ghost", "--expect", "[file: docs/ghost/../old.md]")
        os.replace(self.case() / "docs" / "old.md", self.case() / "docs" / "new.md")
        self.ok("relink", "docs/old.md", "docs/new.md")
        self.assertIn("[file: docs/ghost/../old.md]", self.read("TODO.md"))

    def test_a_document_in_phases_is_no_phase_file(self):  # Codex, round 19: `phases/example.md`
        ex = self.case() / "phases" / "example.md"
        ex.write_text("an example\ngoal: deliver [file: docs/calls/a.md]\n", encoding="utf-8")
        out, _ = self.ok("mv", "docs/calls/a.md", "docs/c.md")
        self.assertIn("[file: docs/calls/a.md]", ex.read_text(encoding="utf-8"))
        self.assertNotIn("phases/example.md", out)

    def test_a_file_that_is_not_utf8_keeps_its_bytes(self):  # Codex, round 20: a byte FF was dropped on rewrite
        ex = self.case() / "phases" / "example.md"  # Codex's fixture
        raw = b"# Phase 9 \xe2\x80\x94 Example\ngoal: Example [file: docs/calls/a.md]\nresult:\n\xff\n"
        ex.write_bytes(raw)
        out, err = self.ok("mv", "docs/calls/a.md", "docs/c.md")
        self.assertEqual(ex.read_bytes(), raw)
        self.assertIn("is not UTF-8 text", out + err)
        os.replace(self.case() / "docs" / "c.md", self.case() / "docs" / "d.md")  # and by relink, as Codex ran it
        self.ok("relink", "docs/c.md", "docs/d.md")
        self.assertEqual(ex.read_bytes(), raw)

    def test_a_promise_a_link_rewrite_hides_is_named(self):  # Codex, round 20: a backtick in the new target opens a span
        self.ok("readme", "add", "context", "Open [proof](docs/calls/a.md) and deliver [file: docs/calls/a.md] for `literal`")
        out, err = self.ok("mv", "docs/calls/a.md", "docs/new`.md")
        self.assertIn("[file: docs/calls/a.md] stays as written", out + err)

    def test_relink_leaves_a_path_the_os_cannot_walk(self):  # Codex, round 21: `docs/none/..` named nothing
        self.ok("todo", "add", "1", "none", "--expect", "[file: docs/none/../calls/a.md]")
        os.replace(self.case() / "docs" / "calls" / "a.md", self.case() / "docs" / "new.md")
        self.ok("relink", "docs/calls/a.md", "docs/new.md")
        todo = self.read("TODO.md")
        self.assertIn("[file: docs/none/../calls/a.md]", todo)
        self.assertIn("expect: done [file: docs/new.md]", todo)

    def test_a_phase_file_keeps_its_line_endings(self):  # Codex, round 21: CRLF became LF
        pf = self.case() / "phases" / "1-calls.md"
        text = pf.read_text(encoding="utf-8").replace("\n", "\r\n")
        pf.write_bytes(text.encode("utf-8"))
        self.ok("mv", "docs/calls/a.md", "docs/c.md")
        raw = pf.read_bytes()
        self.assertEqual(raw.count(b"\r\n"), text.count("\r\n"))
        self.assertIn(b"[file: docs/c.md]", raw)

    def test_a_phase_file_with_lone_cr_ends(self):  # Codex, round 22: `\r` ends — the reader still sees line 2
        pf = self.case() / "phases" / "1-calls.md"
        text = pf.read_text(encoding="utf-8").replace("\n", "\r")
        pf.write_bytes(text.encode("utf-8"))
        self.ok("mv", "docs/calls/a.md", "docs/c.md")
        raw = pf.read_bytes()
        self.assertIn(b"goal: the sheet ready [file: docs/c.md]\r", raw)
        self.assertNotIn(b"\n", raw)

    def test_relink_follows_a_link_left_dead(self):  # Codex, round 22: docs/alias.md -> calls/a.md
        (self.case() / "docs" / "old.pdf").write_bytes(b"pdf")
        os.symlink("old.pdf", self.case() / "docs" / "alias.pdf")
        self.ok("todo", "add", "1", "alias", "--expect", "[file: docs/alias.pdf]")
        os.replace(self.case() / "docs" / "old.pdf", self.case() / "docs" / "new.pdf")
        self.ok("relink", "docs/old.pdf", "docs/new.pdf")
        self.assertNotIn("[file: docs/alias.pdf]", self.read("TODO.md"))

    def test_a_phase_file_spelled_md_in_capitals(self):  # Codex, round 23: `1-calls.MD`, read by `_phase_file`
        pf = self.case() / "phases" / "1-calls.md"
        upper = pf.with_name("1-calls.MD")
        os.replace(pf, upper)
        if not pf.exists():
            self.skipTest("the file system here keeps case apart: el would not read 1-calls.MD as the phase file")
        self.ok("mv", "docs/calls/a.md", "docs/c.md")
        self.assertIn("goal: the sheet ready [file: docs/c.md]", upper.read_text(encoding="utf-8"))

    def test_relink_after_the_folder_went_with_the_file(self):  # Codex, round 25: docs/calls emptied and removed
        os.replace(self.case() / "docs" / "calls" / "a.md", self.case() / "docs" / "new.md")
        (self.case() / "docs" / "calls").rmdir()
        self.ok("relink", "docs/calls/a.md", "docs/new.md")
        self.assertIn("expect: done [file: docs/new.md]", self.read("TODO.md"))

    def test_relink_with_a_twin_in_the_project(self):  # Codex, round 25: the case's file moved, the project has one too
        root = Path(self.tmp.name)
        (root / "docs" / "calls").mkdir(parents=True)
        (root / "docs" / "calls" / "a.md").write_text("# project twin\n", encoding="utf-8")
        os.replace(self.case() / "docs" / "calls" / "a.md", self.case() / "docs" / "new.md")
        self.ok("relink", str(self.case() / "docs" / "calls" / "a.md"), str(self.case() / "docs" / "new.md"))
        self.assertIn("expect: done [file: docs/new.md]", self.read("TODO.md"), "the case reading named the moved file")

    def test_relink_says_when_a_path_reads_through_a_folder_gone(self):  # Codex, round 26: docs moved whole
        self.ok("todo", "add", "1", "through", "--expect", "[file: docs/calls/../calls/a.md] and [file: docs/calls/a.md]")
        os.replace(self.case() / "docs", self.case() / "arch")
        out, err = self.ok("relink", "docs/calls/a.md", "arch/calls/a.md")
        self.assertIn("it reads through a folder that is not there now", out + err)

    def test_a_gone_folder_path_in_other_case_is_named_too(self):  # Codex, round 27: `../A.md` beside `../a.md`
        probe = self.case() / "docs" / "calls" / "A.md"
        if not probe.exists():
            self.skipTest("the file system here keeps case apart")
        self.ok("todo", "add", "1", "through", "--expect", "[file: docs/calls/../calls/A.md]")
        os.replace(self.case() / "docs", self.case() / "arch")
        out, err = self.ok("relink", "docs/calls/a.md", "arch/calls/a.md")
        self.assertIn("[file: docs/calls/../calls/A.md] stays as written", out + err)

    def test_a_path_through_a_linked_folder_gone(self):  # Codex, round 28: `docs/bridge/../a.md`, bridge -> calls/x
        (self.case() / "docs" / "calls" / "x").mkdir()
        os.symlink("calls/x", self.case() / "docs" / "bridge")
        self.ok("todo", "add", "1", "bridge", "--expect", "[file: docs/bridge/../a.md]")
        os.replace(self.case() / "docs", self.case() / "arch")
        out, err = self.ok("relink", "docs/calls/a.md", "arch/calls/a.md")
        self.assertIn("[file: docs/bridge/../a.md] stays as written", out + err)

    def test_the_brackets_warning_reads_as_the_rewrite_reads(self):  # Codex, round 29: one reader for both doors
        (self.case() / "docs" / "calls" / "x").mkdir()
        os.symlink("calls/x", self.case() / "docs" / "bridge")
        self.ok("readme", "add", "context", "Open [proof](docs/calls/a.md) and keep [file: docs/bridge/../a.md]")
        os.replace(self.case() / "docs", self.case() / "arch")
        os.replace(self.case() / "arch" / "calls" / "a.md", self.case() / "arch" / "calls" / "[owner].md")
        out, err = self.ok("relink", "docs/calls/a.md", "arch/calls/[owner].md")
        self.assertIn("[file: docs/bridge/../a.md] stays as written", out + err)

    def test_a_plain_path_through_a_linked_folder_gone(self):  # Codex, round 30: `docs/bridge/a.md`, bridge -> calls
        os.symlink("calls", self.case() / "docs" / "bridge")
        self.ok("todo", "add", "1", "bridge", "--expect", "[file: docs/bridge/a.md]")
        os.replace(self.case() / "docs", self.case() / "arch")
        os.replace(self.case() / "arch" / "calls" / "a.md", self.case() / "arch" / "calls" / "new.md")
        out, err = self.ok("relink", "docs/calls/a.md", "arch/calls/new.md")
        self.assertIn("[file: docs/bridge/a.md] stays as written", out + err)
        self.assertIn("expect: done [file: arch/calls/new.md]", self.read("TODO.md"), "the plain old path follows")

    def test_a_link_file_that_went_with_its_folder(self):  # Codex, round 31: docs/calls/alias.md -> a.md
        (self.case() / "docs" / "calls" / "old.pdf").write_bytes(b"pdf")
        os.symlink("old.pdf", self.case() / "docs" / "calls" / "alias.pdf")
        self.ok("todo", "add", "1", "alias", "--expect", "[file: docs/calls/alias.pdf]")
        os.replace(self.case() / "docs", self.case() / "arch")
        os.replace(self.case() / "arch" / "calls" / "old.pdf", self.case() / "arch" / "calls" / "new.pdf")
        out, err = self.ok("relink", "docs/calls/old.pdf", "arch/calls/new.pdf")
        self.assertIn("[file: docs/calls/alias.pdf] stays as written", out + err)

    def test_dot_slash_is_read_from_the_case(self):  # Codex, round 32: `.//abs/path` joins to the case, not `/abs`
        absolute = str(self.case() / "docs" / "calls" / "a.md")
        other = self.case() / absolute.lstrip("/")
        other.parent.mkdir(parents=True)
        other.write_text("# other\nsummary: other\n", encoding="utf-8")
        self.ok("todo", "add", "1", "other", "--expect", f"[file: ./{absolute}]")
        self.ok("todo", "add", "1", "dotted", "--expect", "[file: .//docs/calls/a.md]")
        self.ok("mv", "docs/calls/a.md", "docs/c.md")
        todo = self.read("TODO.md")
        self.assertIn(f"[file: ./{absolute}]", todo, "it named the case's other file")
        self.assertIn("[file: ./docs/c.md]", todo, "`.//docs/…` named the moved file")

    def test_moving_a_link_leaves_the_promises_of_its_target(self):  # Codex, round 33
        (self.case() / "docs" / "target.pdf").write_bytes(b"docs")
        (self.case() / "archive").mkdir()
        (self.case() / "archive" / "target.pdf").write_bytes(b"archive")
        os.symlink("target.pdf", self.case() / "docs" / "alias.pdf")
        self.ok("todo", "add", "1", "target", "--expect", "[file: docs/target.pdf]")
        self.ok("todo", "add", "1", "alias", "--expect", "[file: docs/alias.pdf]")
        self.ok("mv", "docs/alias.pdf", "archive/alias.pdf")
        todo = self.read("TODO.md")
        self.assertIn("[file: docs/target.pdf]", todo, "its file is still there")
        self.assertIn("[file: archive/alias.pdf]", todo, "the moved link's own promise follows it")

    def test_renaming_a_link_leaves_its_targets_promises(self):  # Codex, round 34: `docs/alias.pdf` -> renamed
        (self.case() / "docs" / "target.pdf").write_bytes(b"t")
        os.symlink("target.pdf", self.case() / "docs" / "alias.pdf")
        self.ok("todo", "add", "1", "target", "--expect", "[file: docs/target.pdf]")
        self.ok("mv", "docs/alias.pdf", "docs/renamed.pdf")
        self.assertIn("[file: docs/target.pdf]", self.read("TODO.md"))

    def test_a_twin_in_the_project_does_not_take_the_moved_files_promise(self):  # Codex, round 34
        root = Path(self.tmp.name)
        (root / "docs" / "calls").mkdir(parents=True)
        (root / "docs" / "calls" / "a.md").write_text("# project twin\n", encoding="utf-8")
        self.ok("mv", "docs/calls/a.md", "docs/c.md")
        self.assertIn("expect: done [file: docs/c.md]", self.read("TODO.md"))

    def test_a_link_to_the_moved_file_follows_it(self):  # a promise through a link to the file: dead after, so moved
        (self.case() / "docs" / "real.pdf").write_bytes(b"r")
        os.symlink("real.pdf", self.case() / "docs" / "via.pdf")
        self.ok("todo", "add", "1", "via", "--expect", "[file: docs/via.pdf]")
        self.ok("mv", "docs/real.pdf", "docs/moved.pdf")
        self.assertIn("[file: docs/moved.pdf]", self.read("TODO.md"))

    def test_a_hard_link_is_another_entry(self):  # Codex, round 35: `docs/hard.pdf` and `docs/target.pdf`, one inode
        (self.case() / "docs" / "target.pdf").write_bytes(b"t")
        os.link(self.case() / "docs" / "target.pdf", self.case() / "docs" / "hard.pdf")
        self.ok("todo", "add", "1", "target", "--expect", "[file: docs/target.pdf]")
        self.ok("todo", "add", "1", "hard", "--expect", "[file: docs/hard.pdf]")
        self.ok("mv", "docs/hard.pdf", "docs/renamed.pdf")
        todo = self.read("TODO.md")
        self.assertIn("[file: docs/target.pdf]", todo)
        self.assertIn("[file: docs/renamed.pdf]", todo)

    def test_a_link_left_dead_is_not_read_through_to_a_twin(self):  # Codex, round 36
        root = Path(self.tmp.name)
        (root / "docs").mkdir()
        (root / "docs" / "alias.pdf").write_bytes(b"project twin")
        (self.case() / "docs" / "target.pdf").write_bytes(b"t")
        os.symlink("target.pdf", self.case() / "docs" / "alias.pdf")
        self.ok("todo", "add", "1", "alias", "--expect", "[file: docs/alias.pdf]")
        self.ok("mv", "docs/target.pdf", "docs/new.pdf")
        self.assertIn("[file: docs/new.pdf]", self.read("TODO.md"))

    def test_a_link_rewrite_warning_names_only_the_moved_files_promise(self):  # Codex, round 17
        (self.case() / "docs" / "other.md").write_text("# o\nsummary: o\n", encoding="utf-8")
        self.ok("readme", "add", "context", "Open [proof](docs/calls/a.md) and keep [file: docs/other.md]")
        out, err = self.ok("mv", "docs/calls/a.md", "docs/[owner].md")
        self.assertNotIn("[file: docs/other.md] stays as written", out + err)

    def test_a_context_heading_as_the_readme_reader_reads_it(self):  # Codex, round 24: `##  Context`
        from elephant import commands
        text = "# x\n\n##  Context\nDeliver [file: docs/a.md]\n- rule: two hands\n\n## State\n- next: [file: docs/a.md]\n"
        flags = commands._promise_line_flags(text, "readme")
        lines = text.split("\n")
        self.assertEqual([ln for ln, f in zip(lines, flags) if f is not None], ["Deliver [file: docs/a.md]", ""])

    def test_two_slots_side_by_side_are_two_promises(self):  # Codex, round 12: `[file: a][owner]` is no reference link
        self.ok("todo", "expect", "1.1", "[file: docs/calls/a.md][owner]")
        self.ok("mv", "docs/calls/a.md", "docs/c.md")
        self.assertIn("expect: [file: docs/c.md][owner]", self.read("TODO.md"))

    def test_a_promise_in_a_code_span_is_an_example(self):
        self.ok("todo", "add", "1", "explain the form", "--note", "write it as `[file: docs/calls/a.md]`")
        self.ok("mv", "docs/calls/a.md", "docs/x.md")
        self.assertIn("`[file: docs/calls/a.md]`", self.read("TODO.md"))


class ShiftedNumbersSaid(Base):
    def setUp(self):
        super().setUp()
        self.ok("phase", "open", "2", "Parser", "--goal", "the parser")

    def test_the_reports_acceptance(self):  # five adds, the first refused by length
        code, _, _ = run("todo", "add", "2", "parser: split the input in chunks " * 5)
        self.assertEqual(code, 3)
        outs = [self.ok("todo", "add", "2", f"step {c}")[0] for c in "bcde"]
        self.assertIn("2.1 is the number the add el refused", outs[0])
        self.assertIn("runs one lower from here", outs[0])
        for o in outs[1:]:
            self.assertNotIn("the add el refused", o, "said once: a number is given once")

    def test_the_general_list_says_it_too(self):  # Codex, round 1: L1 taken after a refused later add, unsaid
        code, _, _ = run("todo", "add", "later", "word " * 25)
        self.assertEqual(code, 3)
        out, _ = self.ok("todo", "add", "later", "First deferred item")
        self.assertIn("L1 is the number the add el refused", out)
        out, _ = self.ok("todo", "add", "later", "Second deferred item")
        self.assertNotIn("the add el refused", out)

    def test_no_refusal_no_line(self):
        out, _ = self.ok("todo", "add", "2", "step a")
        self.assertNotIn("the add el refused", out)

    def test_a_sub_item_says_it_too(self):
        self.ok("todo", "add", "2", "a question")
        code, _, _ = run("todo", "add", "2.1", "probe " * 30)
        self.assertEqual(code, 3)
        out, _ = self.ok("todo", "add", "2.1", "a short probe")
        self.assertIn("2.1.1 is the number the add el refused", out)


class AwaitingIsNotOver(Base):
    def setUp(self):
        super().setUp()
        self.ok("readme", "add", "context", TWO_HANDS)
        self.ok("phase", "open", "2", "Parser", "--goal", "the parser")
        self.ok("phase", "agree", "2", "the owner agreed")
        for c in "ab":
            self.ok("todo", "add", "2", f"step {c}")
            self.ok("todo", "done", f"2.{'ab'.index(c) + 1}", "run:probe → ok", "built")
        self.ok("readme", "set", "next", "accept 2.1–2.2 with a fresh session")

    def test_the_reports_acceptance(self):
        out, _ = self.ok("order")
        self.assertNotIn("next: names", out)
        os.environ["EL_SESSION"] = "accept12"
        self.ok("todo", "accept", "2.1-2.2", "--by", "codex", "--run", "probe → ok", "--run", "probe → ok", "re-ran")
        out, _ = self.ok("order")
        self.assertIn("next: names 2.1-2.2 — over (accepted, or its phase closed)", out)


class AwaitingSubItem(Base):  # Codex, round 1: [x] 1.1 over a [/] 1.1.1 was called behind you
    def test_an_item_is_over_with_its_sub_items(self):
        self.ok("readme", "add", "context", TWO_HANDS)
        self.ok("phase", "open", "1", "Work", "--goal", "w")
        self.ok("todo", "add", "1", "the question")
        self.ok("todo", "add", "1.1", "a probe")
        self.ok("todo", "done", "1.1.1", "run:probe → ok", "probed")
        self.ok("todo", "done", "1.1", "run:answer → ok", "answered")
        os.environ["EL_SESSION"] = "accept12"
        self.ok("todo", "accept", "1.1", "--by", "codex", "--run", "answer → ok", "re-ran")
        for line in ("Accept 1.1 and 1.1.1", "Accept 1.1"):
            self.ok("readme", "set", "next", line)
            out, _ = self.ok("order")
            self.assertNotIn("next: names", out, line)
        self.ok("todo", "accept", "1.1.1", "--by", "codex", "--run", "probe → ok", "re-ran")
        out, _ = self.ok("order")
        self.assertIn("next: names 1.1 — over", out)


class SubItemsInNext(Base):  # Codex, round 2: a range of sub-items, one named alone, a version in the words
    def setUp(self):
        super().setUp()
        self.ok("readme", "add", "context", TWO_HANDS)
        self.ok("phase", "open", "1", "Work", "--goal", "w")
        self.ok("todo", "add", "1", "the question")
        for k in range(3):
            self.ok("todo", "add", "1.1", f"probe {k + 1}")
            self.ok("todo", "done", f"1.1.{k + 1}", "run:probe → ok", "probed")
        self.ok("todo", "add", "1", "the other")
        self.ok("todo", "done", "1.2", "run:other → ok", "done")
        os.environ["EL_SESSION"] = "accept12"
        for r in ("1.1.1", "1.1.3", "1.2"):
            self.ok("todo", "accept", r, "--by", "codex", "--run", f"{'other' if r == '1.2' else 'probe'} → ok", "re-ran")

    def stale(self, line):
        self.ok("readme", "set", "next", line)
        return "next: names" in self.ok("order")[0]

    def test_a_range_with_one_waiting_stands(self):
        self.assertFalse(self.stale("Review 1.2 and 1.1.1–1.1.3"))

    def test_a_sub_item_never_calls_the_line_behind(self):  # Codex, round 4: «Ship v1.1.1» is a version, written the same
        self.assertFalse(self.stale("Review 1.1.1"), "a sub-item holds the line; it never calls it over")
        self.assertFalse(self.stale("Ship v1.1.1"))

    def test_leading_zeros_name_the_same_item(self):  # Codex, round 5: `1.1.1–01.01.2`
        self.assertFalse(self.stale("Review 1.2 and 1.1.1–01.01.2"))

    def test_a_range_of_versions_judges_nothing(self):  # Codex, round 4: «1.78.0–1.79.0» suppressed the notice for 1.2
        self.assertTrue(self.stale("Review 1.2 for versions 1.78.0–1.79.0"))

    def test_a_version_in_the_words_judges_nothing(self):
        self.assertTrue(self.stale("Review 1.2 for version 1.78.0"))

    def test_a_version_under_a_closed_phase_is_no_step(self):  # Codex, round 3: «1.78.0 — over»
        self.ok("todo", "accept", "1.1.2", "--by", "codex", "--run", "probe → ok", "re-ran")
        os.environ["EL_SESSION"] = "doer1028"
        self.ok("todo", "done", "1.1", "run:answer → ok", "answered")
        os.environ["EL_SESSION"] = "accept12"
        self.ok("todo", "accept", "1.1", "--by", "codex", "--run", "answer → ok", "re-ran")
        self.ok("phase", "close", "1", "done", "--reflect", "r", "--align", "a")
        self.assertFalse(self.stale("Ship version 1.78.0"))


class PlaceholderIsNoArtifact(Base):
    def setUp(self):
        super().setUp()
        os.environ["EL_HINTS"] = "1"
        self.ok("phase", "open", "1", "Receipts", "--goal", "receipts kept")
        (self.case() / "evidence").mkdir()
        for c in "ab":
            (self.case() / "evidence" / f"{c}.pdf").write_bytes(c.encode())

    def test_the_reports_acceptance(self):
        self.ok("todo", "add", "1", "receipt one", "--expect", "[file: evidence/…]")
        out, _ = self.ok("todo", "add", "1", "receipt two", "--expect", "[file: evidence/…]")
        self.assertNotIn("one artifact", out)
        for k in ("1", "2"):
            out, _ = self.ok("todo", "done", f"1.{k}", "owner", f"file:evidence/{'ab'[int(k) - 1]}.pdf", "paid")
            self.assertNotIn("one artifact", out)

    def test_a_real_path_shared_is_still_named(self):
        self.ok("todo", "add", "1", "receipt one", "--expect", "[file: evidence/a.pdf]")
        out, _ = self.ok("todo", "add", "1", "receipt again", "--expect", "[file: evidence/a.pdf]")
        self.assertIn("one artifact", out)

    def test_names_and_descriptions(self):  # Codex, round 1: a...b.pdf and a URL ending in / are names, words are not
        for i, (slot, named) in enumerate((("[file: evidence/a...b.pdf]", True), ("[ref: https://example.test/record/]", True),
                                           ("[file: the photo of the parcel]", False))):
            self.ok("todo", "add", "1", f"first {i}", "--expect", slot)
            out, _ = self.ok("todo", "add", "1", f"second {i}", "--expect", slot)
            self.assertEqual("one artifact" in out, named, slot)

    def test_any_extension_names_a_file(self):  # Codex, round 2: site.webmanifest
        self.ok("todo", "add", "1", "first", "--expect", "[file: site.webmanifest]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", "[file: ./site.webmanifest]")
        self.assertIn("one artifact", out)

    def test_an_extension_of_any_letters(self):  # Codex, round 3: report.c++
        self.ok("todo", "add", "1", "first", "--expect", "[file: report.c++]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", "[file: report.c++]")
        self.assertIn("one artifact", out)

    def test_an_extension_after_any_character(self):  # Codex, round 4: report-.c++
        self.ok("todo", "add", "1", "first", "--expect", "[file: report-.c++]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", "[file: report-.c++]")
        self.assertIn("one artifact", out)

    def test_a_file_that_is_there_names_itself(self):  # Codex, round 5: Makefile, .env
        for name in ("Makefile", ".env"):
            (self.case() / name).write_text("x\n", encoding="utf-8")
            self.ok("todo", "add", "1", f"first {name}", "--expect", f"[file: {name}]")
            out, _ = self.ok("todo", "add", "1", f"second {name}", "--expect", f"[file: {name}]")
            self.assertIn("one artifact", out, name)

    def test_a_file_that_is_there_wins_over_the_look_of_a_placeholder(self):  # Codex, round 6: proof…final.pdf
        (self.case() / "proof…final.pdf").write_bytes(b"x")
        self.ok("todo", "add", "1", "first", "--expect", "[file: proof…final.pdf]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", "[file: proof…final.pdf]")
        self.assertIn("one artifact", out)

    def test_an_ellipsis_inside_a_name_is_a_character(self):  # Codex, round 8: `proof…final` in a URL
        self.ok("todo", "add", "1", "first", "--expect", "[ref: https://example.invalid/proof…final]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", "[ref: https://example.invalid/proof…final]")
        self.assertIn("one artifact", out)

    def test_an_ellipsis_opening_a_segment_is_a_name(self):  # Codex, round 9: `/…final`
        self.ok("todo", "add", "1", "first", "--expect", "[ref: https://example.invalid/…final]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", "[ref: https://example.invalid/…final]")
        self.assertIn("one artifact", out)

    def test_a_url_placeholder_lives_in_its_path(self):  # Codex, round 10
        for i, (ref, named) in enumerate((("https://example.invalid/…?download=1", False),
                                         ("https://example.invalid/report?label=a/…/b", True))):
            self.ok("todo", "add", "1", f"first {i}", "--expect", f"[ref: {ref}]")
            out, _ = self.ok("todo", "add", "1", f"second {i}", "--expect", f"[ref: {ref}]")
            self.assertEqual("one artifact" in out, named, ref)

    def test_a_url_urllib_cannot_read_refuses_nothing(self):  # Codex, round 11: ValueError rolled the write back
        self.ok("todo", "add", "1", "first", "--expect", "[owner]")
        for ref in ("http://[::1]/report", "https://example.invalid／report"):
            self.ok("todo", "expect", "1.1", f"[ref: {ref}]")
            self.ok("todo", "add", "1", f"dup {len(ref)}", "--expect", f"[ref: {ref}]")

    def test_a_stray_backtick_is_part_of_the_name(self):  # Codex, round 12: `REQ-100`` is not REQ-100
        self.ok("todo", "add", "1", "first", "--expect", "[ref: REQ-100]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", "[ref: REQ-100`]")
        self.assertNotIn("one artifact", out)

    def test_a_url_urllib_refuses_keeps_its_query_out(self):  # Codex, round 12: a fullwidth slash, `…` in the query
        ref = "https://example.invalid／report?label=a/…/b"
        self.ok("todo", "add", "1", "first", "--expect", f"[ref: {ref}]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", f"[ref: {ref}]")
        self.assertIn("one artifact", out)

    def test_a_question_mark_in_a_file_path_is_a_glob(self):  # Codex, round 13: `receipt-?.pdf`
        self.ok("todo", "add", "1", "first", "--expect", "[file: evidence/receipt-?.pdf]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", "[file: ./evidence/receipt-?.pdf]")
        self.assertNotIn("one artifact", out)

    def test_a_url_host_carries_no_case(self):  # Codex, round 13
        self.ok("todo", "add", "1", "first", "--expect", "[ref: https://Example.Invalid/report]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", "[ref: https://example.invalid/report]")
        self.assertIn("one artifact", out)

    def test_an_empty_query_or_fragment_is_another_ref(self):  # Codex, round 14 (RFC 3986 §6.2.3)
        self.ok("todo", "add", "1", "first", "--expect", "[ref: https://example.invalid/report]")
        for tail in ("#", "?"):
            out, _ = self.ok("todo", "add", "1", f"second {tail}", "--expect", f"[ref: https://example.invalid/report{tail}]")
            self.assertNotIn("one artifact", out, tail)

    def test_an_ellipsis_ending_a_url_segment_is_a_name(self):  # Codex, round 14: `report…`
        self.ok("todo", "add", "1", "first", "--expect", "[ref: https://example.invalid/report…]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", "[ref: https://example.invalid/report…]")
        self.assertIn("one artifact", out)

    def test_a_refs_backticks_are_its_value(self):  # Codex, round 15
        self.ok("todo", "add", "1", "first", "--expect", "[ref: REQ-100]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", "[ref: `REQ-100`]")
        self.assertNotIn("one artifact", out)

    def test_a_scheme_without_a_host_carries_no_case(self):  # Codex, round 15: MAILTO: is mailto:
        self.ok("todo", "add", "1", "first", "--expect", "[ref: mailto:alice@example.invalid]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", "[ref: MAILTO:alice@example.invalid]")
        self.assertIn("one artifact", out)
        self.ok("todo", "add", "1", "third", "--expect", "[ref: CUSTOM:artifact]")  # any scheme (RFC 3986 §3.1; round 19)
        out, _ = self.ok("todo", "add", "1", "fourth", "--expect", "[ref: custom:artifact]")
        self.assertIn("one artifact", out)
        self.ok("todo", "add", "1", "fifth", "--expect", "[ref: custom:/report?label=<draft>]")
        out, _ = self.ok("todo", "add", "1", "sixth", "--expect", "[ref: custom:/report?label=<draft>]")
        self.assertIn("one artifact", out, "<…> in a query holds no place")

    def test_a_file_scheme_and_a_ref_of_words(self):  # Codex, round 16
        self.ok("todo", "add", "1", "first", "--expect", "[ref: file:/tmp/report.pdf]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", "[ref: FILE:/tmp/report.pdf]")
        self.assertIn("one artifact", out)
        self.ok("todo", "add", "1", "third", "--expect", "[ref: RFC 3986 §3.1]")
        out, _ = self.ok("todo", "add", "1", "fourth", "--expect", "[ref: RFC 3986 §3.1]")
        self.assertIn("one artifact", out)

    def test_a_file_named_with_backticks_is_another_file(self):  # Codex, round 17
        (self.case() / "`report.pdf`").write_bytes(b"a")
        (self.case() / "report.pdf").write_bytes(b"b")
        self.ok("todo", "add", "1", "first", "--expect", "[owner]")
        self.ok("todo", "done", "1.1", "file:`report.pdf`", "read the literal file")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", "[file: report.pdf]")
        self.assertNotIn("one artifact", out)

    def test_an_ellipsis_written_onto_a_word_is_a_name(self):  # Codex, round 17: `report…` vs `JIRA-…`
        self.ok("todo", "add", "1", "first", "--expect", "[ref: file:/tmp/report…]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", "[ref: FILE:/tmp/report…]")
        self.assertIn("one artifact", out)
        self.ok("todo", "add", "1", "third", "--expect", "[ref: JIRA-…]")
        out, _ = self.ok("todo", "add", "1", "fourth", "--expect", "[ref: JIRA-…]")
        self.assertNotIn("one artifact", out)

    def test_a_ref_with_a_scheme_reads_as_a_uri(self):  # Codex, round 18: `custom:/…`
        for i, (ref, named) in enumerate((("custom:/report?label=a/…/b", True), ("custom:/…?download=1", False))):
            self.ok("todo", "add", "1", f"first {i}", "--expect", f"[ref: {ref}]")
            out, _ = self.ok("todo", "add", "1", f"second {i}", "--expect", f"[ref: {ref}]")
            self.assertEqual("one artifact" in out, named, ref)

    def test_percent_hex_digits_carry_no_case(self):  # Codex, round 20 (RFC 3986 §2.1)
        self.ok("todo", "add", "1", "first", "--expect", "[ref: https://example.invalid/report%2Ftoday]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", "[ref: https://example.invalid/report%2ftoday]")
        self.assertIn("one artifact", out)

    def test_a_file_uri_of_a_file_there_names_it(self):  # Codex, round 21: `docs/.../report.pdf`
        d = self.case() / "docs" / "..." 
        d.mkdir(parents=True)
        (d / "report.pdf").write_bytes(b"x")
        uri = (d / "report.pdf").as_uri()
        self.ok("todo", "add", "1", "first", "--expect", f"[ref: {uri}]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", f"[ref: {uri}]")
        self.assertIn("one artifact", out)

    def test_an_unreserved_percent_encoding_is_the_character(self):  # RFC 3986 §6.2.2.2: %7E is ~
        self.ok("todo", "add", "1", "first", "--expect", "[ref: https://example.invalid/~report.pdf]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", "[ref: https://example.invalid/%7Ereport.pdf]")
        self.assertIn("one artifact", out)

    def test_an_encoded_placeholder_is_a_placeholder(self):  # Codex, round 22: `%2E%2E%2E` is `...`
        self.ok("todo", "add", "1", "first", "--expect", "[ref: https://example.invalid/.../report.pdf]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", "[ref: https://example.invalid/%2E%2E%2E/report.pdf]")
        self.assertNotIn("one artifact", out)

    def test_an_encoded_slash_makes_no_segment(self):  # Codex, round 23: `report%2F...%2F2026.pdf` is one segment
        ref = "https://example.invalid/report%2F...%2F2026.pdf"
        self.ok("todo", "add", "1", "first", "--expect", f"[ref: {ref}]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", f"[ref: {ref}]")
        self.assertIn("one artifact", out)

    def test_encoded_angle_brackets_are_a_names(self):  # Codex, round 24: `Final%3Creview%3E.pdf`
        ref = "https://example.invalid/reports/Final%3Creview%3E.pdf"
        self.ok("todo", "add", "1", "first", "--expect", f"[ref: {ref}]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", f"[ref: {ref}]")
        self.assertIn("one artifact", out)

    def test_a_hash_carries_no_case(self):  # Codex, round 25: one commit in lower and upper case
        h = "0123456789abcdef0123456789abcdef01234567"
        self.ok("todo", "add", "1", "first", "--expect", f"[ref: {h}]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", f"[ref: {h.upper()}]")
        self.assertIn("one artifact", out)

    def test_a_message_id_is_a_ref(self):  # Codex, round 26: `<id@host>` (RFC 5322 §3.6.4)
        self.ok("todo", "add", "1", "first", "--expect", "[ref: <batch71.20261204@example.invalid>]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", "[ref: <batch71.20261204@example.invalid>]")
        self.assertIn("one artifact", out)

    def test_one_file_by_two_spellings_is_one_artifact(self):  # Codex, round 26: the file system's name for the file
        (self.case() / "evidence").mkdir(exist_ok=True)
        (self.case() / "evidence" / "Report.pdf").write_bytes(b"x")
        os.link(self.case() / "evidence" / "Report.pdf", self.case() / "evidence" / "copy.pdf")
        self.ok("todo", "add", "1", "first", "--expect", "[file: evidence/Report.pdf]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", "[file: evidence/copy.pdf]")
        self.assertIn("[file: evidence/copy.pdf] is also the artifact", out, "shown in the item's own words")

    def test_a_file_uri_of_another_host_and_a_typed_key(self):  # Codex, round 27
        (self.case() / "evidence").mkdir(exist_ok=True)
        f = self.case() / "evidence" / "old.pdf"
        f.write_bytes(b"x")
        local = f.as_uri()
        remote = "file://remote.example.invalid" + local[len("file://"):]
        self.ok("todo", "add", "1", "first", "--expect", f"[ref: {local}]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", f"[ref: {remote}]")
        self.assertNotIn("one artifact", out, "a file of another host")
        st = os.stat(f)
        out, _ = self.ok("todo", "add", "1", "third", "--expect", f"[ref: inode:{st.st_dev}:{st.st_ino}]")
        self.assertNotIn("one artifact", out, "words cannot spell the file system's key")

    def test_an_invalid_percent_encoding_names_no_local_file(self):  # Codex, round 28: `%FF` is not `�`
        (self.case() / "evidence").mkdir(exist_ok=True)
        f = self.case() / "evidence" / "\ufffd.pdf"
        f.write_bytes(b"x")
        base = f.parent.as_uri()
        self.ok("todo", "add", "1", "first", "--expect", f"[ref: {base}/%EF%BF%BD.pdf]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", f"[ref: {base}/%FF.pdf]")
        self.assertNotIn("one artifact", out)

    def test_a_relative_file_uri_and_a_bad_escape_name_no_file(self):  # Codex, round 29
        (self.case() / "evidence").mkdir(exist_ok=True)
        f = self.case() / "evidence" / "report.pdf"
        f.write_bytes(b"x")
        self.ok("todo", "add", "1", "first", "--expect", f"[ref: {f.as_uri()}]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", "[ref: file:report.pdf]")
        self.assertNotIn("one artifact", out)
        g = self.case() / "evidence" / "%GG.pdf"
        g.write_bytes(b"y")
        self.ok("todo", "add", "1", "third", "--expect", f"[ref: file://{g.parent}/%25GG.pdf]")
        out, _ = self.ok("todo", "add", "1", "fourth", "--expect", f"[ref: file://{g.parent}/%GG.pdf]")
        self.assertNotIn("one artifact", out)

    def test_a_space_in_a_file_uri_names_no_file(self):  # Codex, round 30: a URI carries `%20`, not a space
        (self.case() / "evidence").mkdir(exist_ok=True)
        f = self.case() / "evidence" / "report final.pdf"
        f.write_bytes(b"x")
        self.ok("todo", "add", "1", "first", "--expect", f"[ref: {f.as_uri()}]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", f"[ref: file://{f}]")
        self.assertNotIn("one artifact", out)

    def test_a_space_in_a_file_uris_query_names_no_file(self):  # Codex, round 31: `?bad value`, `#bad value`
        (self.case() / "evidence").mkdir(exist_ok=True)
        f = self.case() / "evidence" / "report.pdf"
        f.write_bytes(b"x")
        self.ok("todo", "add", "1", "first", "--expect", f"[ref: {f.as_uri()}]")
        for tail in ("?bad value", "#bad value"):
            out, _ = self.ok("todo", "add", "1", f"second {tail[0]}", "--expect", f"[ref: {f.as_uri()}{tail}]")
            self.assertNotIn("one artifact", out, tail)

    def test_a_second_hash_names_no_file(self):  # Codex, round 32: `#one#two` (RFC 3986 §3.5)
        (self.case() / "evidence").mkdir(exist_ok=True)
        f = self.case() / "evidence" / "report.pdf"
        f.write_bytes(b"x")
        self.ok("todo", "add", "1", "first", "--expect", f"[ref: {f.as_uri()}]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", f"[ref: {f.as_uri()}#one#two]")
        self.assertNotIn("one artifact", out)

    def test_a_hash_of_letters_only_carries_no_case(self):  # Codex, round 33: `abffdfb`
        self.ok("todo", "add", "1", "first", "--expect", "[ref: abffdfb]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", "[ref: ABFFDFB]")
        self.assertIn("one artifact", out)

    def test_angle_brackets_on_a_word_are_the_names(self):  # Codex, round 34: a tag `release<preview>`
        self.ok("todo", "add", "1", "first", "--expect", "[ref: release<preview>]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", "[ref: release<preview>]")
        self.assertIn("one artifact", out)

    def test_an_ellipsis_after_a_separator_holds_a_place(self):  # Codex, round 35: `docs/report-….pdf`
        self.ok("todo", "add", "1", "first", "--expect", "[file: docs/report-….pdf]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", "[file: docs/report-….pdf]")
        self.assertNotIn("one artifact", out)

    def test_an_ellipsis_after_a_separator_in_a_url_segment(self):  # Codex, round 36
        self.ok("todo", "add", "1", "first", "--expect", "[ref: https://example.invalid/report-….pdf]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", "[ref: https://example.invalid/report-….pdf]")
        self.assertNotIn("one artifact", out)

    def test_a_placeholder_host(self):  # Codex, round 37: `https://<host>/report.pdf`
        self.ok("todo", "add", "1", "first", "--expect", "[ref: https://<host>/report.pdf]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", "[ref: https://<host>/report.pdf]")
        self.assertNotIn("one artifact", out)

    def test_an_ellipsis_host_holds_a_place(self):  # Codex, round 38: `https://…/report.pdf`
        self.ok("todo", "add", "1", "first", "--expect", "[ref: https://…/report.pdf]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", "[ref: https://…/report.pdf]")
        self.assertNotIn("one artifact", out)

    def test_mail_domain_and_ssh_user(self):  # round 38: a domain carries no case, a user does (RFC 5321 §2.4, 3986 §3.2)
        self.ok("todo", "add", "1", "first", "--expect", "[ref: mailto:alice@example.invalid]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", "[ref: mailto:alice@EXAMPLE.INVALID]")
        self.assertIn("one artifact", out)
        self.ok("todo", "add", "1", "third", "--expect", "[ref: ssh://ALICE@example.invalid/report]")
        out, _ = self.ok("todo", "add", "1", "fourth", "--expect", "[ref: ssh://alice@example.invalid/report]")
        self.assertNotIn("one artifact", out)

    def test_mailto_query_keeps_its_case(self):  # Codex, round 39: only the addresses' domains carry no case
        self.ok("todo", "add", "1", "first", "--expect", "[ref: mailto:alice@example.invalid?subject=%59es]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", "[ref: mailto:alice@example.invalid?subject=yes]")
        self.assertNotIn("one artifact", out)
        self.ok("todo", "add", "1", "third", "--expect", "[ref: mailto:alice@example.invalid?cc=bob@example.invalid]")
        out, _ = self.ok("todo", "add", "1", "fourth", "--expect", "[ref: mailto:alice@EXAMPLE.INVALID?cc=bob@example.invalid]")
        self.assertIn("one artifact", out)

    def test_a_dotted_host_with_a_port_holds_a_place(self):  # round 39 (pre-existing): `https://...:8443/…`
        self.ok("todo", "add", "1", "first", "--expect", "[ref: https://...:8443/report.pdf]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", "[ref: https://...:8443/report.pdf]")
        self.assertNotIn("one artifact", out)

    def test_a_star_in_a_url_is_a_character(self):  # Codex, round 7: `?view=*`
        self.ok("todo", "add", "1", "first", "--expect", "[ref: https://example.invalid/reports?view=*]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", "[ref: https://example.invalid/reports?view=*]")
        self.assertIn("one artifact", out)

    def test_a_folder_without_access_is_no_file(self):  # Codex, round 7: Python 3.9 raised on is_file
        locked = self.case() / "docs" / "private"
        locked.mkdir(parents=True)
        locked.chmod(0)
        try:
            out, _ = self.ok("todo", "add", "1", "first", "--expect", "[file: docs/private/report.pdf]")
            self.ok("todo", "expect", "1.1", "[file: docs/private/report.pdf]")
            self.ok("todo", "add", "1", "long", "--expect", "[file: " + "😀" * 135 + "]")
        finally:
            locked.chmod(0o755)

    def test_a_url_keeps_its_case(self):
        self.ok("todo", "add", "1", "first", "--expect", "[ref: https://example.test/Record/A]")
        out, _ = self.ok("todo", "add", "1", "second", "--expect", "[ref: https://example.test/record/a]")
        self.assertNotIn("one artifact", out)

    def test_other_placeholders(self):
        for i, slot in enumerate(("[file: <the photo>]", "[file: shots/*.png]", "[file: evidence/]", "[file: evidence/...]")):
            self.ok("todo", "add", "1", f"first {i}", "--expect", slot)
            out, _ = self.ok("todo", "add", "1", f"second {i}", "--expect", slot)
            self.assertNotIn("one artifact", out, slot)
