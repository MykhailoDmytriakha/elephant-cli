"""Three wall reports, 2026-12-09…11 — one family: an outcome el did not say in its own voice, or said where nobody reads.

1. 2026-12-09: a long note with «by ~28.12» in it — a Python traceback (`Path("~28.12").expanduser()` raises RuntimeError
   on a user nobody has), exit 1, no el line, no word on what was written. A `~word` in prose is words; and a crash of el
   is el's defect: it speaks as a refusal — exit 1 «internal error», what was put back, where in el it broke, the door to
   the report — and el keeps it for `el feedback --wall`, as it keeps every wall.
2. 2026-12-10: at a full TODO `todo note` answered «TODO.md: refused, 1 rule violation(s):» — the legend and the same-wall
   question under it, the reason fourth; `head -3` cut it off, and two agents shortened their own words six and seven
   times while the limit was on the TODO's lines. A first line that only announces a list carries its first reason — at
   the one door every refusal goes through, not at a third door of its own; and F4 says it counts lines, not characters.
3. 2026-12-11: `el log RESULT "…" --corrects "…"` — «--corrects is for a DECISION». A journal record that turned out wrong
   is corrected where it lives, by a new record that names the old one (the owner's «а», 2026-11-07) — a result or a
   problem as a decision; an item's result lives under its item, and its door is `el todo done N.M "…"`.
"""
import os
import re
import shlex
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from elephant import commands, main
from tests.test_commands import run
from tests.test_own_lines_1028 import Base


def todo_doors(out: str):
    """The doors a correction of an item's result prints — each the end of its line, run as printed."""
    return [shlex.split(ln.split("if it is wrong too: ", 1)[1])[1:] for ln in out.split("\n")
            if "if it is wrong too: el todo done " in ln]

LONG_NOTE = ("the letter took 8 days (~30.11 → 08.12); the office promised an answer within two weeks, so by ~28.12 it "
             "may not come back; then call the office again and ask")


class TildeWords(Base):
    def setUp(self):
        super().setUp()
        self.ok("phase", "open", "1", "Work", "--goal", "w")
        self.ok("todo", "add", "1", "send the letter")

    def test_the_reports_long_note_is_refused_by_its_length_not_by_a_crash(self):
        self.assertGreater(len(LONG_NOTE), 150)
        code, out, err = run("todo", "note", "1.1", LONG_NOTE)
        self.assertEqual(code, 3, out + err)
        self.assertNotIn("Traceback", out + err)
        self.assertTrue(err.startswith("el: ERROR [exit 3] "), err)
        self.assertIn("F22", err)

    def test_a_short_note_with_a_tilde_date_is_written(self):
        out, _ = self.ok("todo", "note", "1.1", "check: by ~28.12 it may not come back")
        self.assertIn("~28.12", self.read("TODO.md"))

    def test_a_tilde_word_is_no_path_and_home_still_is(self):
        self.assertEqual(commands._bare_paths("by ~28.12 or ~nobody-here/x.md"), [])
        self.assertEqual(commands._typed_path("~28.12"), Path("~28.12"))
        self.assertEqual(commands._typed_path("~/x.md"), Path.home() / "x.md")

    def test_one_door_reads_a_tilde_in_el(self):
        """A second `.expanduser()` is the next crash on the next field: the agent's words go through `_typed_path`."""
        src = Path(commands.__file__).parent
        calls = [f"{p.name}:{i}" for p in sorted(src.glob("*.py"))
                 for i, ln in enumerate(p.read_text(encoding="utf-8").split("\n"), 1) if "expanduser(" in ln]
        self.assertEqual(len(calls), 1, calls)


class CrashVoice(Base):
    def setUp(self):
        super().setUp()
        self.ok("phase", "open", "1", "Work", "--goal", "w")
        self.ok("todo", "add", "1", "send the letter")

    def crash(self):
        real = commands.todo_note

        def broken(case, *a, **k):
            real(case, *a, **k)  # the write lands first: the crash must put it back
            raise RuntimeError("Could not determine home directory.")
        with mock.patch.object(commands, "todo_note", broken):
            return run("todo", "note", "1.1", "a note")

    def test_a_crash_speaks_as_el_puts_back_and_asks_for_the_report(self):
        before = self.read("TODO.md")
        code, out, err = self.crash()
        self.assertEqual(code, 1, out + err)
        self.assertNotIn("Traceback", out + err)
        lines = err.rstrip("\n").split("\n")
        self.assertTrue(lines[0].startswith("el: ERROR [exit 1] internal error"), lines[0])
        self.assertIn("not on your work", lines[0])
        self.assertIn("RuntimeError: Could not determine home directory.", lines[0])
        self.assertRegex(lines[0], r"test_crash_voice_1217\.py:\d+ broken")  # where it broke, as the maintainer reads it
        self.assertIn("put back as it was: ", err)
        self.assertIn("el feedback --wall", lines[-1], "the door ends it")
        self.assertEqual(self.read("TODO.md"), before, "what the crashed command wrote is put back")

    def test_el_keeps_the_crash_for_the_report(self):
        self.crash()
        code, out, err = run("feedback", "--wall")
        self.assertEqual(code, 0, out + err)
        self.assertIn("internal error", out)
        self.assertIn("el todo note 1.1", out)

    def test_ctrl_c_is_no_crash_of_el(self):
        with mock.patch.object(commands, "todo_note", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                run("todo", "note", "1.1", "a note")


class FirstLineCarriesTheReason(Base):
    def _full(self):
        self.ok("phase", "open", "1", "Work", "--goal", "w")
        from elephant import stamp, store
        body, _ = stamp.split(self.read("TODO.md"))
        body = body.rstrip("\n") + "\n" + "".join(f"  - [ ] 1.{m} item {m}\n    - why: why {m}\n" for m in range(1, 149))
        store.write(self.case(), "TODO.md", body)
        self.ok("todo", "note", "1.1", "the two hundredth line")

    def test_the_reports_refusal_reads_from_its_first_line(self):
        self._full()
        for attempt in (1, 2):  # the second time el asks the same-wall question too — the reason stays first
            code, _, err = run("todo", "note", "1.2", "one more")
            self.assertEqual(code, 3, err)
            first = err.split("\n")[0]
            self.assertIn("F4", first, f"attempt {attempt}: {err}")
            self.assertIn("TODO is 301 lines of your text, limit 300", first)
            self.assertIn("lines, not characters", first)
            self.assertFalse(first.rstrip().endswith(":"), first)

    def test_opening_a_phase_over_an_open_one_says_why_first(self):
        self.ok("phase", "open", "1", "Work", "--goal", "w")
        self.ok("todo", "add", "1", "an open item")
        code, _, err = run("phase", "open", "2", "Next", "--goal", "n")
        self.assertEqual(code, 4, err)
        self.assertIn("phase 1 Work is still open", err.split("\n")[0])

    def test_the_list_reads_from_both_ends(self):
        from elephant import store
        text = store.list_refusal("X.md: refused, 2 rule violation(s)", ["F1 · sections missing", "F16 · a [link](a; b.md)"])
        lines = text.split("\n")
        self.assertEqual(lines[0], "X.md: refused, 2 rule violation(s): F1 · sections missing (+1 more below)")
        self.assertEqual(lines[-1], "  F16 · a [link](a; b.md)")
        door = "F4 · TODO is 201 lines; make room: el todo note 1.2 --drop 2"
        self.assertEqual(store.list_refusal("h", [door]), f"h: {door}", "a reason with its door is one line, whole")
        e = commands.StoreError(store.list_refusal("README.md: refused, 1 rule violation(s)", ["F1 · sections missing"]), 3)
        lines = main._refusal_lines(e, [])
        self.assertIn("F1 · sections missing", lines[0])
        self.assertEqual(lines[-1], "  F1 · sections missing", "a `tail -1` reader meets the reason, never the legend")

    def test_no_refusal_announces_a_list_on_its_first_line(self):
        """The form has one owner (store.list_refusal): a first line that only announces a list is a test failure."""
        src = Path(commands.__file__).parent
        text = "\n".join(p.read_text(encoding="utf-8") for p in sorted(src.glob("*.py")))
        for announcer in (r"rule violation\(s\):\\n", r"cannot open phase %d:", r"cannot open phase \{n\}:\\n",
                          r"nothing touched:\\n"):
            self.assertIsNone(re.search(announcer, text), announcer)

    def test_the_wall_list_refusal_names_its_reason(self):
        run("todo", "done", "9.9", "owner", "x")  # one wall kept
        code, _, err = run("feedback", "--wall", "7", "--expected", "x")
        self.assertEqual(code, 2, err)
        self.assertIn("no such wall", err.split("\n")[0])


class CodexRoundOne(Base):
    """Codex, acceptance of 75.2–75.4, 2026-12-17: what the first round left."""
    def setUp(self):
        super().setUp()
        self.ok("phase", "open", "1", "Work", "--goal", "w")
        self.ok("todo", "add", "1", "send the letter")

    def test_an_os_error_el_met_unprepared_speaks_too(self):
        (self.case() / "docs").mkdir(exist_ok=True)
        (self.case() / "docs/a.txt").write_text("a\n", encoding="utf-8")
        code, out, err = run("mv", "docs/a.txt", "docs/" + "x" * 300 + ".txt")
        self.assertNotIn("Traceback", out + err)
        self.assertNotEqual(code, 0, out + err)
        self.assertTrue((self.case() / "docs/a.txt").exists(), "nothing moved")

    def test_without_a_session_the_door_is_a_report_that_runs(self):
        os.environ.pop("EL_SESSION", None)
        os.environ.pop("CLAUDECODE", None)
        real = commands.todo_note

        def broken(case, *a, **k):
            raise RuntimeError("boom")
        with mock.patch.object(commands, "todo_note", broken):
            code, out, err = run("todo", "note", "1.1", "a note")
        self.assertEqual(code, 1, out + err)
        last = err.rstrip("\n").split("\n")[-1]
        self.assertNotIn("--wall", last, "no session: el keeps no wall for --wall to find")
        argv = shlex.split(last[last.index("el feedback "):])  # the tail from the command on runs as pasted (Codex, r3)
        self.assertEqual(argv[:2], ["el", "feedback"])
        pool = Path(self.tmp.name) / "pool"
        pool.mkdir()
        os.environ["EL_FEEDBACK_DIR"] = str(pool)
        try:
            code, out, err = run(*argv[1:])  # the printed door, run as printed
        finally:
            os.environ.pop("EL_FEEDBACK_DIR", None)
        self.assertEqual(code, 0, out + err)
        report = next(pool.glob("*.md")).read_text(encoding="utf-8")
        self.assertIn("RuntimeError", report)
        self.assertIn("el todo note 1.1", report)

    def test_the_closing_refusal_reads_from_both_ends(self):
        self.ok("todo", "add", "1", "second")
        code, _, err = run("phase", "close", "1", "summary")
        self.assertEqual(code, 4, err)
        lines = err.rstrip("\n").split("\n")
        self.assertTrue(lines[0].startswith("el: ERROR [exit 4] cannot close phase 1: "), lines[0])
        more = re.search(r"\(\+(\d+) more below\)", lines[0])
        if more:
            self.assertGreaterEqual(len([ln for ln in lines[1:] if ln.startswith("  ") and "exit 4 =" not in ln]),
                                    int(more.group(1)))

    def test_the_door_over_a_planned_phase_carries_its_name(self):
        self.ok("phase", "cancel", "1", "not needed")
        self.ok("phase", "plan", "2", "Plan", "--goal", "p")
        code, _, err = run("phase", "open", "3", "Next", "--goal", "n")
        self.assertEqual(code, 4, err)
        door = re.search(r"(el phase open 3 \S+ --goal \S+ --why \"what was found\")", err)
        self.assertIsNotNone(door, err)
        self.ok(*shlex.split(door.group(1))[1:])  # the printed door, run as printed


class CodexRoundTwo(Base):
    """Codex, second acceptance round of 75.2–75.4, 2026-12-17."""
    def setUp(self):
        super().setUp()
        self.ok("phase", "open", "1", "Work", "--goal", "w")
        self.ok("todo", "add", "1", "call the office")

    def journal(self) -> str:
        return self.read("JOURNAL.md")

    def test_a_source_too_long_to_look_up_is_not_a_file(self):
        code, out, err = run("mv", "x" * 300, "docs/b.txt")
        self.assertEqual(code, 4, out + err)
        self.assertIn("is not a file in the case", err)

    def test_a_session_whose_memory_cannot_be_written_gets_the_report_that_runs(self):
        blocker = Path(self.tmp.name) / "not-a-folder"
        blocker.write_text("x", encoding="utf-8")
        os.environ["EL_HANDS_DIR"] = str(blocker)
        with mock.patch.object(commands, "todo_note", side_effect=RuntimeError("boom")):
            code, out, err = run("todo", "note", "1.1", "a note")
        self.assertEqual(code, 1, out + err)
        last = err.rstrip("\n").split("\n")[-1]
        self.assertNotIn("--wall", last)
        self.assertIn("el feedback 'el crashed: RuntimeError'", last)

    def test_the_session_memory_is_no_put_back_line_and_the_reason_ends_it(self):
        from elephant import stamp, store
        body, _ = stamp.split(self.read("TODO.md"))
        body = body.rstrip("\n") + "\n" + "".join(f"  - [ ] 1.{m} item {m}\n    - why: why {m}\n" for m in range(2, 149))
        store.write(self.case(), "TODO.md", body)
        self.ok("todo", "note", "1.1", "fill")
        self.ok("todo", "note", "1.2", "the two hundredth line")
        code, _, err = run("todo", "note", "1.3", "one more")
        self.assertEqual(code, 3, err)
        self.assertNotIn("hands", err)
        self.assertIn("F4", err.rstrip("\n").split("\n")[-1])

    def test_the_opening_door_keeps_a_dash_goal_and_a_new_name(self):
        self.ok("todo", "add", "1", "open item")
        self.ok("phase", "plan", "2", "Queued", "--goal", "old goal")
        code, _, err = run("phase", "open", "3", "Next", "--goal=-rollout")
        self.assertEqual(code, 4, err)
        door = re.search(r'(el phase open 3 "Next" --goal="-rollout" --why "what came up")', err)
        self.assertIsNotNone(door, err)
        self.ok(*shlex.split(door.group(1))[1:])  # the printed door, run as printed

    def test_a_planned_phase_given_a_new_name_keeps_it_in_the_door(self):
        self.ok("todo", "add", "1", "open item")
        self.ok("phase", "plan", "2", "Queued", "--goal", "old goal")
        code, _, err = run("phase", "open", "2", "Renamed", "--goal", "changed goal")
        self.assertEqual(code, 4, err)
        self.assertIn('el phase open 2 "Renamed" --goal "changed goal" --why', err)

    def test_a_correction_of_an_earlier_run_leaves_the_items_current_result(self):
        self.ok("todo", "done", "1.1", "owner", "first run")
        self.ok("todo", "reopen", "1.1", "again")
        self.ok("todo", "done", "1.1", "owner", "second run")
        out, _ = self.ok("log", "RESULT", "first run, corrected", "--corrects", "first run")
        self.assertIn("result: second run", self.read("TODO.md"), "el rewrites no TODO line from the journal")
        self.assertIn("«second run»", out, "the line it shows is the item's current one — the agent decides")
    def test_an_observation_about_the_item_is_not_its_result(self):
        self.ok("todo", "done", "1.1", "owner", "the office answered")
        self.ok("log", "RESULT", "1.1: ancillary observation")
        self.ok("log", "RESULT", "a better observation", "--corrects", "ancillary observation")
        self.assertIn("result: the office answered", self.read("TODO.md"))

    def test_a_gone_item_leaves_the_others_of_a_shared_result_their_door(self):
        self.ok("todo", "add", "1", "second")
        self.ok("todo", "add", "1", "third")
        self.ok("todo", "done", "1.2-1.3", "owner", "shared original outcome")
        self.ok("todo", "reopen", "1.2", "redo")
        self.ok("todo", "cancel", "1.2", "not needed")
        out, _ = self.ok("log", "RESULT", "shared corrected outcome", "--corrects", "shared original outcome")
        self.assertEqual(todo_doors(out), [["todo", "done", "1.3", "owner", "shared corrected outcome"]])
    def test_a_closed_phases_item_is_corrected_under_its_phase(self):
        self.ok("todo", "done", "1.1", "owner", "the office named no date")
        self.ok("phase", "close", "1", "done", "--reflect", "r", "--align", "a", "--howto", "none: a probe")
        self.ok("phase", "open", "2", "Next", "--goal", "n")
        out, _ = self.ok("log", "RESULT", "the office said Friday", "--corrects", "named no date")
        self.assertIn("· p1)", out, "under the phase the corrected result was written in")


class CodexRoundThree(Base):
    """Codex, third acceptance round of 75.2–75.4, 2026-12-17."""
    def setUp(self):
        super().setUp()
        self.ok("phase", "open", "1", "Work", "--goal", "w")
        self.ok("todo", "add", "1", "call the office")

    def test_the_crash_door_ends_the_line_and_runs_as_pasted(self):
        with mock.patch.object(commands, "todo_note", side_effect=RuntimeError("boom")):
            _, _, err = run("todo", "note", "1.1", "a note")
        last = err.rstrip("\n").split("\n")[-1]
        self.assertTrue(last.endswith('el feedback --wall --expected "what you were doing"'), last)

    def test_a_reason_keeps_its_own_spacing(self):
        from elephant import store
        self.assertIn("'file:a  b.txt'", store.list_refusal("h", ["x: el todo done 1.1 'file:a  b.txt' \"…\""]))

    def test_a_long_result_and_one_with_a_fact_get_their_doors(self):
        self.ok("todo", "add", "1", "second")
        long = "first marker " + "word " * 45 + "end"
        self.ok("todo", "done", "1.1", "owner", long)
        out1, _ = self.ok("log", "RESULT", "long old fixed", "--corrects", "first marker")
        self.ok("todo", "done", "1.2", "owner", "tracked result", "--fact", "red color confirmed")
        out2, _ = self.ok("log", "RESULT", "tracked fixed", "--corrects", "tracked result")
        for d in todo_doors(out1) + todo_doors(out2):
            self.ok(*d)
        todo = self.read("TODO.md")
        self.assertIn("result: long old fixed", todo)
        self.assertIn("result: tracked fixed", todo)
    def test_the_same_tail_of_another_record_is_not_the_result(self):
        self.ok("todo", "done", "1.1", "owner", "old run ends in success")
        self.ok("todo", "reopen", "1.1", "again")
        self.ok("todo", "done", "1.1", "owner", "success")
        self.ok("log", "RESULT", "the old run failed", "--corrects", "old run ends")
        self.assertIn("result: success", self.read("TODO.md"))
        self.ok("log", "RESULT", "1.1: an observation ending in success")
        self.ok("log", "RESULT", "a better observation", "--corrects", "an observation ending")
        self.assertIn("result: success", self.read("TODO.md"))


class CodexRoundFour(Base):
    """Codex, fourth acceptance round of 75.2 and 75.4, 2026-12-17."""
    def setUp(self):
        super().setUp()
        self.ok("phase", "open", "1", "Work", "--goal", "w")
        self.ok("todo", "add", "1", "call the office")

    def test_a_folder_the_command_made_and_the_rollback_took_away_is_named(self):
        def broken(case, *a, **k):
            from elephant import store
            store.make_dirs(case / "created" / "deeper")
            raise RuntimeError("boom")
        with mock.patch.object(commands, "todo_note", broken):
            code, out, err = run("todo", "note", "1.1", "a note")
        self.assertEqual(code, 1, out + err)
        self.assertNotIn("nothing was written", err)
        self.assertIn("taken away again — none of it is left", err)
        self.assertIn("created/", err)
        self.assertFalse((self.case() / "created").exists())

    def test_a_correction_of_a_correction_prints_the_door_again(self):
        self.ok("todo", "add", "1", "second")
        self.ok("todo", "done", "1.1-1.2", "owner", "original outcome")
        self.ok("log", "RESULT", "first correction", "--corrects", "original outcome")
        out, _ = self.ok("log", "RESULT", "second correction", "--corrects", "first correction")
        for d in todo_doors(out):
            self.ok(*d)
        self.assertEqual(self.read("TODO.md").count("result: second correction"), 2)
    def test_an_observation_shaped_like_a_record_does_not_touch_the_result(self):
        self.ok("todo", "done", "1.1", "owner", "success")
        self.ok("log", "RESULT", "1.1: ancillary check — success")
        out, _ = self.ok("log", "RESULT", "the check failed", "--corrects", "ancillary check")
        self.assertIn("result: success", self.read("TODO.md"))

    def test_a_record_written_with_no_session_gets_its_door_too(self):
        os.environ.pop("EL_SESSION", None)
        os.environ.pop("CLAUDECODE", None)
        self.ok("todo", "done", "1.1", "owner", "the office named no date")
        out, _ = self.ok("log", "RESULT", "the office said Friday", "--corrects", "named no date")
        for d in todo_doors(out):
            self.ok(*d)
        self.assertIn("result: the office said Friday", self.read("TODO.md"))

class CodexRoundFive(Base):
    """Codex, fifth acceptance round, 2026-12-17: every journal-shaped rule had a twin; TODO and the agent's words decide."""
    def setUp(self):
        super().setUp()
        self.ok("phase", "open", "1", "Work", "--goal", "w")
        self.ok("todo", "add", "1", "call the office")
        self.ok("todo", "done", "1.1", "owner", "success")

    def test_a_correction_of_a_correction_of_an_observation(self):
        self.ok("log", "RESULT", "1.1: ancillary observation")
        self.ok("log", "RESULT", "success", "--corrects", "ancillary observation")
        self.ok("log", "RESULT", "observation revised", "--corrects", "«ancillary observation»")
        self.assertIn("result: success", self.read("TODO.md"))

    def test_a_hand_typed_anchor_and_a_typed_session_line_change_nothing(self):
        self.ok("log", "RESULT", "1.1: поправка к «unrelated probe» (2026-12-01 01:02 · p1, событие 1): success")
        self.ok("log", "RESULT", "probe fixed", "--corrects", "unrelated probe")
        self.ok("log", "RESULT", "1.1: owner ancillary — success", "session: round5")
        self.ok("log", "RESULT", "ancillary fixed", "--corrects", "owner ancillary")
        self.assertIn("result: success", self.read("TODO.md"))

    def test_the_session_memory_beside_the_project_hides_no_case_file(self):
        os.environ["EL_HANDS_DIR"] = self.tmp.name  # the project root itself
        def broken(case, *a, **k):
            from elephant import store
            store.make_dirs(case / "made")
            raise RuntimeError("boom")
        with mock.patch.object(commands, "todo_note", broken):
            code, _, err = run("todo", "note", "1.1", "a note")
        self.assertEqual(code, 1, err)
        self.assertIn("made/", err)
        self.assertNotIn("nothing was written", err)

    def test_the_prefilled_report_runs_with_a_double_space_in_the_call(self):
        os.environ.pop("EL_SESSION", None)
        os.environ.pop("CLAUDECODE", None)
        (self.case() / "a  b.txt").write_text("a\n", encoding="utf-8")
        with mock.patch.object(commands, "mv", side_effect=RuntimeError("boom")):
            code, out, err = run("mv", "a  b.txt", "x.txt")
        last = err.rstrip("\n").split("\n")[-1]
        argv = shlex.split(last[last.index("el feedback "):])
        pool = Path(self.tmp.name) / "pool2"
        pool.mkdir()
        os.environ["EL_FEEDBACK_DIR"] = str(pool)
        try:
            code, out, err = run(*argv[1:])
        finally:
            os.environ.pop("EL_FEEDBACK_DIR", None)
        self.assertEqual(code, 0, out + err)


class CodexRoundSix(Base):
    """Codex, sixth acceptance round, 2026-12-17."""
    def setUp(self):
        super().setUp()
        self.ok("phase", "open", "1", "Work", "--goal", "w")
        self.ok("todo", "add", "1", "call the office")

    def test_the_report_door_runs_with_any_name_in_the_call_and_keeps_it(self):
        os.environ.pop("EL_SESSION", None)
        os.environ.pop("CLAUDECODE", None)
        for name in ("a .172.txt", "a  b.txt"):
            with self.subTest(name=name):
                with mock.patch.object(commands, "mv", side_effect=RuntimeError("boom")):
                    _, _, err = run("mv", name, "x.txt")
                last = err.rstrip("\n").split("\n")[-1]
                argv = shlex.split(last[last.index("el feedback "):])
                pool = Path(tempfile.mkdtemp(dir=self.tmp.name))
                os.environ["EL_FEEDBACK_DIR"] = str(pool)
                try:
                    code, out, err2 = run(*argv[1:])
                finally:
                    os.environ.pop("EL_FEEDBACK_DIR", None)
                self.assertEqual(code, 0, out + err2)
                self.assertIn(shlex.quote(name), next(pool.glob("*.md")).read_text(encoding="utf-8"), "the call as typed")

    def test_an_empty_search_or_empty_words_are_refused(self):
        self.ok("todo", "done", "1.1", "owner", "old answer")
        for argv in (("log", "RESULT", "replacement", "--corrects="), ("log", "RESULT", "", "--corrects", "old answer")):
            code, _, err = run(*argv)
            self.assertEqual(code, 2, err)
        self.assertIn("result: old answer", self.read("TODO.md"))

    def test_a_cancelled_sub_item_is_named_cancelled(self):
        self.ok("todo", "add", "1.1", "a sub-step")
        self.ok("todo", "done", "1.1.1", "owner", "sub answer")
        self.ok("todo", "reopen", "1.1.1", "redo")
        self.ok("todo", "cancel", "1.1.1", "not needed")
        out, _ = self.ok("log", "RESULT", "sub answer, corrected", "--corrects", "sub answer")
        self.assertIn("1.1.1: cancelled, no result line in TODO", out)

class CodexRoundSeven(Base):
    """Codex, seventh acceptance round, 2026-12-17."""
    def setUp(self):
        super().setUp()
        self.ok("phase", "open", "1", "Work", "--goal", "w")
        self.ok("todo", "add", "1", "call the office")

    def test_a_word_with_a_line_break_comes_back_whole_from_the_shell(self):
        import shutil
        import subprocess
        import sys
        sh = shutil.which("zsh") or shutil.which("bash")
        if sh is None:
            self.skipTest("no zsh or bash")
        for word in ("a\nb.txt", "a\\nb.txt", "a  b.txt", "it's"):
            got = subprocess.run([sh, "-c", f"{sys.executable} -c 'import sys; print(repr(sys.argv[1]))' "
                                  + main._shell_word(word)], capture_output=True, text=True).stdout.strip()
            self.assertEqual(got, repr(word))

    def test_a_shared_result_whose_items_run_into_the_body_gets_one_door(self):
        for k in range(2, 39):
            self.ok("todo", "add", "1", f"item {k}")
        self.ok("todo", "done", "1.1-1.38", "owner", "wide shared old")
        out, _ = self.ok("log", "RESULT", "wide shared new", "--corrects", "wide shared old")
        self.assertEqual(todo_doors(out), [["todo", "done", "1.1-1.38", "owner", "wide shared new"]])
        for d in todo_doors(out):
            self.ok(*d)
        self.assertEqual(self.read("TODO.md").count("result: wide shared new"), 38)
    def test_the_door_for_a_proof_with_two_spaces_runs_as_printed(self):
        (self.case() / "docs").mkdir(exist_ok=True)
        (self.case() / "docs/a.txt").write_text("a\n", encoding="utf-8")
        self.ok("todo", "done", "1.1", "file:docs/a.txt", "the answer")
        # a proof named with two spaces in a row is no longer one el moves onto — the journal would fold them (76.1,
        # 2026-12-17); a name with a space keeps the door's quoting under test
        self.ok("mv", "docs/a.txt", "docs/a b.txt")
        self.ok("log", "RESULT", "1.1: historic note")
        out, _ = self.ok("log", "RESULT", "a better note", "--corrects", "historic note")
        doors = todo_doors(out)
        self.assertEqual(doors, [["todo", "done", "1.1", "file:docs/a b.txt", "a better note"]])
        self.ok(*doors[0])  # the printed door, run as printed

class CodexRoundEight(Base):
    """Codex, eighth acceptance round of 75.2, 2026-12-17."""
    def setUp(self):
        super().setUp()
        self.ok("phase", "open", "1", "Work", "--goal", "w")
        self.ok("todo", "add", "1", "call the office")

    def test_a_folder_the_rollback_could_not_take_away_is_named(self):
        from elephant import store

        def broken(case, *a, **k):
            store.make_dirs(case / "made")
            raise RuntimeError("boom")
        real_rmdir = Path.rmdir

        def denied(self_):
            if self_.name == "made":
                raise PermissionError(13, "denied", str(self_))
            return real_rmdir(self_)
        with mock.patch.object(commands, "todo_note", broken), mock.patch.object(Path, "rmdir", denied):
            code, _, err = run("todo", "note", "1.1", "a note")
        self.assertEqual(code, 1, err)
        self.assertNotIn("nothing was written", err)
        self.assertIn("NOT put back", err)
        self.assertIn("made", err)

    def test_the_crash_report_carries_what_the_rollback_did(self):
        os.environ.pop("EL_SESSION", None)
        os.environ.pop("CLAUDECODE", None)

        def broken(case, *a, **k):
            from elephant import store
            store.make_dirs(case / "made")
            raise RuntimeError("boom")
        with mock.patch.object(commands, "todo_note", broken):
            _, _, err = run("todo", "note", "1.1", "a note")
        last = err.rstrip("\n").split("\n")[-1]
        argv = shlex.split(last[last.index("el feedback "):])
        actual = argv[argv.index("--actual") + 1]
        self.assertIn("made, then taken away again", actual)


class CodexRoundNine(Base):
    """Codex, ninth acceptance round, 2026-12-17."""
    def setUp(self):
        super().setUp()
        self.ok("phase", "open", "1", "Work", "--goal", "w")
        self.ok("todo", "add", "1", "call the office")

    def test_a_line_break_in_a_rolled_back_folder_keeps_the_report_one_line(self):
        os.environ.pop("EL_SESSION", None)
        os.environ.pop("CLAUDECODE", None)

        def broken(case, *a, **k):
            from elephant import store
            store.make_dirs(case / "new\nfolder")
            raise RuntimeError("boom")
        with mock.patch.object(commands, "todo_note", broken):
            _, _, err = run("todo", "note", "1.1", "a note")
        last = err.rstrip("\n").split("\n")[-1]
        self.assertIn("el feedback ", last)
        self.assertIn("--expected", last, "the whole door stands on the last line")

    def test_a_rollback_that_cannot_even_ask_keeps_the_crash_voice(self):
        from elephant import store

        def broken(case, *a, **k):
            store.make_dirs(case / "made")
            raise RuntimeError("boom")
        real_rmdir, real_exists = Path.rmdir, Path.exists
        tried = []

        def denied_rmdir(self_):
            if self_.name == "made":
                tried.append(self_)
                raise PermissionError(13, "denied", str(self_))
            return real_rmdir(self_)

        def denied_exists(self_, *a, **k):  # after the rollback tried to take it away, asking about it is denied too
            if self_.name == "made" and tried:
                raise PermissionError(13, "denied", str(self_))
            return real_exists(self_, *a, **k)
        with mock.patch.object(commands, "todo_note", broken), mock.patch.object(Path, "rmdir", denied_rmdir), \
                mock.patch.object(Path, "exists", denied_exists):
            code, _, err = run("todo", "note", "1.1", "a note")
        self.assertEqual(code, 1, err)
        self.assertTrue(err.startswith("el: ERROR [exit 1] internal error"), err)
        self.assertIn("NOT put back", err)

    def test_the_wall_report_says_a_crash_carries_its_rollback(self):
        with mock.patch.object(commands, "todo_note", side_effect=RuntimeError("boom")):
            run("todo", "note", "1.1", "a note")
        pool = Path(self.tmp.name) / "pool9"
        pool.mkdir()
        os.environ["EL_FEEDBACK_DIR"] = str(pool)
        try:
            self.ok("feedback", "--wall", "--expected", "x", "--onboarding", "enough")
        finally:
            os.environ.pop("EL_FEEDBACK_DIR", None)
        self.assertIn("a crash of el as el said it, with what its rollback did", next(pool.glob("*.md")).read_text())

    def test_words_that_read_as_a_proof_get_no_ready_door(self):
        self.ok("todo", "done", "1.1", "owner", "old")
        out, _ = self.ok("log", "RESULT", "owner", "--corrects", "old")
        self.assertEqual(todo_doors(out), [])
        self.assertIn("«owner» alone reads as a proof there", out)

    def test_a_changed_proof_points_to_its_doors(self):
        (self.case() / "docs").mkdir(exist_ok=True)
        (self.case() / "docs/a.txt").write_text("a\n", encoding="utf-8")
        self.ok("todo", "done", "1.1", "file:docs/a.txt", "the answer")
        (self.case() / "docs/a.txt").write_text("b\n", encoding="utf-8")
        out, _ = self.ok("log", "RESULT", "a better answer", "--corrects", "the answer")
        self.assertEqual(todo_doors(out), [])
        self.assertIn("its doors: el order", out)
        self.assertEqual(run("order")[0], 0)


class CodexRoundTen(Base):
    """Codex, tenth acceptance round (cut short by its provider), 2026-12-17."""
    def test_words_that_begin_with_a_dash_get_a_door_that_runs(self):
        self.ok("phase", "open", "1", "Work", "--goal", "w")
        self.ok("todo", "add", "1", "call the office")
        self.ok("todo", "done", "1.1", "owner", "old")
        out, _ = self.ok("log", "--corrects", "old", "RESULT", "--", "-rollout")  # the form both Pythons read
        doors = todo_doors(out)
        self.assertEqual(doors, [["todo", "done", "1.1", "owner", "--", "-rollout"]])
        self.ok(*doors[0])
        self.assertIn("result: -rollout", self.read("TODO.md"))


class CodexRoundTenB(Base):
    """Codex, the tenth round retried, 2026-12-17."""
    def setUp(self):
        super().setUp()
        self.ok("phase", "open", "1", "Work", "--goal", "w")
        self.ok("todo", "add", "1", "call the office")

    def test_a_raw_byte_comes_back_as_the_same_byte(self):
        import shutil
        import subprocess
        sh = shutil.which("zsh") or shutil.which("bash")
        if sh is None:
            self.skipTest("no zsh or bash")
        word = b"new/raw\xff".decode("utf-8", "surrogateescape")
        got = subprocess.run([sh, "-c", "printf %s " + main._shell_word(word)], capture_output=True).stdout
        self.assertEqual(got, b"new/raw\xff")

    def test_a_folder_name_with_line_breaks_stays_on_its_line(self):
        def broken(case, *a, **k):
            from elephant import store
            store.make_dirs(case / ("prefix" + "\n" * 5 + "suffix"))
            raise RuntimeError("boom")
        with mock.patch.object(commands, "todo_note", broken):
            _, _, err = run("todo", "note", "1.1", "a note")
        line = next(ln for ln in err.split("\n") if "taken away again" in ln)
        self.assertIn("suffix", line)

    def test_words_that_done_reads_as_a_proof_by_form_get_no_door(self):
        self.ok("todo", "add", "1", "second")
        for k, words in enumerate(("run:pending", "file:missing.txt"), 1):
            self.ok("todo", "done", f"1.{k}", "owner", f"baseline number {k}")
            out, _ = self.ok("log", "RESULT", words, "--corrects", f"baseline number {k}")
            self.assertEqual(todo_doors(out), [], words)
            self.assertIn("alone reads as a proof there", out)


class CodexRoundEleven(Base):
    """Codex, eleventh acceptance round, 2026-12-17."""
    def setUp(self):
        super().setUp()
        self.ok("phase", "open", "1", "Work", "--goal", "w")
        self.ok("todo", "add", "1", "call the office")

    def test_a_crash_with_odd_characters_in_the_call_is_kept_for_the_wall(self):
        for odd in ("new\u2028folder", b"raw\xff".decode("utf-8", "surrogateescape")):
            with self.subTest(odd=repr(odd)):
                with mock.patch.object(commands, "todo_note", side_effect=RuntimeError("boom")):
                    run("todo", "note", "1.1", odd)
                code, out, err = run("feedback", "--wall")
                self.assertEqual(code, 0, out + err)
                self.assertIn("internal error", out)

    def test_a_proof_with_a_less_than_sign_restates(self):
        self.ok("todo", "done", "1.1", "run:check 1<2 → OK", "old result")
        out, _ = self.ok("log", "RESULT", "checked result", "--corrects", "old result")
        doors = todo_doors(out)
        self.assertEqual(doors, [["todo", "done", "1.1", "run:check 1<2 → OK", "checked result"]])
        self.ok(*doors[0])
        self.assertIn("result: checked result", self.read("TODO.md"))


class CodexRoundTwelve(Base):
    """Codex, twelfth acceptance round of 75.2, 2026-12-17."""
    def test_a_folder_made_in_the_memorys_own_folder_is_still_named(self):
        os.environ["EL_HANDS_DIR"] = str(self.case())  # el's memory beside the case's own files
        self.ok("phase", "open", "1", "Work", "--goal", "w")
        self.ok("todo", "add", "1", "call the office")

        for name in ("new", "release-sign", "x-walls.jsonl", "0" * 24 + "-asks"):  # Codex, rounds 13–14: memory-shaped names
            with self.subTest(name=name):
                def broken(case, *a, **k):
                    from elephant import store
                    store.make_dirs(case / name)
                    raise RuntimeError("boom")
                with mock.patch.object(commands, "todo_note", broken):
                    _, _, err = run("todo", "note", "1.1", "a note")
                self.assertIn(f"{name}/", err)
                self.assertNotIn("nothing was written", err)

    def test_a_line_separator_is_written_the_shell_way(self):
        import shutil
        import subprocess
        sh = shutil.which("zsh") or shutil.which("bash")
        if sh is None:
            self.skipTest("no zsh or bash")
        word = "new\u2028folder"
        quoted = main._shell_word(word)
        self.assertNotIn("\u2028", quoted)
        got = subprocess.run([sh, "-c", "printf %s " + quoted], capture_output=True).stdout
        self.assertEqual(got, word.encode("utf-8"))


class CorrectARecord(Base):
    def setUp(self):
        super().setUp()
        self.ok("phase", "open", "1", "Work", "--goal", "w")
        self.ok("todo", "add", "1", "call the office")

    def journal(self) -> str:
        return self.read("JOURNAL.md")

    def test_a_result_is_corrected_by_a_new_one_that_names_it(self):
        self.ok("log", "RESULT", "the office named no date for the answer")
        out, _ = self.ok("log", "RESULT", "the office said the answer comes by Friday", "--corrects", "named no date")
        self.assertRegex(self.journal(), r"поправка к «the office named no date for the answer» \(\d{4}-\d{2}-\d{2} "
                                         r"\d{2}:\d{2} · p1, событие \d+\): the office said the answer comes by Friday")

    def test_a_problem_is_corrected_the_same_way(self):
        self.ok("log", "PROBLEM", "the form was rejected for a missing signature")
        self.ok("log", "PROBLEM", "the form was rejected for a wrong date", "--corrects", "missing signature")
        self.assertIn("поправка к «the form was rejected for a missing signature»", self.journal())

    def test_the_reports_call_with_a_description_gets_the_records_to_take_words_from(self):
        self.ok("log", "RESULT", "the office named no date for the answer")
        code, _, err = run("log", "RESULT", "a new result", "--corrects", "«no date» — nobody spoke of a date")
        self.assertEqual(code, 4, err)
        self.assertIn("no result of the journal holds these words", err)
        self.assertIn("the office named no date", err)
        self.assertNotIn("is for a DECISION", err)

    def test_an_items_result_correction_writes_the_journal_and_prints_its_door(self):
        # Codex, eight rounds, 2026-12-17: every rule by which el guessed which TODO line a record wrote had a twin; the
        # journal is corrected, the item's line is changed by its own door, printed with the right words in it
        self.ok("todo", "done", "1.1", "owner", "the office named no date")
        out, _ = self.ok("log", "RESULT", "the office said Friday", "--corrects", "named no date")
        journal = self.journal()
        self.assertRegex(journal, r"1\.1: поправка к «owner — the office named no date» \(\d{4}-\d{2}-\d{2} \d{2}:\d{2} · p1, "
                                  r"событие \d+\): the office said Friday")
        self.assertIn("RESULT · 1.1: owner — the office named no date", journal, "the journal keeps both")
        self.assertIn("result: the office named no date", self.read("TODO.md"), "TODO is the item's: not rewritten")
        self.assertIn("the office said Friday", [ln for ln in self.read("README.md").split("\n") if "last:" in ln][0])
        doors = todo_doors(out)
        self.assertEqual(doors, [["todo", "done", "1.1", "owner", "the office said Friday"]])
        for d in doors:
            self.ok(*d)
        self.assertIn("result: the office said Friday", self.read("TODO.md"))
    def test_a_shared_result_prints_one_door_for_its_items(self):
        self.ok("todo", "add", "1", "call again")
        self.ok("todo", "done", "1.1-1.2", "owner", "both passed yesterday")
        out, _ = self.ok("log", "RESULT", "both passed today", "--corrects", "both passed yesterday")
        self.assertEqual(todo_doors(out), [["todo", "done", "1.1-1.2", "owner", "both passed today"]])
        for d in todo_doors(out):
            self.ok(*d)
        self.assertEqual(self.read("TODO.md").count("result: both passed today"), 2)
    def test_a_reopened_item_keeps_open_and_the_journal_holds_the_correction(self):
        self.ok("todo", "done", "1.1", "owner", "the office named no date")
        self.ok("todo", "reopen", "1.1", "the answer did not come")
        out, _ = self.ok("log", "RESULT", "the office said Friday", "--corrects", "named no date")
        self.assertIn("1.1: open again", out)
        self.assertIn("- [ ] 1.1", self.read("TODO.md"))

    def test_a_phase_event_is_els_own(self):
        code, _, err = run("log", "PHASE", "x", "--corrects", "Work")
        self.assertEqual(code, 2, err)
        self.assertIn("DECISION, RESULT or PROBLEM", err)

    def test_a_decision_still_corrects_as_before(self):
        self.ok("log", "DECISION", "keep the paper form · not the portal · the office asks for paper")
        self.ok("log", "DECISION", "use the portal", "--corrects", "keep the paper form")
        self.assertIn("поправка к «keep the paper form", self.journal())


class HelpDocs(unittest.TestCase):
    def test_docs_is_the_files_topic(self):
        code, out, err = run("help", "docs")
        self.assertEqual(code, 0, err)
        _, files, _ = run("help", "files")
        self.assertEqual(out, files)


if __name__ == "__main__":
    unittest.main()
