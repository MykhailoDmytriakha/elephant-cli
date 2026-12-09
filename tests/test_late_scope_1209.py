"""A feedback of 2026-12-09: `phase open N` warned «opened without the owner's agreed scope»; `phase close N` followed;
then `phase agree N` with the owner's words — said before the work began, written late — was refused «phase N is closed
— its scope is history», and the closed line kept «scope not agreed by the owner». The agree on a phase closed with that
mark goes to the journal, and the mark becomes the truth of the record: agreed, recorded after close.
"""
import os
import tempfile
import unittest
from pathlib import Path

from tests.test_commands import run

MARK, LATE = "scope not agreed by the owner", "scope agreed by the owner, recorded after close"


class LateAgree(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = os.getcwd()
        os.chdir(self.tmp.name)
        self.saved = {k: os.environ.get(k) for k in ("EL_HINTS", "EL_SESSION", "EL_TWO_HANDS", "EL_CASE")}
        os.environ.pop("EL_CASE", None)
        os.environ.update(EL_HINTS="0", EL_SESSION="late1209", EL_TWO_HANDS="1")
        run("case", "new", "sample", "--goal", "Prepare a note")
        run("phase", "plan", "1", "Draft", "--goal", "Draft it [owner]")
        run("phase", "open", "1", "Draft")
        run("todo", "add", "1", "Write it", "--expect", "[owner]")
        code, out, err = run("todo", "done", "1.1", "owner", "the owner: it is fine")
        self.assertEqual(code, 0, out + err)
        code, out, err = run("phase", "close", "1", "Drafted")
        self.assertEqual(code, 0, out + err)
        self.case = next(p for p in (Path(self.tmp.name) / ".cases").iterdir() if p.is_dir())

    def tearDown(self):
        os.chdir(self.old)
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def text(self, name):
        return (self.case / name).read_text(encoding="utf-8")

    def test_the_reports_acceptance(self):
        self.assertIn(MARK, self.text("TODO.md"))
        code, out, err = run("phase", "agree", "1", "the owner on 12-08: yes, draft it")
        self.assertEqual(code, 0, out + err)
        self.assertIn("recorded after close", out)
        for name in ("TODO.md", "phases/1-draft.md"):
            self.assertNotIn(MARK, self.text(name), name)
            self.assertIn(LATE, self.text(name), name)
        journal = self.text("JOURNAL.md")
        self.assertIn("объём фазы 1 утверждён владельцем: «the owner on 12-08: yes, draft it» (записано после закрытия)", journal)
        self.assertEqual(run("check")[0], 0)

    def test_a_closed_phase_without_the_mark_keeps_its_history(self):
        code, out, err = run("phase", "agree", "1", "first")
        self.assertEqual(code, 0, out + err)
        code, out, err = run("phase", "agree", "1", "second")
        self.assertEqual(code, 4, out + err)
        self.assertIn("its scope is history", err)


class TheMarkIsElsNotAQuote(unittest.TestCase):  # Codex acceptance, 2026-12-09: the closer's words quoted the mark
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = os.getcwd()
        os.chdir(self.tmp.name)
        self.saved = {k: os.environ.get(k) for k in ("EL_HINTS", "EL_SESSION", "EL_TWO_HANDS", "EL_CASE")}
        os.environ.pop("EL_CASE", None)
        os.environ.update(EL_HINTS="0", EL_SESSION="late1209", EL_TWO_HANDS="1")
        run("case", "new", "sample", "--goal", "Prepare a note")
        run("phase", "plan", "1", "Draft", "--goal", "Draft it [owner]")
        run("phase", "open", "1", "Draft")
        run("todo", "add", "1", "Write it", "--expect", "[owner]")
        run("todo", "done", "1.1", "owner", "the owner: it is fine")
        self.case = next(p for p in (Path(self.tmp.name) / ".cases").iterdir() if p.is_dir())

    tearDown = LateAgree.tearDown
    text = LateAgree.text

    def close(self, words="Drafted"):
        code, out, err = run("phase", "close", "1", words)
        self.assertEqual(code, 0, out + err)

    def test_close_words_that_hold_the_mark_are_refused(self):  # rounds 1–4: el reserves its words instead of parsing them
        before = self.text("TODO.md")
        code, out, err = run("phase", "close", "1", f'Example: "{MARK}" was quoted')
        self.assertEqual(code, 2, out + err)
        self.assertIn("is el's own word on a closed phase's line", err)
        self.assertEqual(self.text("TODO.md"), before, "nothing was written")

    def test_a_restate_that_holds_the_mark_is_refused(self):
        self.close()
        before = self.text("TODO.md")
        code, out, err = run("phase", "close", "1", f"Example · {LATE}")
        self.assertEqual(code, 2, out + err)
        self.assertEqual(self.text("TODO.md"), before)

    def test_every_word_el_reads_the_line_by_is_reserved(self):  # Codex acceptance, round 10: the class, not the case
        for words in ("снято: фото фасада", "Снято:  с повтором", "API green · acceptance: 2 of 2",
                      f"Example · {LATE}"):
            before = self.text("TODO.md")
            code, out, err = run("phase", "close", "1", words)
            self.assertEqual(code, 2, f"{words!r}: {out + err}")
            self.assertEqual(self.text("TODO.md"), before, words)
        self.close()
        code, out, err = run("phase", "close", "1", "снято: позже")  # the restate door is the same door
        self.assertEqual(code, 2, out + err)

    def test_an_item_title_that_reads_like_a_proof(self):  # Codex acceptance, round 21: «— run: printf ok» in the title
        os.environ["EL_SESSION"] = "late1209"
        run("phase", "plan", "2", "Smoke", "--goal", "smoke [run: printf]")
        self.close()  # phase 1 closed; open phase 2 under two hands, without the owner's scope
        self.assertEqual(run("phase", "open", "2", "Smoke")[0], 0)
        self.assertEqual(run("todo", "add", "2", "Smoke check — run: printf ok", "--expect", "[run: printf]")[0], 0)
        self.assertEqual(run("todo", "done", "2.1", "run:printf ok → ok", "Smoke check passed")[0], 0)
        os.environ["EL_SESSION"] = "hand1209"
        self.assertEqual(run("todo", "accept", "2.1", "--by", "subagent", "--run", "printf ok → ok", "Repeated")[0], 0)
        os.environ["EL_SESSION"] = "late1209"
        self.assertEqual(run("phase", "close", "2", "Report checked")[0], 0)
        code, out, err = run("phase", "agree", "2", "Owner approved before work")
        self.assertEqual(code, 0, out + err)
        self.assertIn(LATE, self.text("TODO.md"))

    def test_a_tab_inside_the_words_is_read_as_it_will_be_stored(self):  # Codex acceptance, round 5
        code, out, err = run("phase", "close", "1", "Drafted · scope\tnot agreed by the owner")
        self.assertEqual(code, 2, out + err)
        self.assertIn("the same call in other words", err)

    def test_the_owner_waits_line_follows_the_late_agree(self):  # Codex acceptance, round 2
        self.close()
        code, out, err = run("done", "Notes ready")
        self.assertEqual(code, 0, out + err)
        self.assertIn("closed without your scope", self.text("README.md"))
        code, out, err = run("phase", "agree", "1", "Owner confirmed earlier")
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("closed without your scope", self.text("README.md"))

    def test_a_cancel_reason_that_ends_with_the_words_is_no_mark(self):  # Codex acceptance, round 2
        run("phase", "plan", "2", "Spare", "--goal", "spare")
        code, out, err = run("phase", "cancel", "2", f"Historical reason · {MARK}")
        self.assertEqual(code, 0, out + err)
        before = self.text("TODO.md")
        code, out, err = run("phase", "agree", "2", "Owner confirmed earlier")
        self.assertEqual(code, 4, out + err)
        self.assertEqual(self.text("TODO.md"), before)


class TheMarkIsReadFromTheRecord(unittest.TestCase):  # Codex acceptance, round 3: the rule's state now decided the mark
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = os.getcwd()
        os.chdir(self.tmp.name)
        self.saved = {k: os.environ.get(k) for k in ("EL_HINTS", "EL_SESSION", "EL_TWO_HANDS", "EL_CASE")}
        os.environ.pop("EL_CASE", None)
        os.environ.update(EL_HINTS="0", EL_SESSION="late1209")

    tearDown = LateAgree.tearDown
    text = LateAgree.text

    def start(self, two: str):
        os.environ["EL_TWO_HANDS"] = two
        run("case", "new", "sample", "--goal", "Prepare a note")
        run("phase", "plan", "1", "Draft", "--goal", "Draft it [owner]")
        run("phase", "open", "1", "Draft")
        run("todo", "add", "1", "Write it", "--expect", "[owner]")
        code, out, err = run("todo", "done", "1.1", "owner", "the owner: it is fine")
        self.assertEqual(code, 0, out + err)
        self.case = next(p for p in (Path(self.tmp.name) / ".cases").iterdir() if p.is_dir())

    def test_a_rule_dropped_after_the_close_keeps_els_mark_liftable(self):
        self.start("1")
        self.assertEqual(run("phase", "close", "1", "Drafted")[0], 0)
        os.environ["EL_TWO_HANDS"] = "0"
        code, out, err = run("readme", "drop", "context", "1")  # the rule is the one bullet of Context
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("rule: two hands", self.text("README.md"))
        code, out, err = run("phase", "agree", "1", "Owner agreed before work")
        self.assertEqual(code, 0, out + err)
        self.assertIn(LATE, self.text("TODO.md"))

    def test_a_close_without_the_rule_carries_no_mark_even_if_the_rule_comes_later(self):
        self.start("0")
        self.assertEqual(run("phase", "close", "1", "Drafted")[0], 0)
        run("readme", "add", "context", "rule: two hands — the owner agrees each phase's scope, a fresh session accepts each done item")
        before = self.text("TODO.md")
        code, out, err = run("phase", "agree", "1", "Owner confirmed")
        self.assertEqual(code, 4, out + err)
        self.assertEqual(self.text("TODO.md"), before)


class AnOlderElsWords(unittest.TestCase):  # Codex acceptance, round 11: the closer's words are asked where they are kept
    setUp = TheMarkIsReadFromTheRecord.setUp
    tearDown = LateAgree.tearDown
    text = LateAgree.text
    start = TheMarkIsReadFromTheRecord.start

    def close_as_an_older_el(self, words):
        from unittest import mock
        from elephant import commands
        with mock.patch.object(commands, "_own_words_refusal", lambda *a, **k: None):  # an older el took any words
            code, out, err = run("phase", "close", "1", words)
        self.assertEqual(code, 0, out + err)

    def test_words_that_imitate_els_count_and_mark_stay_as_written(self):
        self.start("0")
        for words in (f"Drafted · acceptance: 1 of 1 done accepted — another session 2 · {MARK}",
                      f"Drafted · acceptance: 1 of 1 done accepted — elsewhere 1 · {MARK}"):
            self.tearDown()
            self.setUp()
            self.start("0")
            self.close_as_an_older_el(words)
            before = self.text("TODO.md"), self.text("phases/1-draft.md")
            code, out, err = run("phase", "agree", "1", "Owner confirmed earlier")
            self.assertEqual(code, 4, f"{words!r}: {out + err}")
            self.assertEqual((self.text("TODO.md"), self.text("phases/1-draft.md")), before)

    def test_a_quote_and_els_own_mark_on_one_line(self):  # Codex acceptance, round 12: counted, not found
        self.start("1")
        self.close_as_an_older_el(f"The screen displayed {MARK} during testing")
        code, out, err = run("done", "Portal report ready")
        self.assertEqual(code, 0, out + err)
        self.assertIn("closed without your scope", self.text("README.md"), "el's own mark is still waiting for the owner")
        code, out, err = run("phase", "agree", "1", "The owner approved the scope before work")
        self.assertEqual(code, 0, out + err)
        for name in ("TODO.md", "phases/1-draft.md"):
            self.assertIn(f"The screen displayed {MARK} during testing", self.text(name), "the quote stays as written")
            self.assertIn(LATE, self.text(name))

    def test_a_restate_keeps_the_closers_tail_and_it_is_still_the_closers(self):  # Codex acceptance, round 13
        self.start("0")
        self.close_as_an_older_el(f"Copied example · acceptance: 1 of 1 done accepted · {MARK}")
        self.assertEqual(run("phase", "agree", "1", "Owner confirmed earlier")[0], 4)
        code, out, err = run("phase", "close", "1", "Updated example")
        self.assertEqual(code, 0, out + err)
        before = self.text("TODO.md")
        code, out, err = run("phase", "agree", "1", "Owner confirmed earlier")
        self.assertEqual(code, 4, out + err)
        self.assertEqual(self.text("TODO.md"), before)

    def test_a_cut_written_in_capitals_is_cut_as_the_restate_cuts(self):  # Codex acceptance, round 14
        self.start("1")
        self.close_as_an_older_el(f"Reviewed · ACCEPTANCE: {MARK}")
        self.assertEqual(run("phase", "close", "1", "Updated")[0], 0)
        self.assertEqual(run("done", "Note ready")[0], 0)
        self.assertIn("closed without your scope", self.text("README.md"))
        code, out, err = run("phase", "agree", "1", "Owner confirmed earlier")
        self.assertEqual(code, 0, out + err)

    def test_a_wrapped_line_of_the_closers_words_that_begins_with_session(self):  # Codex acceptance, round 14
        self.start("0")
        self.close_as_an_older_el("Reviewed " * 13 + f"session: copied example · acceptance: 1 of 1 done accepted · {MARK}")
        self.assertEqual(run("phase", "close", "1", "Updated example")[0], 0)
        before = self.text("TODO.md")
        self.assertEqual(run("phase", "agree", "1", "Owner confirmed earlier")[0], 4)
        self.assertEqual(self.text("TODO.md"), before)

    def test_a_logged_phase_event_is_no_close(self):  # Codex acceptance, round 14
        self.start("1")
        self.close_as_an_older_el("Drafted")
        code, out, err = run("log", "--phase", "1", "PHASE", f"Проверка закрыта → screenshot quoted {MARK}")
        self.assertEqual(code, 0, out + err)
        code, out, err = run("phase", "agree", "1", "Owner confirmed earlier")
        self.assertEqual(code, 0, out + err)

    def test_an_agents_event_named_like_the_close_is_no_close(self):  # 74.5 — Codex acceptance, round 15
        self.start("1")
        self.close_as_an_older_el("Drafted")
        code, out, err = run("log", "--phase", "1", "PHASE", f"Draft закрыта по отчёту → screenshot quoted {MARK}")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(run("done", "Note ready")[0], 0)
        self.assertIn("closed without your scope", self.text("README.md"), "el's own mark still waits for the owner")
        code, out, err = run("phase", "agree", "1", "Owner confirmed before work")
        self.assertEqual(code, 0, out + err)
        self.assertIn(LATE, self.text("TODO.md"))

    def test_an_agents_event_in_the_close_form_before_the_close(self):  # 74.3 — Codex acceptance, round 16
        self.start("1")
        code, out, err = run("log", "--phase", "1", "PHASE", f"Draft закрыта → portal showed {MARK}")
        self.assertEqual(code, 0, out + err)
        self.close_as_an_older_el("Drafted")
        self.assertEqual(run("done", "Note ready")[0], 0)
        code, out, err = run("phase", "agree", "1", "Owner confirmed before work")
        self.assertEqual(code, 0, out + err)
        self.assertIn(LATE, self.text("TODO.md"))

    def test_an_agents_decision_in_the_restate_form(self):  # 74.5 — Codex acceptance, round 16
        self.start("1")
        self.close_as_an_older_el("Drafted")
        for words in (f"итог фазы 1 переписан: «X» → «Y» ref «{MARK}»", f"итог фазы 1 переписан: «X» → «{MARK}»"):
            code, out, err = run("log", "--phase", "1", "DECISION", words)
            self.assertEqual(code, 0, out + err)
        code, out, err = run("phase", "agree", "1", "Owner confirmed before work")
        self.assertEqual(code, 0, out + err)

    def test_a_look_alike_of_the_whole_line_logged_before_the_close(self):  # 74.5 — Codex acceptance, round 17
        self.start("1")
        code, out, err = run("log", "--phase", "1", "PHASE",
                             f"Draft закрыта → Drafted · acceptance: 1 of 1 done accepted — the owner's word 1 · {MARK}")
        self.assertEqual(code, 0, out + err)
        self.close_as_an_older_el("Drafted")
        code, out, err = run("phase", "agree", "1", "Approved before drafting")
        self.assertEqual(code, 0, out + err)

    def test_look_alikes_by_hand_do_not_hide_els_mark(self):  # 74.3 / 74.5 — Codex acceptance, rounds 17–18
        for steps in (
            # a restate look-alike copying the whole line with the words as they stood (round 17 — was named a boundary)
            [("close", "Drafted"), ("log", "DECISION", "итог фазы 1 переписан: «Drafted» → «Drafted · acceptance: 1 of 1 done "
                                   f"accepted — the owner's word 1 · {MARK}»")],
            # a close look-alike before, a restate look-alike between, the real restate after (round 18)
            [("log", "PHASE", f"Draft закрыта → Final draft · acceptance: 1 of 1 done accepted — the owner's word 1 · {MARK}"),
             ("close", "Board draft"), ("log", "DECISION", "итог фазы 1 переписан: «Board draft» → «Review draft»"),
             ("close", "Final draft")],
            # a close look-alike after, copying the whole TODO line with its link (round 19)
            [("close", "Board draft"), ("log", "PHASE", "Draft закрыта → Board draft · acceptance: 1 of 1 done accepted — "
                                         f"the owner's word 1 · {MARK} · 2026-12-09 · [phases/1-draft.md](phases/1-draft.md)")],
            # a close look-alike after, with the date (round 18)
            [("close", "Board draft"), ("log", "PHASE", f"Draft закрыта → Board draft · acceptance: 1 of 1 done accepted — "
                                         f"the owner's word 1 · {MARK} · 2026-12-09")]):
            self.tearDown()
            self.setUp()
            self.start("1")
            for step in steps:
                if step[0] == "close":
                    code, out, err = run("phase", "close", "1", step[1])
                else:
                    code, out, err = run("log", "--phase", "1", step[1], step[2])
                self.assertEqual(code, 0, f"{step}: {out + err}")
            code, out, err = run("phase", "agree", "1", "The owner agreed before drafting")
            self.assertEqual(code, 0, f"{steps}: {out + err}")
            self.assertIn(LATE, self.text("TODO.md"))

    def test_els_own_mark_is_still_lifted(self):
        self.start("1")
        self.close_as_an_older_el("Drafted")
        code, out, err = run("phase", "agree", "1", "Owner confirmed earlier")
        self.assertEqual(code, 0, out + err)
        self.assertIn(LATE, self.text("TODO.md"))


class TheMarksPlace(unittest.TestCase):  # the mark is found by drawing el's tail again from the phase's items
    def test_only_the_tail_el_drew(self):
        from elephant import commands
        tally = "1 of 1 done accepted — the owner's word 1"
        link = " · 2026-12-09 · [phases/1-draft.md](phases/1-draft.md)"
        self.assertIsNotNone(commands._scope_mark_at(f"Drafted · acceptance: {tally} · {MARK}{link}", tally))
        self.assertIsNotNone(commands._scope_mark_at(f"Drafted · acceptance: {tally} · {MARK}", tally))  # the phase file
        for line in (f"Drafted · {MARK} was an example{link}",                         # a quote mid-sentence (round 6)
                     f"Drafted example · {MARK}{link}",                                 # words that end with it (round 7)
                     f"Drafted · acceptance: pending · {MARK}{link}",                  # (round 8)
                     f"Drafted · acceptance: 1 of 1 done accepted elsewhere · {MARK}{link}",       # (round 9)
                     f"Imported · acceptance: 1 of 1 done accepted — elsewhere · {MARK}{link}",    # (round 10)
                     f"Drafted · acceptance: 1 of 1 done accepted — another session 2 · {MARK}{link}"):  # (round 11)
            self.assertIsNone(commands._scope_mark_at(line, tally), line)


if __name__ == "__main__":
    unittest.main()
