"""Batch 70 — thirteen reports of 2026-11-23…30, five classes where el said or drew what was not so.

1. A refusal's consequence spoke as a new wall (a report, 2026-11-29; on the maintainer's machine 44 of 176 refusals were
   «phase N does not exist yet», 44 of 44 after a refused open or plan of the same phase in the same session): the
   consequence names its cause, asks no «same wall K times», and says how a batch stops at the first refusal.
2. A promise el makes was kept at one door of many: «edit goal: there, the TODO line follows» held at 2 of 11 commands
   (2026-11-25); the link target was parsed in 9 places, all wrong the same way about `file.py:12` and `<path>`
   (2026-11-29: 17 of 17 «broken» links were live) and `el mv` cut them; archive/ was parking for 1 check of 4.
3. Refusals without the door that fits: a folder as `file:` (2026-11-27), `phase close --result` (2026-11-29), a bare
   `el log` (2026-11-29), a route folder `studies/[id]/page.tsx` in a goal (2026-11-30).
4. A write landed where it should not: `el onboarding` in a folder of projects (2026-11-29); `case new` moved the hand a
   subagent shares with its parent, unsaid (2026-11-30).
5. A proof file that only grows (2026-11-23, 11-29): the gate stands (the owner's rule of 2026-10-02 — an addition can
   take back what was proven, and 8 hex prove no beginning), and the door gets cheap: one command for all the items on
   the file, the «reads appended» said as a hint. A stray proof line has its door already: reopen, then done.

Every door a refusal prints is run here as printed — a printed command is checked by running it (2026-11-07)."""
import os
import re
import shlex
import subprocess
import tempfile
import unicodedata
from pathlib import Path

from elephant import grammar
from tests.test_commands import run
from tests.test_own_lines_1028 import Base


def _door(text: str, pattern: str) -> list:
    m = re.search(pattern, text)
    assert m, text
    return shlex.split(m.group(1))[1:]  # without the leading `el`


class CascadeNamesItsCause(Base):
    def test_the_reports_acceptance(self):  # a refused open, then the adds of the same batch
        code, _, err = run("phase", "open", "1", "Context and use cases", "--goal", "find the use cases")
        self.assertEqual(code, 2, err)
        texts = []
        for k in range(3):
            code, out, err = run("todo", "add", "1", f"item {k}")
            self.assertEqual(code, 4)
            texts.append(out + err)
        for t in texts:
            self.assertIn("phase 1 does not exist — this session el refused a `phase open 1` call", t)
            self.assertIn("4 words, 1–3 fit", t, "the cause, in its own words")
            self.assertNotIn("plan it first", t, "the door that misleads: the agent was opening the phase")
            self.assertNotIn("the same wall", t, "a consequence of a named refusal is no circling")
            self.assertIn("&& — no | between them", t)
        self.ok("phase", "open", "1", "Use cases", "--goal", "find the use cases")  # fix that call: the adds go through
        self.ok("todo", "add", "1", "item 0")

    def test_a_refused_plan_is_named_at_add_agree_and_note(self):
        long = "word " * 25
        code, _, _ = run("phase", "plan", "2", "Review", "--goal", long)
        self.assertEqual(code, 3)
        self.ok("phase", "open", "1", "Work", "--goal", "w")
        for argv in (("todo", "add", "2", "x"), ("phase", "agree", "2", "ok"), ("phase", "note", "2", "n")):
            code, out, err = run(*argv)
            self.assertEqual(code, 4, argv)
            self.assertIn("this session el refused a `phase plan 2` call", out + err, argv)
            self.assertIn("not planned: its goal", out + err, argv)

    def test_with_no_refusal_before_the_old_door_stands(self):
        self.ok("phase", "open", "1", "Work", "--goal", "w")
        code, out, err = run("todo", "add", "2", "x")
        self.assertEqual(code, 4)
        self.assertIn("phase 2 does not exist yet — plan it first", out + err)

    def test_case_new_teaches_the_chain_where_the_batch_is_born(self):
        out, _ = self.ok("case", "new", "second", "--goal", "g")
        self.assertIn("&& stops at a refusal (no | between", out)


class PhaseLineFollowsItsGoal(Base):
    def setUp(self):
        super().setUp()
        self.ok("phase", "open", "1", "Context", "--goal", "aaa goal")
        self.ok("todo", "add", "1", "read")
        self.pf = self.case() / "phases" / "1-context.md"

    def edit_goal(self, goal: str):
        text = self.pf.read_text(encoding="utf-8")
        self.pf.write_text(re.sub(r"(?m)^goal: .*$", f"goal: {goal}", text), encoding="utf-8")

    def line(self) -> str:
        return next(ln for ln in self.read("TODO.md").split("\n") if ln.startswith("- [ ] 1 "))

    def test_the_reports_acceptance(self):  # every README door redraws it; a view shows it drawn without writing
        for k, argv in enumerate((("order",), ("readme", "touch"), ("readme", "set", "next", "go on"))):
            self.edit_goal(f"goal {k}")
            self.ok(*argv)
            self.assertIn(f"— goal {k} ·", self.line(), argv)
        self.edit_goal("goal view")
        before = self.read("TODO.md")
        out, _ = self.ok("todo")
        self.assertIn("- [ ] 1 Context — goal view ·", out, "bare el todo draws it now")
        out, _ = self.ok("phase", "show", "1")
        self.assertIn("- [ ] 1 Context — goal view ·", out, "phase show draws it now")
        self.assertEqual(self.read("TODO.md"), before, "a view writes nothing")

    def test_a_second_redraw_writes_nothing(self):
        self.edit_goal("bbb goal")
        self.ok("order")
        path = self.case() / "TODO.md"
        stamp_before = path.stat().st_mtime_ns, path.read_bytes()
        self.ok("order")
        self.assertEqual((path.stat().st_mtime_ns, path.read_bytes()), stamp_before)


class OneReaderOfLinkTargets(Base):
    def setUp(self):
        super().setUp()
        docs = self.case() / "docs"
        docs.mkdir()
        (docs / "code.md").write_text("# code\nsummary: code\nl3\n", encoding="utf-8")
        absolute = (docs / "code.md").resolve()
        (docs / "refs.md").write_text(
            "# refs\nsummary: refs\n[a](code.md:3) [b](<code.md>) [c](code.md#x) [r](code.md:2-3)\n"
            f"[d]({absolute}:2) [t](tel:123) [u](https://host.example:8080/x) [w](missing.md:4)\n", encoding="utf-8")

    def broken(self) -> str:
        out, _ = self.ok("order")
        return next((ln for ln in out.split("\n") if "broken link" in ln), "")

    def test_the_reports_acceptance(self):  # a live :N and <path> are not broken; a dead one with :N is, named by its file
        line = self.broken()
        self.assertIn("1 broken link(s): docs/refs.md → missing.md", line)
        for live in ("code.md:3", "<code.md>", "code.md:2"):
            self.assertNotIn(live, line)

    def test_mv_carries_the_tail_and_the_form(self):
        self.ok("mv", "docs/code.md", "docs/code2.md")
        text = (self.case() / "docs" / "refs.md").read_text(encoding="utf-8")
        for new in ("[a](code2.md:3)", "[b](<code2.md>)", "[c](code2.md#x)", "[r](code2.md:2-3)", "[t](tel:123)",
                    "[u](https://host.example:8080/x)", "[w](missing.md:4)"):
            self.assertIn(new, text)
        self.assertIn("1 broken link(s)", self.broken(), "only the dead one stays")

    def test_one_owner_of_the_rule(self):  # a fix at one door is no fix of the class (2026-10-05, 2026-11-30)
        src = Path(__file__).resolve().parents[1] / "elephant"
        hits = [f"{p.name}:{i}" for p in src.glob("*.py") for i, ln in enumerate(p.read_text(encoding="utf-8").split("\n"), 1)
                if "a-z0-9+.-]*:" in ln]
        self.assertEqual(len(hits), 1, f"the URI-scheme check is order.link_parts's alone: {hits}")


class RefusalsWithTheirDoors(Base):
    def setUp(self):
        super().setUp()
        self.ok("phase", "open", "1", "Work", "--goal", "w")
        self.ok("todo", "add", "1", "red green")

    def test_a_folder_as_file_proof(self):
        rg = self.case() / "artifacts" / "redgreen"
        rg.mkdir(parents=True)
        for k in range(3):
            (rg / f"t{k}.out").write_text("ok\n", encoding="utf-8")
        code, out, err = run("todo", "done", "1.1", "file:artifacts/redgreen", "12 of 12 red→green")
        self.assertEqual(code, 3)
        self.assertIn("file:artifacts/redgreen is a folder — a file proof is one file", err)
        self.assertNotIn("no such file", err)
        (rg / "README.md").write_text("# outputs\n12 of 12\n", encoding="utf-8")
        code, out, err = run("todo", "done", "1.1", "file:artifacts/redgreen", "12 of 12 red→green")
        argv = _door(err, r"the one that shows it: (el todo done 1\.1 file:\S+ \"…\")")
        self.ok(*argv)  # the printed door runs as printed

    def test_close_takes_result(self):
        self.ok("todo", "done", "1.1", "run:make → OK", "built")
        code, out, err = run("phase", "close", "1", "--result", "a", "x")
        self.assertEqual(code, 2)
        self.assertIn("phase close got two summaries", err)
        self.ok("phase", "close", "1", "--result", "built and checked")
        self.assertIn("built and checked", self.read("TODO.md"))

    def test_a_usage_refusal_shows_the_action_called(self):
        code, out, err = run("phase", "close", "1", "x", "--zzz")
        self.assertEqual(code, 2)
        examples = [ln for ln in err.split("\n") if ln.startswith("    el ")]
        self.assertTrue(examples)
        self.assertTrue(all("el phase close" in ln for ln in examples), examples)

    def test_bare_log_shows_the_journal(self):
        self.ok("log", "DECISION", "chose the red-green run over a reading")
        out, _ = self.ok("log")
        self.assertIn("DECISION · chose the red-green run over a reading", out)
        self.assertTrue(out.rstrip().split("\n")[-1].startswith("write: el log DECISION"), out)
        code, _, err = run("log", "--phase", "1")
        self.assertEqual(code, 2)
        self.assertIn("bare el log shows the journal", err)

    def test_brackets_in_a_goal_are_text(self):
        self.ok("phase", "plan", "2", "Build", "--goal", "wire studies/[id]/page.tsx [run: jest → green]")
        todo = grammar.parse_todo(self.read("TODO.md"))
        self.assertFalse(todo.errors)
        self.assertIn("studies/[id]/page.tsx", todo.phase(2).summary)
        code, _, err = run("phase", "plan", "3", "Odd", "--goal", "x [fiel: y]")
        self.assertEqual(code, 2)
        self.assertIn("`[fiel: …]` is not a kind of proof", err)
        self.ok("readme", "add", "context", "the release is a [draft] for now")

    def test_brackets_in_expect_keep_older_el_reading(self):  # F22 of every el before 1.89.0 refuses `[id]` there
        code, _, err = run("todo", "expect", "1.1", "studies/[id]/page.tsx renders [run: jest → green]")
        self.assertEqual(code, 2)
        self.assertIn("reads as a proof slot to every el before 1.89.0", err)
        argv = _door(err, r"into a note: (el todo note 1\.1 \"…\")")
        self.ok(*argv[:-1], "studies/[id]/page.tsx")  # the door runs: the path goes into a note


class ParkingParks(Base):
    def test_the_reports_acceptance(self):
        think = self.case() / "think"
        think.mkdir()
        body = " ".join(f"word{k} alpha beta gamma" for k in range(40))
        (think / "a.md").write_text(f"# A\nsummary: arm A\n{body}\n", encoding="utf-8")
        (think / "b.md").write_text(f"# B\n{body}\n", encoding="utf-8")
        out, _ = self.ok("order")
        self.assertIn("park it: el mv <file> archive/", out)
        self.ok("mv", "think/b.md", "archive/")
        out, _ = self.ok("order")
        self.assertNotIn("archive/b.md", out)
        self.assertNotIn("archive/ —", out)


class OnboardingOnlyInAProject(Base):
    def test_the_reports_acceptance(self):
        other = tempfile.TemporaryDirectory()  # a folder of projects: no .cases/ above it, no git
        self.addCleanup(other.cleanup)
        outside = Path(other.name).resolve() / "projects"
        outside.mkdir()
        os.chdir(outside)
        code, out, err = run("onboarding")
        self.assertEqual(code, 4)
        self.assertIn("no project here", out + err)
        self.assertEqual(list(outside.iterdir()), [], "nothing was written")
        repo = outside / "app"
        repo.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        (repo / "src").mkdir()
        os.chdir(repo / "src")
        self.ok("onboarding")
        self.assertTrue((repo / "CLAUDE.md").exists(), "the block goes to the repository's root")


class HandMovedIsSaid(Base):
    def test_the_reports_acceptance(self):  # a subagent of the same session opens its own case
        out, _ = self.ok("case", "new", "grips", "--goal", "g")
        self.assertIn("hand: moved from", out)
        argv = _door(out, r"back: (el case use \S+)")
        self.ok(*argv)
        out, _ = self.ok()
        self.assertIn("case in hand: ", out)
        self.assertRegex(out, r"case in hand: \S*-shop")


class StrayProofAndAppendedProof(Base):
    def setUp(self):
        super().setUp()
        self.ok("phase", "open", "1", "Think", "--goal", "think")
        for k in range(3):
            self.ok("todo", "add", "1", f"asker {k}")
        self.log = self.case() / "think" / "log.md"
        self.log.parent.mkdir()
        self.log.write_text("# log\nsummary: think log\n## asker 1\n", encoding="utf-8")

    def test_a_stray_line_has_its_door(self):
        self.ok("todo", "done", "1.1", "run:make → OK", "built")
        out, err = self.ok("todo", "done", "1.1", "ref:note", "stray")
        argv = _door(out + err, r"nothing is lost: (el todo reopen 1\.1 \"which line and why\")")
        self.ok(*argv)
        self.ok("todo", "done", "1.1", "run:make → OK", "built")
        item = grammar.parse_todo(self.read("TODO.md")).phase(1).items[0]
        self.assertEqual([k for k, _ in item.evidence], ["run"])

    def test_an_appended_log_gets_one_door(self):
        self.ok("todo", "done", "1.1-1.3", "file:think/log.md", "askers passed")
        with self.log.open("a", encoding="utf-8") as f:
            f.write("## asker 2\nmore\n")
        code, out, err = run("phase", "close", "1", "done", "--reflect", "r", "--align", "a")
        self.assertEqual(code, 4, "the gate stands: an addition can take back what was proven")
        text = out + err
        self.assertIn("1.1, 1.2, 1.3 proof think/log.md changed since done", text)
        self.assertIn("it reads appended — the version done against as its first", text)
        argv = _door(text, r"with the words that stand: (el todo done 1\.1, 1\.2, 1\.3 file:think/log\.md \S+ \S+) \(one")
        out, _ = self.ok(*argv)  # one command — the three share their words, and the words stand
        self.assertIn("new version recorded: 1.1, 1.2, 1.3", out)
        for it in grammar.parse_todo(self.read("TODO.md")).phase(1).items:
            self.assertEqual(it.result, "askers passed", "each item keeps its own result")


class NamesInEveryNormalForm(Base):
    def test_a_decomposed_name_makes_the_same_folder(self):
        self.ok("case", "new", unicodedata.normalize("NFD", "Свойства"), "--goal", "g")
        names = [p.name for p in (Path(self.tmp.name) / ".cases").iterdir()]
        self.assertTrue(any(n.endswith("-svoystva") for n in names), names)


class SecondHandRound1(Base):
    """The edges the second hand (Codex, acceptance of 1.89.0) brought back, each run as it printed it."""

    def setUp(self):
        super().setUp()
        self.ok("phase", "open", "1", "Work", "--goal", "w")
        self.docs = self.case() / "docs"
        self.docs.mkdir()

    def test_a_literal_colon_name_follows_a_move(self):
        (self.docs / "a:1.md").write_text("# a\nsummary: colon\n", encoding="utf-8")
        (self.docs / "whole.md:7").write_text("x\n", encoding="utf-8")
        (self.docs / "refs.md").write_text("# r\nsummary: refs\n[c](a:1.md) [w](whole.md:7)\n", encoding="utf-8")
        self.ok("mv", "docs/a:1.md", "docs/colon.md")
        self.ok("mv", "docs/whole.md:7", "docs/whole.md")
        text = (self.docs / "refs.md").read_text(encoding="utf-8")
        self.assertIn("[c](colon.md)", text)
        self.assertIn("[w](whole.md)", text)

    def test_relink_with_a_cited_line_reads_the_file(self):
        (self.docs / "new.py").write_text("x\n", encoding="utf-8")
        (self.docs / "refs.md").write_text("# r\nsummary: refs\n[x](old.py:12) [y](old.py:30)\n", encoding="utf-8")
        out, _ = self.ok("relink", "docs/old.py:12", "docs/new.py")
        self.assertIn("read as docs/old.py", out)
        text = (self.docs / "refs.md").read_text(encoding="utf-8")
        self.assertIn("[x](new.py:12)", text)
        self.assertIn("[y](new.py:30)", text)

    def test_the_folder_door_names_only_a_file_el_takes(self):
        linked = self.case() / "artifacts" / "linked"
        linked.mkdir(parents=True)
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        target = Path(outside.name) / "result.out"
        target.write_text("ok\n", encoding="utf-8")
        (linked / "result.out").symlink_to(target)
        self.ok("todo", "add", "1", "check")
        code, _, err = run("todo", "done", "1.1", "file:artifacts/linked", "checked")
        self.assertEqual(code, 3)
        self.assertIn("this folder holds no file", err, "the outside link is no proof, and no door names it")

    def test_a_code_span_of_two_backticks_is_an_example(self):
        (self.docs / "old.py").write_text("x\n", encoding="utf-8")
        (self.docs / "refs.md").write_text("# r\nsummary: refs\n``see `x` [d](never.md) and [q](old.py:12)``\n",
                                           encoding="utf-8")
        out, _ = self.ok("order")
        self.assertNotIn("never.md", out)
        self.ok("mv", "docs/old.py", "docs/new.py")
        self.assertIn("[q](old.py:12)", (self.docs / "refs.md").read_text(encoding="utf-8"), "an example is not rewritten")

    def test_the_hand_back_chain_runs_as_printed(self):
        out, _ = self.ok("case", "new", "grips", "--goal", "g")
        argv = shlex.split(re.search(r"names its case on each call: (el case use \S+ && el --case=\S+)", out).group(1))
        first, second = argv[:argv.index("&&")], argv[argv.index("&&") + 1:]
        self.ok(*first[1:])
        self.ok(*second[1:])

    def test_a_plan_without_a_name_keeps_its_phase_and_goal(self):
        code, _, err = run("phase", "plan", "2", "--goal", "g2")
        self.assertEqual(code, 2)
        self.assertIn("el phase plan 2 \"Name\" --goal g2", err)

    def test_expect_says_where_a_bracketed_path_goes(self):
        self.ok("todo", "add", "1", "wire it")
        code, _, err = run("todo", "expect", "1.1", "[Run: x]")
        self.assertEqual(code, 2)
        self.assertIn("kinds are lowercase: [run: …]", err)
        self.assertIn("a path or a word in brackets goes into a note: el todo note 1.1", err)
        self.assertNotIn("pass as they are", err)

    def test_check_asks_no_links_line_for_parking(self):
        (self.case() / "archive").mkdir()
        (self.case() / "archive" / "old.md").write_text("# old\n", encoding="utf-8")
        _, err = self.ok("check")
        self.assertNotIn("folder archive/", err)


class OneDoorAcrossVersions(Base):
    def test_items_done_on_two_versions_get_one_door(self):
        self.ok("phase", "open", "1", "Think", "--goal", "think")
        for k in range(3):
            self.ok("todo", "add", "1", f"asker {k}")
        log = self.case() / "think" / "log.md"
        log.parent.mkdir()
        log.write_text("# log\nsummary: think log\n## asker 1\n", encoding="utf-8")
        self.ok("todo", "done", "1.1", "file:think/log.md", "asker 1 passed")
        with log.open("a", encoding="utf-8") as f:
            f.write("## asker 2\n")
        self.ok("todo", "done", "1.2-1.3", "file:think/log.md", "askers 1–2 passed")  # 1.1 on v1, 1.2–1.3 on v2
        with log.open("a", encoding="utf-8") as f:
            f.write("## asker 3\n")
        code, out, err = run("phase", "close", "1", "done", "--reflect", "r", "--align", "a")
        self.assertEqual(code, 4)
        line = next(ln for ln in (out + err).split("\n") if "think/log.md changed since done" in ln)
        self.assertEqual(line.count("think/log.md changed since done"), 1, "one line for the file, whatever each was done on")
        doors = re.findall(r'el todo done [\d., ]+ file:think/log\.md "[^"]*"', line)
        self.assertEqual(len(doors), 2, line)  # two results, two sets of words — neither overwritten (Codex, round 4)
        for door in doors:
            self.ok(*shlex.split(door)[1:])
        self.ok("phase", "close", "1", "done", "--reflect", "r", "--align", "a")


class SecondHandRound2(Base):
    """The edges of the second round of acceptance (Codex, 2026-11-30), each run as printed."""

    def setUp(self):
        super().setUp()
        self.ok("phase", "open", "1", "Work", "--goal", "w")
        self.docs = self.case() / "docs"
        self.docs.mkdir()

    def test_a_literal_name_beside_its_cut_stays_put(self):
        (self.docs / "a.md").write_text("# a\nsummary: a\n", encoding="utf-8")
        (self.docs / "a.md:7").write_text("x\n", encoding="utf-8")
        (self.docs / "refs.md").write_text("# r\nsummary: refs\n[literal](a.md:7)\n", encoding="utf-8")
        self.ok("mv", "docs/a.md", "docs/moved.md")
        self.assertIn("[literal](a.md:7)", (self.docs / "refs.md").read_text(encoding="utf-8"))

    def test_fences_and_long_spans_are_examples(self):
        (self.docs / "example.py").write_text("x\n", encoding="utf-8")
        body = ("# r\nsummary: refs\n``multi\n[a](missing-inline.py) [b](example.py:1)``\n````\n```\n[c](missing-two.py)\n"
                "````\n~~~\n[d](missing-tilde.py) [e](example.py:2)\n~~~\n")
        (self.docs / "refs.md").write_text(body, encoding="utf-8")
        out, _ = self.ok("order")
        self.assertNotIn("missing-", out)
        self.ok("mv", "docs/example.py", "docs/example-new.py")
        self.assertEqual((self.docs / "refs.md").read_text(encoding="utf-8"), body, "examples keep their text")

    def test_a_goal_that_starts_with_a_dash_runs_as_printed(self):
        code, _, err = run("phase", "plan", "2", "--goal=-rollout")
        self.assertEqual(code, 2)
        argv = shlex.split(re.search(r"`(el phase plan 2 \"Name\" --goal=\S+)`", err).group(1))
        self.ok(*argv[1:])

    def test_bare_log_reads_a_closed_case(self):
        self.ok("log", "DECISION", "kept for the record")
        self.ok("case", "cancel", "archive the case")
        out, _ = self.ok("log")
        self.assertIn("kept for the record", out)

    def test_el_case_set_gives_one_destination(self):
        os.environ["EL_CASE"] = self.case().name
        self.addCleanup(os.environ.pop, "EL_CASE", None)
        out, _ = self.ok("case", "new", "second", "--goal", "g")
        self.assertIn("bare commands go to", out)
        self.assertNotIn("hand: moved from", out, "one line names the destination")

    def test_a_stray_line_in_a_range_names_every_item(self):
        for k in range(3):
            self.ok("todo", "add", "1", f"item {k}")
        self.ok("todo", "done", "1.1-1.3", "run:make → OK", "built")
        out, err = self.ok("todo", "done", "1.1-1.3", "ref:note", "stray")
        argv = _door(out + err, r"nothing is lost: (el todo reopen 1\.1-1\.3 \"which line and why\")")
        self.ok(*argv)

    def test_an_old_version_without_a_last_line_break_reads_appended(self):
        for k in range(2):
            self.ok("todo", "add", "1", f"asker {k}")
        log = self.case() / "think" / "log.txt"
        log.parent.mkdir()
        log.write_text("summary: log\nasker 1", encoding="utf-8")
        self.ok("todo", "done", "1.1-1.2", "file:think/log.txt", "askers passed")
        log.write_text("summary: log\nasker 1\nasker 2\n", encoding="utf-8")
        code, out, err = run("phase", "close", "1", "done", "--reflect", "r", "--align", "a")
        self.assertEqual(code, 4)
        self.assertIn("it reads appended", out + err)

    def test_check_groups_by_the_version_now(self):
        for k in range(3):
            self.ok("todo", "add", "1", f"asker {k}")
        log = self.case() / "think" / "log.md"
        log.parent.mkdir()
        log.write_text("# log\nsummary: log\n## 1\n", encoding="utf-8")
        self.ok("todo", "done", "1.1", "file:think/log.md", "one")
        with log.open("a", encoding="utf-8") as f:
            f.write("## 2\n")
        self.ok("todo", "done", "1.2-1.3", "file:think/log.md", "two")
        with log.open("a", encoding="utf-8") as f:
            f.write("## 3\n")
        code, out, err = run("check")
        f20 = [ln for ln in (out + err).split("\n") if "F20" in ln and "think/log.md" in ln]
        self.assertEqual(len(f20), 1, f20)
        self.assertIn("1.1, 1.2, 1.3", f20[0])


class SecondHandRound3(Base):
    """The edges of the third round of acceptance (Codex, 2026-11-30) — every printed command run as printed."""

    def setUp(self):
        super().setUp()
        self.ok("phase", "open", "1", "Work", "--goal", "w")
        self.docs = self.case() / "docs"
        self.docs.mkdir()

    def test_a_multiline_goal_retry_keeps_the_goal(self):
        code, _, err = run("phase", "plan", "10", "--goal", "line one\nline two")
        self.assertEqual(code, 2)
        argv = shlex.split(re.search(r"`(el phase plan 10 \"Name\" --goal [^`]+)`", err).group(1))
        self.ok(*argv[1:])
        todo = grammar.parse_todo(self.read("TODO.md"))
        self.assertIn("line one line two", todo.phase(10).summary)

    def test_a_colon_name_in_a_summary_is_rebased(self):
        (self.docs / "a:1.md").write_text("# a\nsummary: colon\n", encoding="utf-8")
        (self.docs / "links.md").write_text("# l\nsummary: see [on disk](a:1.md)\n", encoding="utf-8")
        self.ok("order")
        self.assertIn("[on disk](docs/a:1.md)", self.read("README.md"))

    def test_an_open_fence_and_an_escaped_backtick(self):
        (self.docs / "code.py").write_text("x\n", encoding="utf-8")
        body = "# r\nsummary: refs\nRand \\` [live](code.py:2) `\n~~~python\n[ghost](ghost-in-fence.py) [code](code.py:12:4)\n"
        (self.docs / "refs.md").write_text(body, encoding="utf-8")
        out, _ = self.ok("order")
        self.assertNotIn("ghost-in-fence", out)
        self.ok("mv", "docs/code.py", "docs/moved.py")
        text = (self.docs / "refs.md").read_text(encoding="utf-8")
        self.assertIn("[live](moved.py:2)", text, "an escaped backtick opens no code span")
        self.assertIn("[code](code.py:12:4)", text, "a fence left open runs to the end")

    def test_phase_show_finds_its_line_in_the_drawn_body(self):
        self.ok("todo", "add", "1", "first")
        path = self.case() / "phases" / "1-work.md"
        path.write_text(path.read_text(encoding="utf-8").replace("goal: w", "goal: After"), encoding="utf-8")
        for argv in (("phase", "show", "1"), ("todo", "show", "1")):
            out, _ = self.ok(*argv)
            self.assertIn("- [ ] 1 Work — After", out, argv)
            self.assertIn("1.1 first", out, argv)

    def test_a_name_with_a_trailing_space_gets_no_ready_door(self):
        out_dir = self.case() / "artifacts" / "output"
        out_dir.mkdir(parents=True)
        (out_dir / "report.md ").write_text("# r\n", encoding="utf-8")
        self.ok("todo", "add", "1", "check")
        code, _, err = run("todo", "done", "1.1", "file:artifacts/output", "verified")
        self.assertEqual(code, 3)
        self.assertNotIn("the one that shows it:", err)
        self.assertIn("name the one that shows the outcome", err)

    def test_an_ambiguous_el_case_is_said_so(self):
        self.ok("case", "new", "alpha", "--goal", "a")
        os.environ["EL_CASE"] = "alpha"
        self.addCleanup(os.environ.pop, "EL_CASE", None)
        out, _ = self.ok("case", "new", "beta alpha", "--goal", "b")
        self.assertIn("no longer picks one case", out)
        self.assertNotIn("bare commands go to alpha,", out)

    def test_changed_proofs_across_phases_get_a_door_per_phase(self):
        self.ok("todo", "add", "1", "one")
        log = self.case() / "archive" / "log.txt"
        log.parent.mkdir()
        log.write_text("rows\n", encoding="utf-8")
        self.ok("todo", "done", "1.1", "file:archive/log.txt", "rows checked")
        self.ok("phase", "plan", "2", "Next", "--goal", "n")
        self.ok("todo", "add", "2", "two")
        self.ok("todo", "done", "2.1", "file:archive/log.txt", "rows checked")
        with log.open("a", encoding="utf-8") as f:
            f.write("more\n")
        out, _ = self.ok("order")
        doors = re.findall(r"this version is the proof: (el todo done \S+ file:archive/log\.txt \"what this version is\")", out)
        self.assertEqual(len(doors), 2, out)
        for door in doors:
            self.ok(*shlex.split(door)[1:])
        self.assertNotIn("1.1, 2.1", out)

    def test_a_mixed_range_names_the_stray_line_too(self):
        self.ok("todo", "add", "1", "a")
        self.ok("todo", "add", "1", "b")
        self.ok("todo", "done", "1.1", "run:make → OK", "built")
        out, err = self.ok("todo", "done", "1.1-1.2", "ref:note", "mixed")
        argv = _door(out + err, r"nothing is lost: (el todo reopen 1\.1 \"which line and why\")")
        self.ok(*argv)


class SecondHandRound4(Base):
    """The edges of the fourth round of acceptance (Codex, 2026-11-30)."""

    def setUp(self):
        super().setUp()
        self.ok("phase", "open", "1", "Work", "--goal", "w")
        self.docs = self.case() / "docs"
        self.docs.mkdir()

    def test_a_plan_refused_before_its_case_was_read_is_named(self):
        from elephant import store  # a fresh session: the trace refusal came before any case was read (Codex, round 4)
        store.record_wall(["phase", "plan", "2", "Next", "--goal", "a  b"], 2, "el: ERROR [exit 2] text not written: a double "
                          "space", case=None, call={"cmd": "phase", "action": "plan", "target": "2"})
        code, out, err = run("todo", "add", "2", "after failure")
        self.assertEqual(code, 4)
        self.assertIn("before it read the case", out + err)
        code, out, err = run("todo", "add", "2", "after failure")
        self.assertNotIn("the same wall", out + err)

    def test_a_dash_goal_survives_the_name_refusal(self):
        code, _, err = run("phase", "plan", "7", "Too Many Phase Words", "--goal=-rollout")
        self.assertEqual(code, 2)
        argv = shlex.split(re.search(r"(el phase plan 7 '<English name>' --goal=\S+)", err).group(1))
        argv[4] = "Rollout"
        self.ok(*argv[1:])

    def test_a_tilde_fence_is_not_closed_by_a_backtick_line(self):
        (self.docs / "code.py").write_text("x\n", encoding="utf-8")
        body = "# r\nsummary: refs\n~~~markdown\n~~~`\n[ghost](ghost.py) [inside](code.py:12:4)\n~~~\n"
        (self.docs / "refs.md").write_text(body, encoding="utf-8")
        out, _ = self.ok("order")
        self.assertNotIn("ghost.py", out)
        self.ok("mv", "docs/code.py", "docs/moved.py")
        self.assertEqual((self.docs / "refs.md").read_text(encoding="utf-8"), body)

    def test_a_goal_the_todo_line_cannot_carry_fails_no_write(self):
        path = self.case() / "phases" / "1-work.md"
        path.write_text(path.read_text(encoding="utf-8").replace("goal: w", "goal: Document the pause — hold: requested"),
                        encoding="utf-8")
        _, err = self.ok("readme", "touch")
        self.assertIn("TODO not refreshed", err)
        self.ok("readme", "set", "next", "check output")

    def test_a_folder_door_needs_a_name_a_link_holds(self):
        quirk = self.case() / "artifacts" / "quirk"
        quirk.mkdir(parents=True)
        (quirk / "x).txt").write_text("ok\n", encoding="utf-8")
        self.ok("todo", "add", "1", "check")
        code, _, err = run("todo", "done", "1.1", "file:artifacts/quirk", "verified")
        self.assertEqual(code, 3)
        self.assertNotIn("the one that shows it:", err)

    def test_bare_log_refuses_an_empty_phase_too(self):
        code, _, err = run("log", "--phase=")
        self.assertEqual(code, 2)
        self.assertIn("bare el log shows the journal", err)

    def test_examples_are_filtered_only_by_the_word_after_the_command(self):
        code, _, err = run("phase", "--result", "open", "close", "1", "summary", "--zzz")
        self.assertEqual(code, 2)
        self.assertIn("examples:", err)  # no guess past a flag: the whole list, not open's

    def test_a_stray_line_under_a_done_parent(self):
        self.ok("todo", "add", "1", "parent")
        self.ok("todo", "add", "1.1", "child")
        self.ok("todo", "done", "1.1.1", "run:make → OK", "built")
        self.ok("todo", "done", "1.1", "run:make → OK", "built")
        out, err = self.ok("todo", "done", "1.1.1", "ref:mistake", "stray")
        m = re.search(r"nothing is lost: (el todo reopen 1\.1 \"a sub-item goes back\") && (el todo reopen 1\.1\.1 \"which line and why\")",
                      out + err)
        self.assertTrue(m, out + err)
        self.ok(*shlex.split(m.group(1))[1:])
        self.ok(*shlex.split(m.group(2))[1:])

    def test_a_root_case_named_with_a_dash_gets_a_runnable_way_back(self):
        other = tempfile.TemporaryDirectory()
        self.addCleanup(other.cleanup)
        root = Path(other.name).resolve() / "--scratch"
        root.mkdir()
        os.chdir(root)
        self.ok("case", "new", "--root", "--goal", "root goal")
        out, _ = self.ok("case", "new", "child", "--goal", "c")
        m = re.search(r"names its case on each call: (el case use .+?) && (el --case=\S+)", out)
        self.assertTrue(m, out)
        self.ok(*shlex.split(m.group(1))[1:])
        out, _ = self.ok("log", "DECISION", "which journal got this")
        self.assertIn("which journal got this", (root / "JOURNAL.md").read_text(encoding="utf-8"))


class SecondHandRound5(Base):
    """The edges of the fifth round of acceptance (Codex, 2026-11-30)."""

    def setUp(self):
        super().setUp()
        self.ok("phase", "open", "1", "Work", "--goal", "w")
        self.docs = self.case() / "docs"
        self.docs.mkdir()

    def test_a_call_that_named_another_case_is_not_this_ones(self):
        code, _, _ = run("phase", "plan", "4", "Review", "--goal", "a  b", "--case", "no-such-case")
        self.assertEqual(code, 2)
        code, out, err = run("phase", "agree", "4", "agreed")
        self.assertEqual(code, 4)
        self.assertNotIn("el refused", out + err)

    def test_a_blockquoted_fence_is_an_example(self):
        (self.docs / "code.py").write_text("x\n", encoding="utf-8")
        body = "# r\nsummary: refs\n> ~~~\n> [quoted](code.py:12:4) [x](no-such.py)\n> ~~~\n"
        (self.docs / "refs.md").write_text(body, encoding="utf-8")
        out, _ = self.ok("order")
        self.assertNotIn("no-such.py", out)
        self.ok("mv", "docs/code.py", "docs/moved.py")
        self.assertEqual((self.docs / "refs.md").read_text(encoding="utf-8"), body)

    def test_a_goal_link_is_rebased_into_todo(self):
        (self.docs / "spec.md").write_text("# s\nsummary: spec\n", encoding="utf-8")
        path = self.case() / "phases" / "1-work.md"
        path.write_text(path.read_text(encoding="utf-8").replace("goal: w", "goal: see [spec](../docs/spec.md#L12)"),
                        encoding="utf-8")
        self.ok("readme", "touch")
        self.assertIn("[spec](docs/spec.md#L12)", self.read("TODO.md"))
        code, out, err = run("check")
        self.assertNotIn("F16", out + err)

    def test_folder_names_a_link_cannot_hold_and_dotfiles(self):
        self.ok("todo", "add", "1", "a")
        hashed = self.case() / "artifacts" / "hash"
        hashed.mkdir(parents=True)
        (hashed / "report#1.md").write_text("# r\n", encoding="utf-8")
        code, _, err = run("todo", "done", "1.1", "file:artifacts/hash", "verified")
        self.assertNotIn("the one that shows it:", err)
        hidden = self.case() / "artifacts" / "hidden"
        hidden.mkdir()
        (hidden / ".result").write_text("ok\n", encoding="utf-8")
        code, _, err = run("todo", "done", "1.1", "file:artifacts/hidden", "verified")
        self.assertNotIn("holds no file", err)

    def test_an_older_item_without_words_gets_the_door_too(self):
        self.ok("todo", "add", "1", "a")
        self.ok("todo", "add", "1", "b")
        log = self.case() / "archive" / "log.txt"
        log.parent.mkdir()
        log.write_text("rows\n", encoding="utf-8")
        self.ok("todo", "done", "1.1-1.2", "file:archive/log.txt", "built")
        with log.open("a", encoding="utf-8") as f:
            f.write("more\n")
        from elephant import commands, stamp
        todo = grammar.parse_todo(stamp.split(self.read("TODO.md"))[0])
        todo.phase(1).items[1].result = ""  # 1.2 as an older el wrote it: a proof, no result words (Codex, round 5)
        lines = commands._changed_group_lines(self.case(), commands._changed_proofs(self.case(), todo), lambda c: "")
        self.assertEqual(len(lines), 1)
        text = lines[0][1]  # called outside a command: the path reads as `file:<its path>` — the refs and words count here
        self.assertRegex(text, r'el todo done 1\.1 file:[^"]+ "built"')
        self.assertRegex(text, r'el todo done 1\.2 file:[^"]+ "what this version is"')
