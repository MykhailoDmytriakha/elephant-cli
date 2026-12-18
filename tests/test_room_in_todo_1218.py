"""Feedback 2026-12-17: TODO of a live case stood at its limit inside a running phase — 202 lines of the agent's text, 57 of
them the why, notes and expect of 31 accepted items — and a new item was refused 20 times in one session; the work went into
a file beside TODO. The owner's word, 2026-12-18: the limit is 300, and an accepted item of a running phase keeps its line,
result and fact in TODO while its other pockets stand in the phase file. Nothing of them is lost, and a reopen brings them back."""
import os
import random
import re
import shlex
import tempfile
import unittest
from pathlib import Path

from elephant import commands, grammar, stamp, store
from tests.test_commands import run


class Case(unittest.TestCase):
    HANDS = True

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = os.getcwd()
        os.chdir(self.tmp.name)
        os.environ.pop("EL_CASE", None)
        os.environ.update(EL_HINTS="0", EL_SESSION="a1b2c3d4")
        self.ok("case", "new", "sample", "--goal", "room for the work")
        self.c = next(p for p in (Path(self.tmp.name) / ".cases").iterdir() if p.is_dir())
        if self.HANDS:
            self.ok("readme", "add", "context", "rule: two hands — the owner agrees each phase's scope, a fresh session accepts each done item")
        self.ok("phase", "open", "1", "Draft", "--goal", "notes kept [file: docs/plan.md]")
        (self.c / "docs").mkdir(exist_ok=True)
        for n in ("plan", "call"):
            (self.c / "docs" / f"{n}.md").write_text(f"# {n}\nsummary: {n}\n", encoding="utf-8")
        self.ok("todo", "add", "1", "write the plan", "--why", "the owner asked for it", "--note", "who to call — [call](docs/call.md)",
                "--note", "before the first", "--expect", "the plan stands [file: docs/plan.md]", "--fact", "the plan holds")
        self.ok("todo", "add", "1", "second", "--why", "it follows", "--expect", "done [run: x]")
        self.pf = self.c / "phases" / "1-draft.md"
        (Path(self.tmp.name) / "x.md").write_text("# x\n", encoding="utf-8")  # a file of the project beside .cases/

    def tearDown(self):
        os.chdir(self.old)
        for k in ("EL_HINTS", "EL_SESSION"):
            os.environ.pop(k, None)
        self.tmp.cleanup()

    def ok(self, *argv):
        code, out, err = run(*argv)
        self.assertEqual(code, 0, out + err)
        return out + err

    def todo(self):
        return (self.c / "TODO.md").read_text(encoding="utf-8")

    def item(self, ref="1.1"):
        """The lines of an item in TODO, its own first."""
        return re.search(rf"(?m)^  - \[.\] {re.escape(ref)} .*\n(?:    .*\n)*", self.todo()).group(0)

    def accept(self, ref="1.1", proof="file:docs/plan.md"):
        self.ok("todo", "done", ref, proof, "the plan is written", *(["--fact", "confirmed"] if ref == "1.1" else []))
        os.environ["EL_SESSION"] = "othr1218"
        out = self.ok("todo", "accept", ref, "--by", "codex", *(["--run", "x → OK"] if proof.startswith("run") else []), "opened it, the steps are there")
        os.environ["EL_SESSION"] = "a1b2c3d4"
        return out


class AnAcceptedItemFolds(Case):
    def test_its_pockets_go_to_the_phase_file_and_every_reader_sees_them(self):
        before = self.ok("todo", "show", "1.1")
        out = self.accept()
        self.assertIn("phases/1-draft.md (Accepted items)", out)
        item = self.item()
        for kept in ("- result: the plan is written", "- file: [", "- fact: the plan holds", "- accepted: codex", "- done: "):
            self.assertIn(kept, item)
        for gone in ("- why:", "- note:", "- expect:"):
            self.assertNotIn(gone, item)
        self.assertIn("## Accepted items\n- 1.1 ✓ write the plan\n  - why: the owner asked for it\n  - note: who to call — [call](../docs/call.md)\n"
                      "  - note: before the first\n  - expect: the plan stands [file: docs/plan.md]\n", self.pf.read_text(encoding="utf-8"))
        card = self.ok("todo", "show", "1.1")
        for said in ("the owner asked for it", "[call](docs/call.md)", "before the first", "the plan stands [file: docs/plan.md]"):
            self.assertIn(said, before)
            self.assertIn(said, card)
        order = self.ok("order")
        self.assertNotIn("broken link", order)
        self.assertNotIn("promises [file: docs/plan.md] and no item promises it", order)
        self.assertIn("violations: 0", self.ok("check"))

    def test_a_returned_item_takes_them_back(self):
        self.ok("todo", "done", "1.1", "file:docs/plan.md", "the plan is written", "--fact", "confirmed")
        was = [ln for ln in self.item().splitlines() if re.match(r"    - (why|note|expect|fact):", ln)]
        self.ok("todo", "reopen", "1.1", "a step is missing")
        self.accept()
        for _ in range(3):  # any number of writes between: the same words
            self.ok("todo", "note", "1.2", "one more")
        self.ok("todo", "reopen", "1.1", "a step is missing again")
        self.assertEqual([ln for ln in self.item().splitlines() if re.match(r"    - (why|note|expect|fact):", ln)], was)
        self.assertNotIn("Accepted items", self.pf.read_text(encoding="utf-8"))

    def test_the_close_keeps_the_items_whole(self):
        self.accept()
        self.accept("1.2", "run:x → OK")
        self.ok("todo", "note", "1.1", "learnt after")  # a pocket added to a folded item goes where the others are
        self.assertNotIn("learnt after", self.todo())
        self.ok("log", "RESULT", "the draft is done")
        self.ok("phase", "close", "1", "written", "--reflect", "a", "--align", "b")
        text = self.pf.read_text(encoding="utf-8")
        self.assertNotIn("## Accepted items", text)
        at_close = text.split("## Items at close")[1]
        for said in ("why: the owner asked for it", "[call](../docs/call.md)", "before the first", "learnt after", "expect: the plan stands", "why: it follows"):
            self.assertEqual(text.count(said), 1, said)
            self.assertIn(said, at_close)

    def test_a_cancelled_phase_keeps_them_too(self):
        self.accept()
        self.ok("phase", "cancel", "1", "not needed")
        text = self.pf.read_text(encoding="utf-8")
        self.assertNotIn("## Accepted items", text)
        self.assertEqual(text.count("the owner asked for it"), 1)

    def test_a_moved_file_is_followed_in_them(self):
        self.accept()
        self.ok("mv", "docs/call.md", "docs/who.md")
        self.ok("mv", "docs/plan.md", "docs/the-plan.md")
        self.ok("case", "rename", "renamed", "--by", "owner", "yes, rename it to renamed")
        self.c = next(p for p in (Path(self.tmp.name) / ".cases").iterdir() if p.is_dir())
        card = self.ok("todo", "show", "1.1")
        self.assertIn("](docs/who.md)", card)
        self.assertIn("[file: docs/the-plan.md]", card)
        self.assertNotIn("broken link", self.ok("order"))
        self.accept("1.2", "run:x → OK")
        self.ok("log", "RESULT", "the draft is done")
        self.ok("phase", "close", "1", "written", "--reflect", "a", "--align", "b")  # the goal and the item name one file still

    def test_what_the_agent_writes_in_the_phase_file_stays(self):
        self.accept()
        text = self.pf.read_text(encoding="utf-8")
        self.pf.write_text(text.replace("- 1.1 ✓", "my own line\n- 1.1 ✓") + "appended at the end\n", encoding="utf-8")
        self.accept("1.2", "run:x → OK")
        self.ok("todo", "reopen", "1.1", "again")
        self.ok("todo", "reopen", "1.2", "again")
        text = self.pf.read_text(encoding="utf-8")
        self.assertIn("my own line", text)
        self.assertTrue(text.rstrip().endswith("appended at the end"), text)
        self.assertIn("the owner asked for it", self.item())

    def test_crlf_in_the_phase_file_stays(self):
        self.pf.write_bytes(self.pf.read_bytes().replace(b"\n", b"\r\n"))
        self.accept()
        self.assertEqual(self.pf.read_bytes().count(b"\n"), self.pf.read_bytes().count(b"\r\n"))
        self.assertIn("the owner asked for it", self.ok("todo", "show", "1.1"))

    def test_a_sub_item_folds_with_its_own(self):
        self.ok("todo", "add", "1.2", "a step", "--why", "the first step", "--expect", "seen [run: x]")
        self.accept("1.2.1", "run:x → OK")
        self.assertNotIn("the first step", self.todo())
        self.assertIn("it follows", self.item("1.2"), "its parent is open: its pockets stay")
        self.assertIn("the first step", self.ok("todo", "show", "1.2"))
        self.ok("todo", "move", "1.2", "1.1")
        self.assertIn("the first step", self.ok("todo", "show", "1.2"))


class TheDoor(Case):
    def accepted_before(self, n=3):
        """Items accepted by an el before 1.96.0: their pockets stand in TODO."""
        text = stamp.split(self.todo())[0].rstrip("\n")
        for k in range(3, 3 + n):
            text += (f"\n  - [x] 1.{k} old {k}\n    - why: w{k}\n    - note: n{k}\n    - expect: e{k} [run: x]\n    - result: r{k}\n      - run: x → OK"
                     f"\n    - fact: f{k}\n    - accepted: codex · another session · 2026-12-01")
        store.write(self.c, "TODO.md", text + "\n")

    def test_an_old_item_is_left_until_asked(self):  # P15: an old record is not rewritten unasked
        self.accepted_before()
        self.ok("todo", "note", "1.2", "a write of something else")
        self.assertIn("why: w3", self.todo())
        out = self.ok("todo", "fold")
        self.assertIn("folded: 3 item(s)", out)
        self.assertIn("freed of 9 line(s)", out)
        self.assertNotIn("why: w3", self.todo())
        self.assertIn("fact: f3", self.todo())
        self.assertIn("it follows", self.todo(), "an open item keeps its pockets")
        self.assertIn("n4", self.ok("todo", "show", "1.4"))
        self.assertIn("nothing to fold", self.ok("todo", "fold"))

    def test_one_phase_or_one_item(self):
        self.accepted_before()
        self.assertIn("folded: 1 item(s)", self.ok("todo", "fold", "1.3"))
        self.assertIn("folded: 2 item(s)", self.ok("todo", "fold", "1"))
        self.assertEqual(run("todo", "fold", "1.2")[0], 4)
        self.assertEqual(run("todo", "fold", "7")[0], 4)

    def test_the_refusal_at_the_limit_names_it_and_it_makes_the_room(self):
        self.accepted_before(40)
        while grammar.todo_lines(stamp.split(self.todo())[0].rstrip("\n").split("\n"))[0] < grammar.TODO_MAX_LINES:
            text = stamp.split(self.todo())[0].rstrip("\n")
            k = text.count("\n  - [")
            store.write(self.c, "TODO.md", f"{text}\n  - [ ] 1.{k + 100} open {k}\n")
        code, out, err = run("todo", "add", "1", "the new work")
        self.assertEqual(code, 3, out + err)
        self.assertIn("limit 300", err)
        self.assertIn("40 finished item(s) hold 120 lines of why, notes and expect — el todo fold", err)
        self.ok("todo", "fold")
        self.ok("todo", "add", "1", "the new work")


class RoundOne(Case):  # Codex, acceptance of phase 77, round 1
    accepted_before = TheDoor.accepted_before

    def fill(self, n=1, to=grammar.TODO_MAX_LINES):
        text = stamp.split(self.todo())[0].rstrip("\n")
        k = 100
        while grammar.todo_lines(text.split("\n"))[0] < to:
            text += f"\n  - [ ] {n}.{k} open {k}"
            k += 1
        store.write(self.c, "TODO.md", text + "\n")

    def test_the_rules_name_one_limit(self):  # 77.1: F5, F22, F23 and F24 still said 200
        rules = (Path(__file__).resolve().parent.parent / ".cases" / "RULES.md").read_text(encoding="utf-8")
        self.assertIn(f"≤ {grammar.TODO_MAX_LINES} строк", rules)
        self.assertEqual([ln[:60] for ln in rules.split("\n") if re.match(r"- F(4|5|2[0-9]) ", ln) and re.search(r"в 200\b", ln)], [])

    def test_a_return_stands_at_a_full_todo_and_the_words_come_back_with_room(self):  # 77.2
        self.accept()
        self.fill()
        out = self.ok("todo", "reopen", "1.1", "Retry the plan")
        self.assertIn("TODO has no room for why, notes and expect of 1.1 yet", out)
        self.assertIn("- [ ] 1.1 write the plan", self.todo())
        self.assertIn("the owner asked for it", self.ok("todo", "show", "1.1"))
        self.assertIn("the owner asked for it", self.ok())
        for k in (100, 101, 102, 103):
            self.ok("todo", "cancel", f"1.{k}", "not needed")
        self.assertIn("the owner asked for it", self.item())
        self.assertNotIn("Accepted items", self.pf.read_text(encoding="utf-8"))

    def test_the_first_pocket_after_acceptance_goes_where_the_others_would(self):  # 77.2, and its receipt
        self.ok("todo", "add", "1", "bare")
        self.accept("1.3", "run:x → OK")
        out = self.ok("todo", "note", "1.3", "learnt after")
        self.assertIn("→ phases/1-draft.md (Accepted items)", out)
        self.assertNotIn("learnt after", self.todo())
        self.assertIn("phases/1-draft.md (Accepted items)", self.ok("todo", "why", "1.3", "asked later"))
        self.assertIn("→ TODO.md", self.ok("todo", "note", "1.2", "an open one"))

    def test_the_owners_word_at_done_folds_too(self):  # 77.2
        self.ok("todo", "expect", "1.2", "he agrees [owner]")
        out = self.ok("todo", "done", "1.2", "owner", "Owner confirms the result")
        self.assertIn("phases/1-draft.md (Accepted items)", out)
        self.assertNotIn("it follows", self.todo())

    def test_through_a_planned_phase(self):  # 77.2
        self.accept()
        self.ok("phase", "plan", "2", "Next", "--goal", "goes on")
        self.ok("todo", "move", "1.1", "2")
        self.assertIn("the owner asked for it", self.todo(), "a plan has no file yet")
        self.ok("phase", "cancel", "1", "not needed")
        out = self.ok("phase", "open", "2")  # round 2: an older el may have accepted it — opening a phase rewrites nothing unasked
        self.assertIn("2.1 accepted already: why, notes and expect stand in TODO — into the phase file: el todo fold 2", out)
        self.assertIn("the owner asked for it", self.todo())
        self.ok("todo", "fold", "2")
        self.assertNotIn("the owner asked for it", self.todo())
        self.assertIn("the owner asked for it", self.ok("todo", "show", "2.1"))

    def test_the_door_frees_what_the_refusal_counts(self):  # 77.3
        self.ok("todo", "add", "1.2", "a path", "--why", "tried", "--note", "n", "--expect", "e [run: x]")
        self.ok("todo", "cancel", "1.2.1", "a dead end")
        self.fill()
        _, _, err = run("todo", "add", "1", "the new work")
        self.assertIn("1 finished item(s) hold 3 lines", err)
        self.assertIn("freed of 3 line(s)", self.ok("todo", "fold"))
        self.ok("todo", "add", "1", "the new work")
        self.assertIn("tried", self.ok("todo", "show", "1.2"))

    def test_a_door_that_frees_too_little_says_so(self):  # 77.3
        self.ok("todo", "add", "1", "bare")
        self.accept("1.3", "run:x → OK")
        text = stamp.split(self.todo())[0].rstrip("\n") + "\n  - [x] 1.4 old\n    - why: w\n    - result: r\n      - run: x → OK\n    - accepted: codex · another session · 2026-12-01\n"
        store.write(self.c, "TODO.md", text)
        self.fill()
        _, _, err = run("todo", "add", "1", "New work", "--why", "Needed now", "--expect", "verified [run: verify]")
        self.assertIn("it frees 1 of the 3 lines this write is over by", err)
        self.assertIn("the item alone takes one", err)
        self.ok("todo", "fold")
        self.ok("todo", "add", "1", "New work")

    def test_mixed_line_ends_stay(self):
        raw = self.pf.read_bytes().replace(b"\nresult:", b"\r\nresult:")
        self.pf.write_bytes(raw)
        self.accept()
        now = self.pf.read_bytes()
        self.assertIn(b"\r\nresult:", now)
        self.assertIn(b"\n\n## Notes\n", now)


class RoundTwo(Case):  # Codex, acceptance of phase 77, round 2
    fill, accepted_before = RoundOne.fill, TheDoor.accepted_before

    def test_a_section_of_todo_named_in_a_pocket(self):  # 77.2
        self.ok("todo", "add", "later", "one day")
        self.ok("todo", "note", "1.1", "see [Later](#later), [here](TODO.md#later) and `[x](#y)`")
        was = self.item()
        self.accept()
        self.assertIn("see [Later](./../TODO.md#later), [here](../TODO.md#later) and `[x](#y)`", self.pf.read_text(encoding="utf-8"))
        self.assertIn("[Later](#later), [here](TODO.md#later)", self.ok("todo", "show", "1.1"))
        self.ok("todo", "reopen", "1.1", "again")
        self.assertEqual(self.item(), was)

    def test_a_removed_pocket_names_its_file(self):  # 77.2
        self.accept()
        for pocket in ("why", "expect"):
            self.assertIn("→ phases/1-draft.md (Accepted items)", self.ok("todo", pocket, "1.1", ""))

    def test_the_room_a_fold_makes_is_for_the_refused_write(self):  # 77.3
        self.accept()
        self.accepted_before(1)
        self.fill()
        self.ok("todo", "reopen", "1.1", "again")
        self.assertEqual(run("todo", "add", "1", "the new work")[0], 3)
        self.ok("todo", "fold")
        self.ok("todo", "add", "1", "the new work")
        self.assertIn("the owner asked for it", self.ok("todo", "show", "1.1"))

    def test_a_plan_whose_goal_links_to_a_phase_file_folds_nothing(self):  # 77.3
        self.ok("phase", "plan", "2", "Next", "--goal", "Use [the draft](phases/1-draft.md)")
        self.ok("todo", "add", "2", "ahead", "--why", "w", "--expect", "e [run: x]")
        self.accept("2.1", "run:x → OK")
        self.fill(2)
        self.assertNotIn("el todo fold", run("todo", "add", "1", "the new work")[2])


SAMPLE = "```markdown\n## Accepted items\n- 1.2 ✓ Example action\n  - note: Example words to preserve\n```\n"


class RoundThree(Case):  # Codex, acceptance of phase 77, round 3
    fill = RoundOne.fill

    def test_an_example_of_the_section_in_the_agents_notes(self):  # 77.2: its title was rewritten, its note dropped at the close
        self.pf.write_text(self.pf.read_text(encoding="utf-8") + SAMPLE, encoding="utf-8")
        self.accept()
        self.assertIn(SAMPLE, self.pf.read_text(encoding="utf-8"))
        self.assertNotIn("Example words", self.ok("todo", "show", "1.2"))
        self.accept("1.2", "run:x → OK")
        self.ok("log", "RESULT", "the draft is done")
        self.ok("phase", "close", "1", "written", "--reflect", "a", "--align", "b")
        self.assertIn(SAMPLE, self.pf.read_text(encoding="utf-8"))

    def test_an_entry_of_no_item_here_stays_as_written(self):
        self.accept()
        mine = "- 1.9 ✓ an entry of my own\n  - note: kept words\n"
        self.pf.write_text(self.pf.read_text(encoding="utf-8").replace("## Accepted items\n", "## Accepted items\n" + mine), encoding="utf-8")
        self.accept("1.2", "run:x → OK")
        self.assertIn(mine, self.pf.read_text(encoding="utf-8"))
        self.ok("phase", "cancel", "1", "not needed")
        self.assertIn(mine, self.pf.read_text(encoding="utf-8"))

    def test_a_link_comes_back_letter_for_letter(self):  # 77.2
        said = "read [a](./docs/call.md) [b](<docs/call.md> \"t\") [c](../../x.md) [d](<#later>) [e](docs/../docs/call.md:3) [f](https://x.io/a)"
        self.ok("todo", "note", "1.2", said)
        was = self.item("1.2")
        self.accept("1.2", "run:x → OK")
        text = self.pf.read_text(encoding="utf-8")
        self.assertIn("[a](.././docs/call.md) [b](<../docs/call.md> \"t\") [c](../../../x.md) [d](<./../TODO.md#later>)", text)
        self.assertIn(said, self.ok("todo", "show", "1.2"))
        self.ok("todo", "reopen", "1.2", "again")
        self.assertEqual(self.item("1.2"), was)

    def test_a_note_in_the_phases_folder_after_a_move(self):
        self.ok("todo", "note", "1.1", "see [n](docs/call.md)")
        self.accept()
        self.ok("mv", "docs/call.md", "phases/call.md")
        self.assertIn("[n](phases/call.md)", self.ok("todo", "show", "1.1"))
        self.assertNotIn("broken link", self.ok("order"))


class AnyOrder(Case):
    """The property behind the rounds: whatever the order of the commands, no item loses or changes a word of its own, a
    return is never refused for want of room, and the refusal counts what the fold frees. The limit is made small, so that the
    walks meet it. Two hundred walks were run on 2026-12-18 on both Pythons; the suite keeps a few."""
    WALKS = range(6)

    def seen(self):
        todo = commands._unfold(self.c, grammar.parse_todo(stamp.split(self.todo())[0]))
        return {it.text: (it.why, tuple(it.notes), it.expect, it.fact) for p in todo.phases for it in grammar.flat(p.items, cancelled=True)}, todo

    def walk(self, seed, hands):
        r = random.Random(seed)
        log, prose = [], []
        links = ("[a](./docs/call.md)", "[b](<docs/call.md> \"t\")", "[c](<#later>)", "[d](../../x.md)", "[e](#later)", "`[f](docs/call.md)`", "[g](docs/call.md:3)")

        def el(*argv):
            log.append(argv)
            return run(*argv)

        for step in range(45):
            was, todo = self.seen()
            items = [it for p in todo.phases if not p.done for it in grammar.flat(p.items)]
            it = r.choice(items) if items else None
            done = [x for x in items if x.done]
            act = r.choice(["add", "sub", "done", "accept", "accept", "reopen", "note", "why", "move", "fold", "cancel", "plan", "open", "touch", "prose", "rule"])
            wrote, code, err = None, 0, ""
            if act == "add":
                code, _, err = el("todo", "add", str(r.choice([p.n for p in todo.phases if not p.done])), f"item {seed}-{step}", "--why", f"why {step}", "--note", f"see [Later](#later) {step}",
                                  "--expect", f"e{step} [run: x{step}]")
            elif act == "sub" and it is not None and not it.k and not it.ended:
                code, _, err = el("todo", "add", it.ref, f"item {seed}-{step}", "--note", f"n [call](docs/call.md) {step}")
            elif act == "done" and it is not None and not it.ended:
                code, _, err = el("todo", "done", it.ref, "run:x → OK", "came out", *(["--fact", "confirmed"] if it.fact else []))
            elif act == "accept" and done:
                os.environ["EL_SESSION"] = "othr1218"
                code, _, err = el("todo", "accept", r.choice(done).ref, "--by", "codex", "--run", "x → OK", "re-ran it")
                os.environ["EL_SESSION"] = "a1b2c3d4"
            elif act == "reopen" and done:
                code, _, err = el("todo", "reopen", r.choice(done).ref, "once more")
                self.assertNotEqual(code, 3, (seed, log[-12:], err))
            elif act == "note" and it is not None:
                code, _, err = el("todo", "note", it.ref, f"later note {step} {links[step % 7]}")
                wrote = it.text if code == 0 else None
            elif act == "why" and it is not None:
                code, _, err = el("todo", "why", it.ref, r.choice(["", f"why again {step}"]))
                wrote = it.text if code == 0 else None
            elif act == "move" and it is not None and not it.k:
                code, _, err = el("todo", "move", it.ref, str(r.choice([p.n for p in todo.phases if not p.done])))
            elif act == "cancel" and it is not None and it.k and not it.ended:
                code, _, err = el("todo", "cancel", it.ref, "not needed")
            elif act == "plan" and len(todo.phases) < 3:
                code, _, err = el("phase", "plan", str(len(todo.phases) + 1), "Next", "--goal", "goes on")
            elif act == "open":
                code, _, err = el("phase", "open", str(len(todo.phases)), "--why", "it came up")
            elif act == "prose":
                self.pf.write_text(self.pf.read_text(encoding="utf-8") + SAMPLE + f"my line {step}\n", encoding="utf-8")
                prose.append(SAMPLE + f"my line {step}\n")
            elif act == "rule" and not self.HANDS and step > 20:  # the case takes the rule in the middle of its work
                code, _, err = el("readme", "add", "context", "rule: two hands — a fresh session accepts each done item")
            elif act == "touch":
                code, _, err = el("order")
            elif act == "fold":
                lines = stamp.split(self.todo())[0].rstrip("\n").split("\n")
                said = re.search(r"hold (\d+) lines of why", grammar.make_room(lines, hands=commands._case_two_hands(self.c)))
                before = grammar.todo_lines(lines)[0]
                code, _, err = el("todo", "fold")
                after = grammar.todo_lines(stamp.split(self.todo())[0].rstrip("\n").split("\n"))[0]
                self.assertEqual(before - after, int(said.group(1)) if said else 0, (seed, log[-12:]))
            self.assertNotEqual(code, 1, (seed, log[-12:], err))
            now, _ = self.seen()
            for text, words in was.items():
                if text != wrote:
                    self.assertEqual(now.get(text), words, (seed, hands, log[-12:], err))
            if wrote and act == "note":
                self.assertEqual(now[wrote][1], was[wrote][1] + (f"later note {step} {links[step % 7]}",), (seed, log[-12:]))
            text = self.pf.read_text(encoding="utf-8")
            self.assertTrue(text.endswith("".join(prose)), (seed, hands, log[-12:], text))
        self.assertIn("violations: 0", run("check")[1] + run("check")[2], (seed, log[-12:]))

    def test_every_phase_ends_with_the_words_it_held(self):
        self.accept()
        self.accept("1.2", "run:x → OK")
        self.pf.write_text(self.pf.read_text(encoding="utf-8") + SAMPLE, encoding="utf-8")
        was, todo = self.seen()
        self.ok("phase", "cancel", "1", "not needed")
        closed = {it.text: it for it in commands._closed_phase_items(self.c, grammar.parse_todo(stamp.split(self.todo())[0]).phase(1))}
        for text, (why, notes, expect, _) in was.items():
            self.assertEqual((closed[text].why, len(closed[text].notes), closed[text].expect), (why, len(notes), expect))
        self.assertIn(SAMPLE, self.pf.read_text(encoding="utf-8"))

    def test_no_word_is_lost(self):
        limit = grammar.TODO_MAX_LINES
        grammar.TODO_MAX_LINES = 34
        try:
            for seed in self.WALKS:
                with self.subTest(seed=seed):
                    if seed:
                        self.tearDown()
                        self.setUp()
                    self.walk(seed, True)
        finally:
            grammar.TODO_MAX_LINES = limit


class AnyOrderOneHand(AnyOrder):
    HANDS = False


class OneHand(Case):
    HANDS = False

    def test_a_done_item_folds_only_when_asked(self):  # no acceptance in the case: done is not yet «nobody needs its why»
        self.ok("todo", "done", "1.1", "file:docs/plan.md", "the plan is written", "--fact", "confirmed")
        self.assertIn("the owner asked for it", self.item())
        self.assertIn("folded: 1 item(s)", self.ok("todo", "fold"))
        self.assertNotIn("the owner asked for it", self.item())
        self.ok("todo", "done", "1.2", "run:x → OK", "done too")
        self.assertIn("the owner asked for it", self.ok("todo", "show", "1.1"))


if __name__ == "__main__":
    unittest.main()
