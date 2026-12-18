"""Phase 76 — a link el writes or rewrites is read by every door, and a dead link has a door that works (2026-12-17).

L15/L30: `done` wrote a proof to `ev/a b.md` as `[a b.md](ev/a b.md)`; Order read it back, but `el mv` read links by a
pattern without a space and answered «no links pointed at it» — the proof in TODO went dead, and check said 0. Measured on
the live cases of this machine: 5 554 case files hold a space or a parenthesis in their name.
L23: CommonMark's `<path with a space>`, a title after the path and a reference definition `[label]: path` were read by
no door that rewrites (182 definitions in live cases).
L24: a document proof of a closed phase whose link el itself rebased kept the old version in the phase's file.
76.5: Order printed «gone for good: el relink old none» on 83 dead journal links into temporary folders, and relink
refused each: «leads outside the project».
76.6: the outside-archive refusal said the holder was «named in the same call» when the call had not named it.
"""
import os
import re
import shlex
import shutil
import tempfile
import unittest
import uuid
from pathlib import Path

from elephant import commands, order
from tests.test_commands import run
from tests.test_proof_version_1002 import Base


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = os.getcwd()
        os.chdir(self.tmp.name)
        os.environ.pop("EL_CASE", None)
        os.environ["EL_HINTS"] = "0"
        os.environ["EL_SESSION"] = "a1b2c3d4"
        self.ok("case", "new", "sample", "--goal", "links that follow")
        self.ok("phase", "open", "1", "Draft", "--goal", "notes kept [run: x]")
        self.ok("todo", "add", "1", "first")
        self.ok("todo", "add", "1", "second")
        self.c = next(p for p in (Path(self.tmp.name) / ".cases").iterdir() if p.is_dir())
        (self.c / "ev").mkdir()

    def tearDown(self):
        os.chdir(self.old)
        for k in ("EL_HINTS", "EL_SESSION"):
            os.environ.pop(k, None)
        self.tmp.cleanup()

    def ok(self, *argv):
        code, out, err = run(*argv)
        self.assertEqual(code, 0, out + err)
        return out + err

    def doc(self, rel: str, body: str = "") -> Path:
        p = self.c / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f"# {p.stem}\nsummary: {p.stem}\n\n{body}", encoding="utf-8")
        return p

    def todo(self) -> str:
        return (self.c / "TODO.md").read_text(encoding="utf-8")


class ElsOwnFormFollows(Case):  # L15, L30
    def test_mv_follows_a_proof_named_with_a_space(self):
        self.doc("ev/a b.md")
        self.ok("todo", "done", "1.1", "file:ev/a b.md", "space proof")
        self.assertIn("](ev/a b.md)", self.todo(), "el keeps writing its own form: an older el reads no <…> on a proof line")
        out = self.ok("mv", "ev/a b.md", "ev/a-b.md")
        self.assertNotIn("no links pointed at it", out)
        self.assertIn("TODO.md (1)", out)
        self.assertIn("](ev/a-b.md)", self.todo())
        self.assertNotIn("ev/a b.md", self.todo())
        self.assertNotIn("is gone", self.ok("order"))

    def test_mv_follows_a_name_with_parentheses_and_a_space(self):
        self.doc("ev/c (1).md")
        self.ok("todo", "done", "1.2", "file:ev/c (1).md", "paren proof")
        self.ok("mv", "ev/c (1).md", "ev/c 2.md")
        self.assertIn("](ev/c 2.md)", self.todo())
        self.assertNotIn("(1).md", self.todo())
        code, out, err = run("check")
        self.assertIn("violations: 0", out + err)

    def test_a_dead_proof_with_a_space_is_named_and_relink_mends_it(self):
        self.doc("ev/a b.md")
        self.ok("todo", "done", "1.1", "file:ev/a b.md", "space proof")
        os.rename(self.c / "ev/a b.md", self.c / "ev/moved.md")  # moved without el
        code, out, err = run("check")
        self.assertIn("broken link → ev/a b.md", out + err)
        self.assertNotIn("violations: 0", out + err)
        self.ok("relink", "ev/a b.md", "ev/moved.md")
        self.assertIn("](ev/moved.md)", self.todo())
        code, out, err = run("check")
        self.assertIn("violations: 0", out + err)


class CommonMarkForms(Case):  # L23
    def test_angle_brackets_a_title_and_definitions_follow_a_move(self):
        self.doc("ev/a b.md")
        self.doc("ev/x.md")
        notes = self.doc("notes.md", 'see [the proof][p] and [c](<ev/a b.md> "the copy")\n\n[p]: <ev/a b.md>\n'
                                     '[q]: ev/x.md "titled"\n')
        out = self.ok("mv", "ev/a b.md", "ev/z.md")
        self.assertIn("notes.md (", out)
        text = notes.read_text(encoding="utf-8")
        self.assertIn('[c](<ev/z.md> "the copy")', text)
        self.assertIn("[p]: <ev/z.md>", text)
        self.ok("mv", "ev/x.md", "ev/y.md")
        self.assertIn('[q]: ev/y.md "titled"', notes.read_text(encoding="utf-8"))

    def test_a_dead_definition_is_a_broken_link_and_relink_none_retires_it(self):
        notes = self.doc("docs/notes.md", "see [the old one][p]\n\n[p]: gone.md\n")
        self.assertIn("docs/notes.md → gone.md", self.ok("order"))
        self.ok("relink", "docs/gone.md", "none")
        self.assertIn("`[p]: gone.md`", notes.read_text(encoding="utf-8"))
        self.assertNotIn("gone.md", self.ok("order"))

    def test_words_in_parentheses_after_brackets_are_no_link(self):
        self.doc("docs/notes.md", "see [the note](see below) for more\n")
        self.assertNotIn("see below", self.ok("order"))

    def test_a_definition_in_code_is_an_example(self):
        notes = self.doc("ev/x.md", "")
        notes = self.doc("notes.md", "```\n[p]: ev/x.md\n```\n")
        self.ok("mv", "ev/x.md", "ev/y.md")
        self.assertIn("[p]: ev/x.md", notes.read_text(encoding="utf-8"))


class DeadLinkOutsideTheProject(Case):  # 76.5
    def test_the_door_order_prints_works_on_a_link_outside_the_project(self):
        gone = Path(tempfile.gettempdir()).resolve() / f"el-gone-{uuid.uuid4().hex[:8]}" / "round.py"
        self.ok("log", "DECISION", f"probe kept in [round]({gone}) · instead of a note · it is gone after the run")
        order_out = self.ok("order")
        self.assertIn(f"gone for good or an example: el relink {gone} none", order_out)  # with its path, as it runs
        named = re.search(r"JOURNAL\.md → (\S+round\.py)", order_out)
        self.assertIsNotNone(named, order_out)
        out = self.ok("relink", named.group(1).rstrip(","), "none")
        self.assertIn("1 link(s) now literal text", out)
        self.assertNotIn("round.py", self.ok("order"))
        journal = (self.c / "JOURNAL.md").read_text(encoding="utf-8")
        self.assertIn(f"`[round]({gone})`", journal, "the words stay verbatim")

    def test_an_open_backtick_in_one_event_hides_no_link_of_the_next(self):
        # found retiring this case's own 196 dead journal links: one backtick left open in an event made 22 510 chars of later
        # events code for relink, while Order, reading event by event, named their links — and printed relink for them
        self.ok("log", "DECISION", "a quote with one backtick ` left open · instead of two · it was quoted")
        self.ok("log", "DECISION", "kept in [notes](docs/gone-notes.md) · instead of the chat · it is gone now")
        self.ok("log", "DECISION", "a later quote ` with its own backtick · instead of none · the pair closes over the link")
        self.assertIn("JOURNAL.md → docs/gone-notes.md", self.ok("order"))
        out = self.ok("relink", "docs/gone-notes.md", "none")
        self.assertIn("1 link(s) now literal text", out)
        self.assertNotIn("gone-notes.md", self.ok("order"))

    def test_a_fragment_without_a_name_and_a_name_over_a_line_break(self):
        self.ok("log", "DECISION", "the output read b.md](docs/frag.md) · instead of a name · quoted as it came")
        self.ok("log", "DECISION", "see [a name long enough to be wrapped by the journal " + "word " * 40 + "end](docs/wrapped.md)"
                                   " · instead of a short one · it ran long")
        order_out = self.ok("order")
        self.assertIn("docs/frag.md", order_out)
        self.assertIn("docs/wrapped.md", order_out)
        self.ok("relink", "docs/frag.md", "none")
        self.ok("relink", "docs/wrapped.md", "none")
        order_out = self.ok("order")
        self.assertNotIn("docs/frag.md", order_out)
        self.assertNotIn("docs/wrapped.md", order_out)
        journal = (self.c / "JOURNAL.md").read_text(encoding="utf-8")
        self.assertIn("b.md]`(docs/frag.md)`", journal, "the words stay, the claim of a file goes")

    def test_a_path_outside_no_link_names_still_goes_the_usual_way(self):
        code, out, err = run("relink", "/nowhere-at-all/x.md", "none")
        self.assertEqual(code, 2, out + err)
        self.assertIn("leads outside the project", err)


class ClosedPhaseVersion(Case):  # L24
    def test_a_closed_phases_proof_keeps_the_version_el_itself_made(self):
        self.doc("docs/y.md")
        report = self.doc("docs/report.md", "see [y](y.md)\n")
        self.ok("todo", "expect", "1.1", "[run: x]")
        self.ok("todo", "done", "1.1", "file:docs/report.md", "run:x → ok", "report written")
        self.ok("todo", "cancel", "1.2", "not needed here")
        self.ok("phase", "close", "1", "report kept", "--reflect", "r", "--align", "a", "--howto", "none: a probe")
        pf = next((self.c / "phases").glob("1-*.md"))
        before = re.search(r"file: \[report\.md\]\(\.\./docs/report\.md\) · #([0-9a-f]{8})", pf.read_text(encoding="utf-8"))
        self.assertIsNotNone(before)
        self.ok("mv", "docs/y.md", "docs/z.md")
        self.assertIn("[y](z.md)", report.read_text(encoding="utf-8"))
        now = commands._fingerprint(report)
        self.assertNotEqual(now, before.group(1), "el rewrote the document")
        self.assertIn(f"](../docs/report.md) · #{now}", pf.read_text(encoding="utf-8"))

    def test_a_proof_its_author_changed_is_not_laundered(self):
        report = self.doc("docs/report.md", "see [y](y.md)\n")
        self.doc("docs/y.md")
        self.ok("todo", "expect", "1.1", "[run: x]")
        self.ok("todo", "done", "1.1", "file:docs/report.md", "run:x → ok", "report written")
        self.ok("todo", "cancel", "1.2", "not needed here")
        self.ok("phase", "close", "1", "report kept", "--reflect", "r", "--align", "a", "--howto", "none: a probe")
        pf = next((self.c / "phases").glob("1-*.md"))
        was = re.search(r"report\.md\) · #([0-9a-f]{8})", pf.read_text(encoding="utf-8")).group(1)
        report.write_text(report.read_text(encoding="utf-8") + "an edit by its author\n", encoding="utf-8")
        self.ok("mv", "docs/y.md", "docs/z.md")
        self.assertIn(f"report.md) · #{was}", pf.read_text(encoding="utf-8"), "a version el did not make is not carried")


class RoundTwo(Case):  # Codex, acceptance of phase 76, 2026-12-17: three returned, two found beside them
    def test_a_name_el_cannot_read_back_is_refused_with_a_rename_that_works(self):  # 76.1
        (self.c / "ev" / "Document ] notes.md").write_text("one\n", encoding="utf-8")
        before = self.todo()
        code, out, err = run("todo", "done", "1.1", "file:ev/Document ] notes.md", "kept")
        self.assertEqual(code, 4, out + err)
        self.assertIn("cannot write a link to this name and read it back", err)
        self.assertEqual(self.todo(), before, "nothing was written")
        door = re.search(r"rename it first: (el mv .+?), then", err).group(1)
        argv = shlex.split(door)[1:]
        self.ok(*argv)
        self.ok("todo", "done", "1.1", f"file:{argv[-1]}", "kept")
        code, out, err = run("check")
        self.assertIn("violations: 0", out + err)
        (self.c / "ev" / "Document (draft.md").write_text("two\n", encoding="utf-8")
        code, out, err = run("todo", "done", "1.2", "file:ev/Document (draft.md", "kept")
        self.assertEqual(code, 4, out + err)

    def test_mv_onto_a_name_el_cannot_read_back_is_refused_with_its_own_door(self):  # 76.1
        self.doc("ev/ok (1).md")
        self.ok("todo", "done", "1.1", "file:ev/ok (1).md", "kept")
        code, out, err = run("mv", "ev/ok (1).md", "ev/ok (2.md")
        self.assertEqual(code, 4, out + err)
        self.assertTrue((self.c / "ev" / "ok (1).md").exists(), "nothing moved")
        door = re.search(r"; (el mv .+)$", err.splitlines()[0]).group(1)
        self.ok(*shlex.split(door)[1:])
        self.assertIn(f"]({shlex.split(door)[-1]})", self.todo())

    def test_an_image_inside_a_link_follows_and_retires(self):  # 76.3
        shot = self.c / "ev" / "(pages)" / "shot.png"
        shot.parent.mkdir()
        shot.write_bytes(b"png")
        notes = self.doc("docs/notes.md", "[![shot](../ev/(pages)/shot.png)](https://example.org)\n")
        self.ok("mv", "ev/(pages)/shot.png", "ev/shot.png")
        self.assertIn("[![shot](../ev/shot.png)](https://example.org)", notes.read_text(encoding="utf-8"))
        (self.c / "ev" / "shot.png").unlink()
        self.assertIn("docs/notes.md → ../ev/shot.png", self.ok("order"))
        out = self.ok("relink", "ev/shot.png", "none")
        self.assertIn("1 link(s) now literal text", out)
        self.assertIn("](https://example.org)", notes.read_text(encoding="utf-8"), "the outer link stays")
        self.assertNotIn("shot.png", self.ok("order"))

    def test_a_knowledge_line_with_a_title_names_its_document(self):  # beside 76.3
        self.doc("docs/Document (1).md")
        self.ok("readme", "add", "context", 'knowledge: [archive](<docs/Document (1).md> "Caption")')
        self.assertIn("Document (1).md", self.ok("facts"))

    def test_relink_takes_the_target_as_order_prints_it(self):  # 76.5
        notes = self.doc("docs/notes.md", "see [the scan](../../../No archive/Document (1).pdf)\n")
        printed = re.search(r"docs/notes\.md → (.+?\.pdf)", self.ok("order")).group(1)
        self.assertEqual(printed, "../../../No archive/Document (1).pdf")
        self.ok("relink", printed, "none")
        self.assertIn("`[the scan](../../../No archive/Document (1).pdf)`", notes.read_text(encoding="utf-8"))
        self.assertNotIn("Document (1).pdf", self.ok("order"))


class RoundThree(Case):  # Codex, acceptance of phase 76, round 2: three returned, one found beside them
    def test_relink_onto_a_name_renamed_on_disk_that_el_cannot_read_back(self):  # 76.1
        self.doc("docs/old proof.md")
        self.ok("todo", "done", "1.1", "file:docs/old proof.md", "kept")
        os.rename(self.c / "docs/old proof.md", self.c / "docs/Document ] notes.md")
        before = self.todo()
        code, out, err = run("relink", "docs/old proof.md", "docs/Document ] notes.md")
        self.assertEqual(code, 4, out + err)
        self.assertEqual(self.todo(), before, "nothing was written")
        disk = re.search(r"rename it on disk to a name el reads back: (mv -- .+?), then (el relink .+)$", err.splitlines()[0])
        self.assertIsNotNone(disk, err)
        _, _, a_, b_ = shlex.split(disk.group(1))
        os.rename(a_, b_)
        self.ok(*shlex.split(disk.group(2))[1:])
        code, out, err = run("check")
        self.assertIn("violations: 0", out + err)

    def test_a_definition_moved_onto_a_name_with_a_space_takes_brackets(self):  # 76.3
        index = self.doc("docs/index.md", "see [the report][report]\n\n[report]: notes.md\n")
        self.doc("docs/notes.md")
        self.ok("mv", "docs/notes.md", "docs/Meeting Notes.md")
        self.assertIn("[report]: <Meeting Notes.md>", index.read_text(encoding="utf-8"))
        (self.c / "docs" / "Meeting Notes.md").unlink()
        self.assertIn("docs/index.md → Meeting Notes.md", self.ok("order"))
        self.assertIn("1 link(s) now literal text", self.ok("relink", "docs/Meeting Notes.md", "none"))
        self.assertNotIn("Meeting Notes.md", self.ok("order"))

    def test_the_same_words_naming_two_gone_files_retire_both(self):  # 76.5
        self.ok("log", "DECISION", "scan kept in [a](archive/Document (1).pdf) · instead of mail · it is the record")
        self.doc("docs/notes.md", "the scan: [b](archive/Document (1).pdf)\n")
        order_out = self.ok("order")
        self.assertIn("JOURNAL.md → archive/Document (1).pdf", order_out)
        self.assertIn("docs/notes.md → archive/Document (1).pdf", order_out)
        self.ok("relink", "archive/Document (1).pdf", "none")
        self.assertNotIn("Document (1).pdf", self.ok("order"))

    def test_a_closed_proof_with_brackets_in_its_name_carries_its_version(self):  # beside them
        report = self.doc("docs/Report [signed].md", "see [source](source.md)\n")
        self.doc("docs/source.md")
        self.ok("todo", "expect", "1.1", "[run: x]")
        self.ok("todo", "done", "1.1", "file:docs/Report [signed].md", "run:x → ok", "report written")
        self.ok("todo", "cancel", "1.2", "not needed here")
        self.ok("phase", "close", "1", "report kept", "--reflect", "r", "--align", "a", "--howto", "none: a probe")
        self.ok("mv", "docs/source.md", "docs/appendix.md")
        pf = next((self.c / "phases").glob("1-*.md"))
        self.assertIn(f"· #{commands._fingerprint(report)}", pf.read_text(encoding="utf-8"))


class RoundFour(Case):  # Codex, acceptance of phase 76, round 3
    def test_a_line_break_in_a_name_gets_a_door_that_runs_on_one_line(self):  # 76.1
        (self.c / "docs").mkdir()
        (self.c / "docs" / "Meeting\nNotes.md").write_text("x\n", encoding="utf-8")
        code, out, err = run("todo", "done", "1.1", "file:docs/Meeting\nNotes.md", "kept")
        self.assertEqual(code, 4, out + err)
        first = err.splitlines()[0]
        self.assertIn("a line break", first)
        door = re.search(r"rename it first: (el mv .+?), then", first).group(1)
        self.assertIn("$'docs/Meeting\\nNotes.md'", door, "one line, as zsh and bash read it back")
        self.ok("mv", "docs/Meeting\nNotes.md", "docs/Meeting-Notes.md")  # what $'…' gives the shell
        self.ok("todo", "done", "1.1", "file:docs/Meeting-Notes.md", "kept")

    def test_a_crlf_definition_follows_and_retires(self):  # 76.3, 76.5
        index = self.c / "docs" / "index.md"
        index.parent.mkdir()
        index.write_bytes(b"# i\r\nsummary: i\r\n\r\nsee [the minutes][m]\r\n\r\n[m]: notes.md\r\n")
        self.doc("docs/notes.md")
        self.ok("mv", "docs/notes.md", "docs/Meeting Notes.md")
        self.assertIn(b"[m]: <Meeting Notes.md>\r\n", index.read_bytes(), "rewritten, its line ends kept")
        (self.c / "docs" / "Meeting Notes.md").unlink()
        self.assertIn("1 link(s) now literal text", self.ok("relink", "docs/Meeting Notes.md", "none"))
        self.assertNotIn("Meeting Notes.md", self.ok("order"))

    def test_a_crlf_definition_outside_the_project_retires(self):  # 76.5
        gone = Path(tempfile.gettempdir()).resolve() / f"el gone {uuid.uuid4().hex[:8]}" / "Meeting.pdf"
        index = self.c / "docs" / "index.md"
        index.parent.mkdir()
        index.write_bytes(f"# i\r\nsummary: i\r\n\r\n[m]: <{gone}>\r\n".encode())
        self.assertIn(str(gone), self.ok("order"))
        self.assertIn("1 link(s) now literal text", self.ok("relink", str(gone), "none"))
        self.assertNotIn(str(gone), self.ok("order"))

    def test_a_folder_moved_onto_a_name_with_a_space_keeps_its_definition_readable(self):  # 76.3
        index = self.doc("docs/index.md", "see [the minutes][minutes]\n\n[minutes]: minutes/a.md\n")
        self.doc("docs/minutes/a.md")
        self.ok("readme", "add", "context", "the index: [index](docs/index.md)")  # a root, so reach counts (F21)
        self.ok("mv", "docs/minutes/a.md", "docs/Meeting Minutes/a.md")
        self.assertIn("[minutes]: <Meeting Minutes/a.md>", index.read_text(encoding="utf-8"))
        order_out = self.ok("order")
        self.assertNotIn("Meeting Minutes/a.md", order_out, "read through the definition: live, and not broken")


class RoundFive(Case):  # Codex, acceptance of phase 76, round 4
    def test_a_tab_in_a_name_is_refused_with_a_door_that_runs(self):  # 76.1: the journal writes a tab as a space
        (self.c / "docs").mkdir()
        (self.c / "docs" / "Meeting\tNotes.md").write_text("x\n", encoding="utf-8")
        code, out, err = run("todo", "done", "1.1", "file:docs/Meeting\tNotes.md", "kept")
        self.assertEqual(code, 4, out + err)
        self.assertIn("a tab", err.splitlines()[0])
        self.assertIn("$'docs/Meeting\\tNotes.md'", err.splitlines()[0])
        self.ok("mv", "docs/Meeting\tNotes.md", "docs/Meeting-Notes.md")
        self.ok("todo", "done", "1.1", "file:docs/Meeting-Notes.md", "kept")
        self.assertNotIn("broken link", self.ok("order"))

    def test_a_title_with_escaped_quotes_follows(self):  # 76.3
        notes = self.doc("docs/notes.md", 'see [minutes](minutes.md "The \\"draft\\" minutes")\n\n'
                                          '[m]: minutes.md "The \\"draft\\" minutes"\n')
        self.doc("docs/minutes.md")
        self.ok("mv", "docs/minutes.md", "docs/final.md")
        text = notes.read_text(encoding="utf-8")
        self.assertIn('[minutes](final.md "The \\"draft\\" minutes")', text)
        self.assertIn('[m]: final.md "The \\"draft\\" minutes"', text)

    def test_retiring_a_crlf_definition_keeps_its_line_end(self):  # 76.3
        index = self.c / "docs" / "index.md"
        index.parent.mkdir()
        index.write_bytes(b"# i\r\nsummary: i\r\n\r\nsee [m]\r\n\r\n[m]: gone.md\r\n")
        self.ok("relink", "docs/gone.md", "none")
        self.assertIn(b"`[m]: gone.md`\r\n", index.read_bytes())

    def test_a_dead_reading_wins_over_a_live_file_of_the_same_spelling(self):  # 76.5
        self.doc("records/report.md")  # live, at the case root
        self.ok("readme", "add", "context", "the report: [report](records/report.md)")
        self.doc("docs/note.md", "see [r]\n\n[r]: <records/report.md>\n")  # from docs/: docs/records/report.md, gone
        self.assertIn("docs/note.md → records/report.md", self.ok("order"))
        self.ok("relink", "records/report.md", "none")
        self.assertNotIn("docs/note.md → records/report.md", self.ok("order"))
        self.assertTrue((self.c / "records" / "report.md").exists())
        self.assertIn("](records/report.md)", (self.c / "README.md").read_text(encoding="utf-8"), "the live link stays")


class RoundSix(Case):  # Codex, acceptance of phase 76, round 5
    def door_then_done(self, name: str, ref: str = "1.1"):
        code, out, err = run("todo", "done", ref, f"file:{name}", "kept")
        self.assertEqual(code, 4, out + err)
        door = re.search(r"rename it first: (el mv .+?), then", err.splitlines()[0])
        self.assertIsNotNone(door, err)
        argv = shlex.split(door.group(1))[1:]
        self.ok(*argv)
        self.ok("todo", "done", ref, f"file:{argv[-1]}", "kept")
        return argv[-1]

    def test_a_taken_rename_gets_the_next_free_one(self):  # 76.1
        (self.c / "docs").mkdir()
        (self.c / "docs" / "Meeting ] Notes.md").write_text("x\n", encoding="utf-8")
        (self.c / "docs" / "Meeting - Notes.md").write_text("y\n", encoding="utf-8")
        self.assertEqual(self.door_then_done("docs/Meeting ] Notes.md"), "docs/Meeting - Notes-2.md")

    def test_a_name_read_as_a_path_and_a_title_gets_a_door(self):  # 76.1: `Report (draft)` with no extension
        (self.c / "docs").mkdir()
        (self.c / "docs" / "Report (draft)").write_text("x\n", encoding="utf-8")
        self.door_then_done("docs/Report (draft)")
        code, out, err = run("check")
        self.assertIn("violations: 0", out + err)

    def test_mv_of_a_crlf_document_keeps_its_line_ends(self):  # 76.3
        index = self.c / "docs" / "index.md"
        index.parent.mkdir()
        index.write_bytes(b"# i\r\nsummary: i\r\n\r\nsee [m]\r\n\r\n[m]: notes.md\r\n")
        self.doc("docs/notes.md")
        self.ok("mv", "docs/index.md", "archive/index.md")
        moved = (self.c / "archive" / "index.md").read_bytes()
        self.assertIn(b"[m]: ../docs/notes.md\r\n", moved)
        self.assertNotIn(b"\n", moved.replace(b"\r\n", b""), "every line end stays CRLF")

    def test_a_title_holding_code_follows(self):  # 76.3
        notes = self.doc("docs/index.md", "see [x](notes.md \"see `code` here\")\n")
        self.doc("docs/notes.md")
        self.ok("mv", "docs/notes.md", "docs/final.md")
        self.assertIn('[x](final.md "see `code` here")', notes.read_text(encoding="utf-8"))

    def test_a_definition_in_a_journal_body_line_retires_by_the_printed_path(self):  # 76.5
        gone = Path(tempfile.gettempdir()).resolve() / f"el-review-{uuid.uuid4().hex[:8]}" / "report.pdf"
        self.ok("log", "DECISION", f"the report is filed · instead of mail · it is the record\n[m]: {gone}")
        self.assertIn(str(gone), self.ok("order"))
        self.assertIn("1 link(s) now literal text", self.ok("relink", str(gone), "none"))
        self.assertNotIn(str(gone), self.ok("order"))

    def test_a_retired_definition_keeps_its_backticks(self):  # beside them
        index = self.doc("docs/index.md", "see [r]\n\n[r]: gone.md \"Read the `draft` version\"\n")
        self.ok("relink", "docs/gone.md", "none")
        self.assertIn('``[r]: gone.md "Read the `draft` version"``', index.read_text(encoding="utf-8"))


class RoundSeven(Case):  # Codex, acceptance of phase 76, round 6
    def test_a_hash_in_a_name_is_a_file_not_an_anchor(self):  # 76.1
        self.doc("docs/Meeting #1.md")
        self.ok("todo", "done", "1.1", "file:docs/Meeting #1.md", "kept")
        code, out, err = run("check")
        self.assertIn("violations: 0", out + err)
        self.ok("mv", "docs/Meeting #1.md", "docs/Meeting 1.md")
        self.assertIn("](docs/Meeting 1.md)", self.todo())

    def test_a_folder_el_cannot_read_back_gets_a_rename_of_the_folder(self):  # 76.1
        (self.c / "docs" / "Meeting (draft").mkdir(parents=True)
        (self.c / "docs" / "Meeting (draft" / "Notes.md").write_text("x\n", encoding="utf-8")
        code, out, err = run("todo", "done", "1.1", "file:docs/Meeting (draft/Notes.md", "kept")
        self.assertEqual(code, 4, out + err)
        argv = shlex.split(re.search(r"rename it first: (el mv .+?), then", err.splitlines()[0]).group(1))[1:]
        self.ok(*argv)
        self.ok("todo", "done", "1.1", f"file:{argv[-1]}", "kept")
        code, out, err = run("check")
        self.assertIn("violations: 0", out + err)

    def test_a_definition_onto_a_name_that_reads_as_a_title_takes_brackets(self):  # 76.3
        index = self.doc("docs/index.md", "see [r]\n\n[r]: Notes.md\n")
        self.doc("docs/Notes.md")
        self.ok("readme", "add", "context", "the index: [index](docs/index.md)")
        self.ok("mv", "docs/Notes.md", "docs/Meeting (draft)")
        self.assertIn("[r]: <Meeting (draft)>", index.read_text(encoding="utf-8"))
        out = self.ok("mv", "docs/Meeting (draft)", "docs/Minutes.md")
        self.assertNotIn("no links pointed at it", out)
        self.assertIn("[r]: <Minutes.md>", index.read_text(encoding="utf-8"))
        self.assertNotIn("Meeting", self.ok("order"))

    def test_order_prints_a_target_with_code_in_it_as_written(self):  # 76.5
        gone = Path(tempfile.gettempdir()).resolve() / f"el-{uuid.uuid4().hex[:8]}" / "Report `draft`.pdf"
        self.doc("docs/index.md", f'see [report](<{gone}> "Report")\n')
        self.assertIn(str(gone), self.ok("order"))
        self.assertIn("1 link(s) now literal text", self.ok("relink", str(gone), "none"))
        self.assertNotIn(gone.name, self.ok("order"))

    def test_relink_none_retires_every_dead_reading_without_asking(self):  # 76.5
        self.ok("log", "DECISION", "see [case copy](docs/gone.md) and [project copy](../../docs/gone.md) · instead of one · both were kept")
        out = self.ok("relink", "docs/gone.md", "none")
        self.assertIn("2 gone files read so", out)
        self.assertNotIn("gone.md", self.ok("order").replace("`", ""))


class RoundEight(Case):  # Codex, acceptance of phase 76, round 7
    def test_the_on_disk_rename_makes_its_folder(self):  # 76.1
        self.doc("docs/Notes.md")
        self.ok("todo", "done", "1.1", "file:docs/Notes.md", "kept")
        (self.c / "Review (draft").mkdir()
        os.rename(self.c / "docs" / "Notes.md", self.c / "Review (draft" / "Notes.md")
        code, out, err = run("relink", "docs/Notes.md", "Review (draft/Notes.md")
        self.assertEqual(code, 4, out + err)
        door = re.search(r"rename it on disk to a name el reads back: (.+?), then (el relink .+)$", err.splitlines()[0])
        import subprocess
        self.assertEqual(subprocess.run(door.group(1), shell=True, executable="/bin/zsh" if os.path.exists("/bin/zsh") else None,
                                        cwd=self.tmp.name).returncode, 0, door.group(1))
        self.ok(*shlex.split(door.group(2))[1:])
        code, out, err = run("check")
        self.assertIn("violations: 0", out + err)

    def test_a_project_file_proof_is_not_relinked_onto_a_name_el_cannot_read_back(self):  # 76.1: no version, still a proof
        src = Path(self.tmp.name) / "notes.txt"
        src.write_text("x\n", encoding="utf-8")
        self.ok("todo", "done", "1.1", "file:notes.txt", "kept")
        os.rename(src, Path(self.tmp.name) / "Meeting (draft.txt")
        code, out, err = run("relink", "../../notes.txt", "../../Meeting (draft.txt")
        self.assertEqual(code, 4, out + err)

    def test_a_crlf_definition_with_code_in_its_path_is_named_dead(self):  # 76.3
        index = self.c / "docs" / "index.md"
        index.parent.mkdir()
        index.write_bytes(b'# i\r\nsummary: i\r\n\r\nSee [report][r].\r\n\r\n[r]: Report-`draft`.pdf "Archived copy"\r\n')
        self.ok("readme", "add", "context", "the index: [index](docs/index.md)")
        self.assertIn("docs/index.md → Report-`draft`.pdf", self.ok("order"))

    def test_relink_takes_an_outside_path_with_code_as_order_prints_it(self):  # 76.5
        self.doc("docs/index.md", "see [report](<../../../../outside-el-test/Report `draft`.pdf>)\n")
        printed = re.search(r"docs/index\.md → (.+?\.pdf)", self.ok("order")).group(1)
        self.assertEqual(printed, "../../../../outside-el-test/Report `draft`.pdf")
        self.assertIn("1 link(s) now literal text", self.ok("relink", printed, "none"))
        self.assertNotIn("Report", self.ok("order"))

    def test_relink_of_a_folder_names_a_door_that_works(self):  # beside them
        (self.c / "docs").mkdir()
        code, out, err = run("relink", "docs", "archive")
        self.assertEqual(code, 2, out + err)
        self.assertNotIn("el mv old/ new/", err)
        self.assertIn("el relink docs/<file> <where it is now>", err)


class RoundNine(Case):  # Codex, acceptance of phase 76, round 8: the doors el printed itself
    def test_a_file_where_the_renamed_folder_would_go_is_stepped_around(self):
        (self.c / "Review (draft").mkdir()
        (self.c / "Review (draft" / "Notes.md").write_text("x\n", encoding="utf-8")
        (self.c / "Review -draft").write_text("a file\n", encoding="utf-8")
        code, out, err = run("todo", "done", "1.1", "file:Review (draft/Notes.md", "kept")
        self.assertEqual(code, 4, out + err)
        argv = shlex.split(re.search(r"rename it first: (el mv .+?), then", err.splitlines()[0]).group(1))[1:]
        self.assertFalse(argv[-1].startswith("Review -draft/"), argv)
        self.ok(*argv)
        self.ok("todo", "done", "1.1", f"file:{argv[-1]}", "kept")

    def test_a_project_file_el_cannot_read_back_gets_a_shell_rename(self):
        import subprocess
        (Path(self.tmp.name) / "Report ] draft.md").write_text("x\n", encoding="utf-8")
        code, out, err = run("todo", "done", "1.1", "file:Report ] draft.md", "kept")
        self.assertEqual(code, 4, out + err)
        door = re.search(r"rename it first: (mv -- .+?), then (el todo done .+)$", err.splitlines()[0])
        self.assertIsNotNone(door, err)
        self.assertEqual(subprocess.run(door.group(1), shell=True, cwd=self.tmp.name).returncode, 0)
        argv = shlex.split(door.group(2))[1:]
        self.ok(*[a for a in argv if a != "…"], "kept")

    def test_two_spaces_in_a_row_are_refused_as_the_journal_would_fold_them(self):
        (self.c / "docs").mkdir()
        (self.c / "docs" / "a  b.md").write_text("x\n", encoding="utf-8")
        code, out, err = run("todo", "done", "1.1", "file:docs/a  b.md", "kept")
        self.assertEqual(code, 4, out + err)
        self.assertIn("two spaces in a row", err.splitlines()[0])


class RoundTen(Case):  # Codex, acceptance of phase 76, round 9 — inside the bound
    def rename_door(self, name: str):
        import subprocess
        code, out, err = run("todo", "done", "1.1", f"file:{name}", "kept")
        self.assertEqual(code, 4, out + err)
        door = re.search(r"rename it first: (el mv .+?), then", err.splitlines()[0])
        self.assertIsNotNone(door, err)
        el = str(Path(__file__).resolve().parents[1] / "bin" / "el")  # run as printed, by a shell that reads $'…'
        shell = "/bin/zsh" if os.path.exists("/bin/zsh") else "/bin/bash"
        done = subprocess.run(el + door.group(1)[2:], shell=True, executable=shell, cwd=self.tmp.name,
                              capture_output=True, text=True, stdin=subprocess.DEVNULL)
        self.assertEqual(done.returncode, 0, door.group(1) + done.stdout + done.stderr)
        argv = shlex.split(door.group(1).replace("$'", "'"))[1:]  # the new name has no control character: plain quoting
        self.ok("todo", "done", "1.1", f"file:{argv[-1]}", "kept")
        return argv

    def test_a_path_starting_with_a_dash_gets_a_door_with_two_dashes(self):
        (self.c / "-Report].pdf").write_bytes(b"pdf")
        argv = self.rename_door("-Report].pdf")
        self.assertEqual(argv[1], "--")

    def test_a_line_break_at_the_end_of_a_name_is_kept_and_refused(self):
        (self.c / "docs").mkdir()
        (self.c / "docs" / "Note.pdf\n").write_bytes(b"pdf")
        (self.c / "docs" / "Note.pdf").write_bytes(b"other")  # the trimmed name is another file
        self.rename_door("docs/Note.pdf\n")
        self.assertNotIn("](docs/Note.pdf)", self.todo())

    def test_invisible_characters_get_a_rename(self):
        for k, ch in enumerate(("\u0080", "\u200b"), 1):
            (self.c / f"Report{ch}{k}.pdf").write_bytes(b"pdf")
            self.rename_door(f"Report{ch}{k}.pdf")

    def test_a_free_name_however_many_are_taken(self):
        (self.c / "docs").mkdir()
        (self.c / "docs" / "Notes ].pdf").write_bytes(b"pdf")
        for stem in ("Notes -", "Notes--"):
            (self.c / "docs" / f"{stem}.pdf").write_bytes(b"x")
            for k in range(2, 20):
                (self.c / "docs" / f"{stem}-{k}.pdf").write_bytes(b"x")
        self.assertEqual(self.rename_door("docs/Notes ].pdf")[-1], "docs/Notes --20.pdf")

    def test_a_crlf_document_with_a_closed_fence_keeps_its_later_links_visible(self):
        index = self.c / "docs" / "index.md"
        index.parent.mkdir()
        index.write_bytes(b'# i\r\nsummary: i\r\n\r\n```\r\ncode\r\n```\r\n\r\n[report](<Quarterly report.pdf> "the copy")\r\n'
                          b'\r\n[r]: <Quarterly report.pdf> "the copy"\r\n')
        (self.c / "docs" / "Quarterly report.pdf").write_bytes(b"pdf")
        self.ok("mv", "docs/Quarterly report.pdf", "docs/Q4 report.pdf")
        body = index.read_bytes()
        self.assertIn(b'[report](<Q4 report.pdf> "the copy")\r\n', body)
        self.assertIn(b'[r]: <Q4 report.pdf> "the copy"\r\n', body)

    def test_order_names_the_door_for_a_dead_path_starting_with_a_dash(self):
        self.doc("docs/index.md", "see [x](<-missing.pdf>)\n")
        out = self.ok("order")
        door = re.search(r"gone for good or an example: (el relink .+? none)", out).group(1)
        self.assertEqual(shlex.split(door), ["el", "relink", "--", "-missing.pdf", "none"])
        self.assertIn("1 link(s) now literal text", self.ok("relink", "--", "docs/-missing.pdf", "none"))

    def test_pointing_two_dead_files_of_the_same_words_elsewhere_asks(self):
        (self.c / "notes.md").write_text("[x](records/shared.pdf)\n", encoding="utf-8")
        self.doc("docs/index.md", "[x](records/shared.pdf)\n")
        (self.c / "replacement.pdf").write_bytes(b"pdf")
        code, out, err = run("relink", "records/shared.pdf", "replacement.pdf")
        self.assertEqual(code, 2, out + err)
        self.assertIn("2 gone files", err)

    def test_the_absolute_path_the_refusal_lists_is_taken_outside_the_project_too(self):
        rel = "../../../../el-outside-test/shared.pdf"
        self.doc("docs/index.md", f"[x]({rel})\n")
        self.doc("docs/deep/index.md", f"[x]({rel})\n")
        (self.c / "replacement.pdf").write_bytes(b"pdf")
        code, out, err = run("relink", rel, "replacement.pdf")
        self.assertEqual(code, 2, out + err)
        listed = re.search(r"gone files: (\S+)", err).group(1)
        self.ok("relink", listed, "replacement.pdf")


class RoundEleven(Case):  # Codex, acceptance of phase 76, round 10 — inside the bound
    def shell(self, line: str):
        import subprocess
        el = str(Path(__file__).resolve().parents[1] / "bin" / "el")
        line = re.sub(r"(^|&& )el ", lambda m: m.group(1) + el + " ", line)
        sh = "/bin/zsh" if os.path.exists("/bin/zsh") else "/bin/bash"
        return subprocess.run(line, shell=True, executable=sh, cwd=self.tmp.name, capture_output=True, text=True,
                              stdin=subprocess.DEVNULL)

    def test_relink_keeps_a_line_break_at_the_end_of_the_new_name(self):  # 76.1
        self.doc("docs/Original.md")
        self.ok("todo", "done", "1.1", "file:docs/Original.md", "kept")
        os.rename(self.c / "docs" / "Original.md", self.c / "docs" / "Final.md\n")
        self.doc("docs/Final.md")  # another file under the trimmed name
        code, out, err = run("relink", "docs/Original.md", "docs/Final.md\n")
        self.assertEqual(code, 4, out + err)
        self.assertNotIn("](docs/Final.md)", self.todo())

    def test_the_relink_continuation_keeps_two_dashes(self):  # 76.1
        (self.c / "-Report.md").write_text("x\n", encoding="utf-8")
        self.ok("todo", "done", "1.1", "file:./-Report.md", "kept")
        os.rename(self.c / "-Report.md", self.c / "-Final].md")
        code, out, err = run("relink", "--", "-Report.md", "-Final].md")
        self.assertEqual(code, 4, out + err)
        door = re.search(r"rename it on disk to a name el reads back: (.+?), then (el relink .+)$", err.splitlines()[0])
        self.assertEqual(self.shell(door.group(1)).returncode, 0)
        done = self.shell(door.group(2))
        self.assertEqual(done.returncode, 0, door.group(2) + done.stderr)

    def test_a_project_file_in_a_folder_el_cannot_read_back_gets_a_folder_rename(self):  # 76.1
        (Path(self.tmp.name) / "Meeting (draft").mkdir()
        (Path(self.tmp.name) / "Meeting (draft" / "Notes.md").write_text("x\n", encoding="utf-8")
        code, out, err = run("todo", "done", "1.1", "file:Meeting (draft/Notes.md", "kept")
        self.assertEqual(code, 4, out + err)
        door = re.search(r"rename it first: (.+?), then (el todo done .+)$", err.splitlines()[0])
        self.assertIsNotNone(door, err)
        self.assertEqual(self.shell(door.group(1)).returncode, 0, door.group(1))
        argv = shlex.split(door.group(2))[1:]
        self.ok(*[x for x in argv if x != "…"], "kept")

    def test_a_blocked_folder_takes_the_next_free_name(self):  # 76.1
        (self.c / "Review(draft").mkdir()
        (self.c / "Review(draft" / "Notes.md").write_text("x\n", encoding="utf-8")
        (self.c / "Review-draft").write_text("a file\n", encoding="utf-8")
        code, out, err = run("todo", "done", "1.1", "file:Review(draft/Notes.md", "kept")
        self.assertEqual(code, 4, out + err)
        argv = shlex.split(re.search(r"rename it first: (el mv .+?), then", err.splitlines()[0]).group(1))[1:]
        self.ok(*argv)
        self.ok("todo", "done", "1.1", f"file:{argv[-1]}", "kept")

    def test_a_spaced_name_with_no_extension_is_refused_with_a_door(self):  # 76.1: words to the rewriting doors
        (self.c / "Meeting Notes").write_text("x\n", encoding="utf-8")
        code, out, err = run("todo", "done", "1.1", "file:Meeting Notes", "kept")
        self.assertEqual(code, 4, out + err)
        argv = shlex.split(re.search(r"rename it first: (el mv .+?), then", err.splitlines()[0]).group(1))[1:]
        self.ok(*argv)
        self.ok("todo", "done", "1.1", f"file:{argv[-1]}", "kept")

    def test_a_crlf_backtick_left_open_does_not_cross_a_blank_line(self):  # 76.3
        index = self.c / "docs" / "index.md"
        index.parent.mkdir()
        index.write_bytes(b'# i\r\nsummary: i\r\n\r\na ` left open\r\n\r\n[report](<Quarterly report.pdf> "see `draft`")\r\n'
                          b'\r\n[r]: <Quarterly report.pdf> "see `draft`"\r\n')
        (self.c / "docs" / "Quarterly report.pdf").write_bytes(b"pdf")
        self.ok("mv", "docs/Quarterly report.pdf", "docs/Q4 report.pdf")
        body = index.read_bytes()
        self.assertIn(b"[report](<Q4 report.pdf>", body)
        self.assertIn(b"[r]: <Q4 report.pdf>", body)

    def test_a_journal_headline_is_no_definition(self):  # 76.5: Order and relink read it alike
        self.ok("log", "DECISION", "[r]: /missing-example/report.pdf · instead of mail · quoted")
        self.assertNotIn("/missing-example/report.pdf", self.ok("order"))

    def test_relink_names_live_files_and_the_door_that_moves_them(self):  # 76.5
        for d in ("one", "two"):
            self.doc(f"docs/{d}/index.md", "[r](report.pdf)\n")
            (self.c / "docs" / d / "report.pdf").write_bytes(b"pdf")
        (self.c / "docs" / "replacement.pdf").write_bytes(b"pdf")
        code, out, err = run("relink", "report.pdf", "docs/replacement.pdf")
        self.assertEqual(code, 4, out + err)
        self.assertIn("2 file(s) that exist", err)
        self.assertIn("el mv", err)


class WrittenThenRead(Case):  # Codex, acceptance of phase 76, round 11: the writer reads its own link back
    def test_every_form_el_writes_into_a_document_is_read_back(self):  # 76.3 — the property, not a list of bad names
        names = ["Report(draft.pdf", "Report)draft.pdf", "Meeting (draft)", "a b.pdf", "a (1).pdf", "plain.pdf",
                 "(x) y.pdf", "Meeting Notes", "x [1].pdf"]
        for title in ("", ' "Archived"', " 'see (it)'", " (kept)"):
            index = self.doc("docs/index.md", f"[r](start.pdf{title})\n\n[d]: start.pdf{title}\n")
            (self.c / "docs" / "start.pdf").write_bytes(b"pdf")
            here = "start.pdf"
            for name in names + ["start.pdf"]:
                with self.subTest(title=title, name=name):
                    self.ok("mv", f"docs/{here}", f"docs/{name}")
                    here = name
                    text = index.read_text(encoding="utf-8")
                    self.assertEqual(sum(1 for x in order.link_targets_as_written(text)
                                         if order.link_parts(x, index.parent).path == name), 2, text)
                    self.assertEqual(text.count(title) if title else 2, 2, text)

    def test_a_lone_backtick_is_refused_at_every_door(self):  # 76.1: it opens code over the proof line
        self.doc("docs/Report`draft.md")
        code, out, err = run("todo", "done", "1.1", "file:docs/Report`draft.md", "kept")
        self.assertEqual(code, 4, out + err)
        self.doc("docs/Report.md")
        self.ok("todo", "done", "1.1", "file:docs/Report.md", "kept")
        self.assertEqual(run("mv", "docs/Report.md", "docs/Re`port.md")[0], 4)
        os.rename(self.c / "docs/Report.md", self.c / "docs/Re`port.md")
        self.assertEqual(run("relink", "docs/Report.md", "docs/Re`port.md")[0], 4)

    def test_the_continuation_has_two_dashes_when_only_the_new_name_needs_them(self):  # 76.1
        self.ok("todo", "done", "1.1", "file:" + self.doc("docs/../Original.txt").name, "kept")
        os.rename(self.c / "Original.txt", self.c / "-Final].txt")
        code, out, err = run("relink", "--", "Original.txt", "-Final].txt")
        self.assertEqual(code, 4, out + err)
        self.assertEqual(shlex.split(err.splitlines()[0].rsplit(", then ", 1)[1]),
                         ["el", "relink", "--", "Original.txt", "-Final-.txt"])

    def test_a_file_called_none_and_a_line_break_is_a_file(self):  # 76.1
        self.ok("todo", "done", "1.1", "file:" + self.doc("docs/../Original.txt").name, "kept")
        os.rename(self.c / "Original.txt", self.c / "none\n")
        before = self.todo()
        self.assertEqual(run("relink", "Original.txt", "none\n")[0], 4)
        self.assertEqual(self.todo(), before)

    def test_a_leading_space_order_prints_is_the_names_own(self):  # 76.5
        self.doc("docs/index.md", "[old](< old.pdf>)\n\n[r]: < old.pdf>\n")
        self.assertIn("docs/index.md →  old.pdf", self.ok("order"))
        self.assertIn("2 link(s) now literal text", self.ok("relink", " old.pdf", "none"))
        self.assertNotIn("old.pdf", self.ok("order"))

    def test_two_gone_readings_are_asked_however_each_is_spelled(self):  # 76.5
        self.ok("log", "DECISION", "kept in [a](./report.pdf) · instead of mail · it is the record")
        self.doc("docs/index.md", "[old](report.pdf)\n")
        (self.c / "docs" / "new.pdf").write_bytes(b"pdf")
        code, out, err = run("relink", "report.pdf", "docs/new.pdf")
        self.assertEqual(code, 2, out + err)
        self.assertIn("2 gone files", err)


class RetiredThenRead(Case):  # Codex, acceptance of phase 76, round 12
    def test_retiring_one_link_never_hides_another(self):  # 76.5 — the property: what stood stays readable
        for ticks in ("", "`d`", "``d``", "```d```", "`a` ``b``", "`a` ``b`` ```c```"):
            for lead in ("", "see ", "> "):
                for link in (f'[x](Review.pdf "See {ticks}")', f"[x](<Review.pdf>) {ticks}", f'[r]: Review.pdf "See {ticks}"'):
                    with self.subTest(ticks=ticks, lead=lead, link=link):
                        index = self.doc("docs/Index.md", f"{lead}{link}\n\n[r2]: Review.pdf\n\n[next](Appendix.pdf)\n")
                        before = [order.link_parts(x).path for x in order.link_targets_as_written(index.read_text(encoding="utf-8"))]
                        self.ok("relink", "docs/Review.pdf", "none")
                        text = index.read_text(encoding="utf-8")
                        left = [order.link_parts(x).path for x in order.link_targets_as_written(text)]
                        self.assertEqual(left, [x for x in before if x != "Review.pdf"], text)
                        self.assertIn("Appendix.pdf", left)

    def test_a_closed_crlf_phase_file_keeps_its_line_ends(self):  # 76.3
        report = self.doc("docs/report.md", '[data](data.pdf "Original file")\n')
        (self.c / "docs" / "data.pdf").write_bytes(b"pdf")
        self.ok("todo", "expect", "1.1", "[run: x]")
        self.ok("todo", "done", "1.1", "file:docs/report.md", "run:x → ok", "kept")
        self.ok("todo", "cancel", "1.2", "not needed here")
        self.ok("phase", "close", "1", "kept", "--reflect", "r", "--align", "a", "--howto", "none: a probe")
        pf = next((self.c / "phases").glob("1-*.md"))
        pf.write_bytes(pf.read_bytes().replace(b"\n", b"\r\n"))
        self.ok("mv", "docs/data.pdf", "docs/data (final).pdf")
        raw = pf.read_bytes()
        self.assertNotIn(b"\n", raw.replace(b"\r\n", b""))
        self.assertIn(commands._fingerprint(report).encode(), raw)

    def test_a_name_that_begins_with_a_space_gets_doors_that_run(self):  # 76.1
        (self.c / " Report].md").write_text("x\n", encoding="utf-8")
        code, out, err = run("todo", "done", "1.1", "file:./ Report].md", "kept")
        self.assertEqual(code, 4, out + err)
        argv = shlex.split(re.search(r"rename it first: (el mv .+?), then", err.splitlines()[0]).group(1))[1:]
        self.ok(*argv)
        self.ok("todo", "done", "1.1", f"file:{argv[-1]}", "kept")
        self.doc("docs/Second.md")
        self.ok("todo", "done", "1.2", "file:docs/Second.md", "kept")
        os.rename(self.c / "docs/Second.md", self.c / " Second].md")
        code, out, err = run("relink", "docs/Second.md", "./ Second].md")
        self.assertEqual(code, 4, out + err)
        door = re.search(r"el reads back: mv -- (.+?), then (el relink .+)$", err.splitlines()[0])
        os.rename(*shlex.split(door.group(1)))
        self.ok(*shlex.split(door.group(2))[1:])


class RoundThirteen(Case):  # Codex, acceptance of phase 76, round 13 — what it called live use
    def test_facts_reads_a_knowledge_link_as_every_door_does(self):  # 76.3
        self.doc("docs/Research.md")
        self.doc("docs/Research #2.md")
        self.ok("readme", "add", "context", 'knowledge: [line](docs/Research.md:2 "Caption")')
        self.ok("readme", "add", "context", 'knowledge: [hash](<docs/Research #2.md> "Caption")')
        out = self.ok("facts")
        self.assertIn("Research.md", out)
        self.assertIn("Research #2.md", out)

    def test_retiring_the_page_of_a_preview_leaves_the_picture_a_link(self):  # 76.5
        index = self.doc("docs/index.md", "[![preview](preview.png)](report.pdf)\n")
        self.ok("relink", "docs/report.pdf", "none")
        self.assertNotIn("report.pdf", self.ok("order"))
        self.assertIn("docs/index.md → preview.png", self.ok("order"))
        (self.c / "docs" / "preview.png").write_bytes(b"png")
        self.ok("mv", "docs/preview.png", "docs/final.png")
        self.assertIn("![preview](final.png)", index.read_text(encoding="utf-8"))

    def test_a_link_quoted_in_code_is_no_second_reading(self):  # 76.5
        index = self.doc("docs/index.md", "[old](reports/Report.pdf)\n")
        self.ok("log", "DECISION", "written `[old](reports/Report.pdf)` · instead of words · as an example")
        (self.c / "docs" / "new.pdf").write_bytes(b"pdf")
        self.ok("relink", "reports/Report.pdf", "docs/new.pdf")
        self.assertIn("[old](new.pdf)", index.read_text(encoding="utf-8"))

    def test_the_move_door_of_a_live_file_runs_as_printed(self):  # 76.5
        (self.c / "docs").mkdir()
        (self.c / "docs" / "Quarterly report.pdf").write_bytes(b"pdf")
        index = self.doc("docs/index.md", "[q](<Quarterly report.pdf>)\n")
        code, out, err = run("relink", "docs/Quarterly report.pdf", "docs/Final report.pdf")
        self.assertEqual(code, 4, out + err)
        self.ok(*shlex.split(re.search(r"in one go: (el mv .+)$", err.splitlines()[0]).group(1))[1:])
        self.assertIn("[q](<Final report.pdf>)", index.read_text(encoding="utf-8"))

    def test_neighbouring_links_retire_apart(self):  # 76.5
        for text in ('[A](old.pdf "See `a`")[B](old.pdf)\n', "[A](old.pdf)[B](old.pdf)\n", "`x`[A](old.pdf)`y`\n"):
            with self.subTest(text=text):
                self.doc("docs/index.md", text + "\n[next](Appendix.pdf)\n")
                self.ok("relink", "docs/old.pdf", "none")
                out = self.ok("order")
                self.assertNotIn("→ old.pdf", out)
                self.assertIn("Appendix.pdf", out)


class OneFinder(Case):  # Codex, acceptance of phase 76, round 14
    def test_no_second_finder_of_links(self):
        """Every round found one more place that looked for links in its own way: this fails on the next."""
        root = Path(order.__file__).parent
        allowed = {("order.py", "_form_reads"), ("order.py", "_link_targets"),  # F21: bare paths too
                   ("commands.py", "_draw_decisions"), ("commands.py", "_note_repeats_proof")}  # links as words, no path read
        seen = set()
        for name in ("order.py", "commands.py", "hints.py"):
            where = ""
            for n, ln in enumerate((root / name).read_text(encoding="utf-8").split("\n"), 1):
                m = re.match(r"def (\w+)", ln)
                where = m.group(1) if m else where
                if (re.search(r"(?<!grammar\.)\b(?:order\.)?(?:LINK_RE|REFDEF_RE)\.(?:sub|finditer|findall|search|fullmatch)\(", ln)
                        or re.search(r"\bre\.(?:sub|finditer|findall|search)\(.*LINK_DEST", ln)):
                    seen.add((name, where))
                    self.assertIn((name, where), allowed, f"{name}:{n} looks for links on its own — order.links is the finder")
        self.assertIn(("order.py", "_form_reads"), seen, "the guard still sees the patterns it guards")

    def test_a_summary_link_with_code_in_it_is_drawn_from_readme(self):  # 76.3
        for link, first, then in (('[the report](Report.pdf "See `R`")', "Report.pdf", "Final report.pdf"),
                                  ("[the report](<Report-`draft`.pdf>)", "Report-`draft`.pdf", "Report-`final`.pdf")):
            with self.subTest(link=link):
                p = self.c / "docs" / "Index.md"
                p.parent.mkdir(exist_ok=True)
                p.write_text(f"# Index\nsummary: See {link}\n", encoding="utf-8")
                (self.c / "docs" / first).write_bytes(b"pdf")
                self.ok("readme", "touch")
                self.assertNotIn("broken link", self.ok("order"))
                self.ok("mv", f"docs/{first}", f"docs/{then}")
                self.assertNotIn("broken link", self.ok("order"))
                self.assertIn(f"docs/{then}", (self.c / "README.md").read_text(encoding="utf-8"))
                (self.c / "docs" / then).unlink()
                self.ok("relink", f"docs/{then}", "none")  # 76.5: the drawn copy goes with its source
                self.assertNotIn("broken link", self.ok("order"))

    def test_a_readme_line_may_link_a_file_with_code_in_its_name(self):
        self.doc("docs/Quarterly `draft`.md")
        self.ok("readme", "add", "context", 'the report: [report](<docs/Quarterly `draft`.md> "See the draft")')

    def test_a_name_that_begins_with_a_hash_gets_a_rename(self):  # 76.1
        (self.c / "#42.md").write_text("x\n", encoding="utf-8")
        code, out, err = run("todo", "done", "1.1", "file:#42.md", "kept")
        self.assertEqual(code, 4, out + err)
        argv = shlex.split(re.search(r"rename it first: (el mv .+?), then", err.splitlines()[0]).group(1))[1:]
        self.ok(*argv)
        self.ok("todo", "done", "1.1", f"file:{argv[-1]}", "kept")

    def test_live_files_of_one_name_are_told_apart(self):  # 76.5
        (self.c / "Draft.pdf").write_bytes(b"a")
        (self.c / "docs").mkdir()
        (self.c / "docs" / "Draft.pdf").write_bytes(b"b")
        (self.c / "Replacement.pdf").write_bytes(b"c")
        index = self.doc("docs/Index.md", "[d](<Draft.pdf>)\n")
        code, out, err = run("relink", "Draft.pdf", "docs/New.pdf")  # only the one in docs/ is linked: its own door
        self.assertEqual(code, 4, out + err)
        self.assertIn("el mv docs/Draft.pdf docs/New.pdf", err)
        self.ok("mv", "docs/Draft.pdf", "docs/New.pdf")
        self.assertIn("[d](<New.pdf>)", index.read_text(encoding="utf-8"))
        self.ok("mv", "docs/New.pdf", "docs/Draft.pdf")
        self.ok("readme", "add", "context", "the draft: [draft](Draft.pdf)")
        code, out, err = run("relink", "Draft.pdf", "Replacement.pdf")
        self.assertEqual(code, 4, out + err)
        self.assertIn("2 file(s) that exist", err)


class WhatOrderNamesTheDoorsReach(Case):
    """The property behind fifteen rounds: every link Order can name is one `mv` follows and `relink … none` retires, and
    no door touches what Order does not read — forms crossed with the places they stand in."""
    FORMS = ["[a](old name.md)", "[a](<old name.md>)", '[a](<old name.md> "cap")', "[a](<old name.md> 'see `x`')", "[`a`](<old name.md>)",
             "[![p](pic.png)](<old name.md>)", "[p [q]](<old name.md>)", "![p](<old name.md>)", "[a](<old name.md#part>)", "[a](<old name.md:12>)", '[a](<old name.md> "a tick: `")',
             "[use `[` to open](<old name.md>)", "[use `](` to aim](<old name.md>)"]
    PLACES = ["{}", "- {} and [next](next.md)", "> {}", "text ` open\n\n{}", "```\n[x](<old name.md>)\n```\n{}", "`[x](<old name.md>)` {}",
              "[r]: <old name.md> \"t\"\n\n{}", "  - {}\n    {}", "{}{}", "{} then `code` and [next](next.md) with `more`"]

    def test_moved_and_retired_exactly_where_order_reads(self):
        def named(text, name):
            return sum(1 for x in order.links(text) for t in [order.link_parts(x.target)] if t is not None and t.path == name)
        for end in ("\n", "\r\n"):
            for place in self.PLACES:
                for form in self.FORMS:
                    text = (place.replace("{}", form) + "\n\n[last](next.md)\n").replace("\n", end)
                    with self.subTest(text=text):
                        n, rest = named(text, "old name.md"), named(text, "next.md") + named(text, "pic.png")
                        self.assertEqual(n, place.count("{}") + (place.startswith("[r]:")), "every one written outside code is seen")
                        self.assertEqual(rest, 1 + place.count("next.md") + place.count("{}") * form.count("pic.png"))
                        for new in ("new.md", "Report(draft.md", "new name.md"):
                            moved, k = commands._rewrite_links(text, self.c, self.c / "old name.md", self.c / new)
                            self.assertEqual((k, named(moved, new), named(moved, "old name.md")), (n, n, 0), moved)
                            self.assertEqual(named(moved, "next.md") + named(moved, "pic.png"), rest, moved)
                        left, k = commands._retire_links(text, self.c, self.c / "old name.md")
                        self.assertEqual((k, named(left, "old name.md")), (n, 0), left)
                        self.assertEqual(named(left, "next.md") + named(left, "pic.png"), rest, left)
                        self.assertEqual(left.count("\r"), text.count("\r"))
                        self.assertEqual(left.replace("`", "").replace(" ", ""), text.replace("`", "").replace(" ", ""), "the words stay")


class RoundFifteen(Case):  # Codex, acceptance of phase 76, round 15
    def test_another_letters_case_of_the_name_is_the_same_file(self):  # 76.1
        p = self.c / "docs" / "Quarterly Report.pdf"
        p.parent.mkdir()
        p.write_bytes(b"pdf")
        if not (self.c / "docs" / "quarterly report.pdf").exists():
            self.skipTest("this disk tells letters' case apart")
        self.ok("todo", "done", "1.1", "file:docs/quarterly report.pdf", "kept")
        self.assertIn("](docs/Quarterly Report.pdf)", self.todo(), "as the disk spells it")
        self.doc("docs/index.md", "[q](<QUARTERLY report.pdf>)\n")
        self.assertEqual(run("mv", "docs/quarterly report.pdf", "docs/Final ] report.pdf")[0], 4)
        self.ok("mv", "docs/quarterly report.pdf", "docs/Final report.pdf")
        self.assertIn("](docs/Final report.pdf)", self.todo())
        self.assertIn("[q](<Final report.pdf>)", (self.c / "docs" / "index.md").read_text(encoding="utf-8"))
        code, out, err = run("check")
        self.assertIn("violations: 0", out + err)

    def test_rename_keeps_the_line_ends_of_a_parked_note(self):  # 76.3
        self.doc("docs/a.md")
        note = Path(self.tmp.name) / ".someday" / "review.md"
        note.parent.mkdir()
        note.write_bytes(f'# r\r\n\r\n[a](../.cases/{self.c.name}/docs/a.md "cap")\r\n'.encode())
        self.ok("--case", self.c.name, "case", "rename", "sample and more", "--by", "owner", "yes, rename it to sample and more")
        raw = note.read_bytes()
        self.assertIn(b"sample-and-more/docs/a.md", raw)
        self.assertNotIn(b"\n", raw.replace(b"\r\n", b""))

    def test_facts_takes_no_example_for_knowledge(self):  # 76.3
        self.doc("docs/source.md")
        self.doc("docs/example.md")
        self.ok("readme", "add", "context", 'knowledge: [source](docs/source.md "Evidence") `[template](docs/example.md "Example")`')
        out = self.ok("facts")
        self.assertIn("docs/source.md", out)
        self.assertNotIn("· template", out)

    def test_link_like_text_in_a_definitions_title_is_the_titles(self):  # 76.3
        line = '[ref]: ../assets/report.pdf "Caption [preview](../assets/cover.png)"'
        index = self.doc("docs/index.md", line + "\n")
        (self.c / "assets").mkdir()
        (self.c / "assets" / "cover.png").write_bytes(b"png")
        self.ok("mv", "assets/cover.png", "assets/final.png")
        self.assertIn(line, index.read_text(encoding="utf-8"))

    def test_a_fenced_example_in_the_journal_is_no_reading(self):  # 76.5
        index = self.doc("docs/index.md", "[report](report.pdf)\n")
        (self.c / "docs" / "replacement.pdf").write_bytes(b"pdf")
        self.ok("log", "DECISION", "how a link is written · instead of words · for the next agent\n~~~md\n[example](report.pdf)\n~~~")
        self.ok("relink", "report.pdf", "docs/replacement.pdf")
        self.assertIn("[report](replacement.pdf)", index.read_text(encoding="utf-8"))
        self.assertIn("[example](report.pdf)", (self.c / "JOURNAL.md").read_text(encoding="utf-8"))

    def test_the_retirement_door_runs_as_printed(self):  # 76.5
        self.doc("docs/index.md", "[scan](<Old Report.pdf>)\n")
        code, out, err = run("relink", "docs/Old Report.pdf", "docs/Missing replacement.pdf")
        self.assertEqual(code, 4, out + err)
        self.assertIn("1 link(s)", self.ok(*shlex.split(re.search(r"an example: (el relink .+)$", err.splitlines()[0]).group(1))[1:]))

    def test_a_path_through_a_gone_folder_opens_where_it_leads(self):  # 76.5
        self.doc("docs/index.md", "[r](archive/../report.pdf)\n")
        (self.c / "docs" / "report.pdf").write_bytes(b"pdf")
        self.assertNotIn("broken link", self.ok("order"))


class RoundSixteen(Case):  # Codex, acceptance of phase 76, round 16
    def rename_of(self, name: str):
        code, out, err = run("todo", "done", "1.1", f"file:{name}", "kept")
        self.assertEqual(code, 4, out + err)
        argv = shlex.split(re.search(r"rename it first: (el mv .+?), then", err.splitlines()[0]).group(1))[1:]
        self.ok(*argv)
        self.ok("todo", "done", "1.1", f"file:{argv[-1]}", "kept")
        return argv[-1]

    def test_the_proposed_name_steps_around_a_dead_shortcut(self):  # 76.1
        (self.c / "docs").mkdir()
        (self.c / "docs" / "Report ] Final.pdf").write_bytes(b"pdf")
        (self.c / "docs" / "Report - Final.pdf").symlink_to(Path(self.tmp.name) / "gone.pdf")
        self.assertEqual(self.rename_of("docs/Report ] Final.pdf"), "docs/Report - Final-2.pdf")

    def test_the_proposed_name_fits_the_disk(self):  # 76.1
        (self.c / "docs").mkdir()
        (self.c / "docs" / ("a" * 250 + "].pdf")).write_bytes(b"pdf")
        (self.c / "docs" / ("a" * 250 + "-.pdf")).write_bytes(b"x")
        self.assertTrue(self.rename_of("docs/" + "a" * 250 + "].pdf").endswith("a-2.pdf"))

    def test_the_proposed_name_is_never_the_word_that_retires(self):  # 76.1
        self.doc("docs/../report.pdf")
        self.ok("todo", "done", "1.1", "file:report.pdf", "kept")
        os.rename(self.c / "report.pdf", self.c / "#none")
        code, out, err = run("relink", "report.pdf", "#none")
        self.assertEqual(code, 4, out + err)
        door = re.search(r"el reads back: mv -- (.+?), then (el relink .+)$", err.splitlines()[0])
        os.rename(*shlex.split(door.group(1)))
        self.ok(*shlex.split(door.group(2))[1:])
        self.assertIn("](none-2)", self.todo())

    def test_a_backtick_in_a_title_hides_no_link(self):  # 76.3
        index = self.doc("docs/index.md", '[report](report.pdf "Use a backtick: `")\n[another](another.pdf)\nHere is `status`.\n')
        for n in ("report.pdf", "another.pdf"):
            (self.c / "docs" / n).write_bytes(b"pdf")
        self.ok("mv", "docs/report.pdf", "docs/final.pdf")
        self.ok("mv", "docs/another.pdf", "docs/other.pdf")
        self.assertIn('[report](final.pdf "Use a backtick: `")\n[another](other.pdf)', index.read_text(encoding="utf-8"))

    def test_a_bracket_in_code_in_a_name_retires_whole(self):  # 76.5
        index = self.doc("docs/index.md", "[Use `[` to open](gone.pdf)\n")
        self.ok("relink", "docs/gone.pdf", "none")
        self.assertNotIn("broken link", self.ok("order"))
        self.assertIn("``[Use `[` to open](gone.pdf)``", index.read_text(encoding="utf-8"))

    def test_order_prints_the_doors_with_a_path_they_run_on(self):  # 76.5
        self.doc("docs/index.md", "[a](<gone one.pdf>) and [b](gone-two.pdf)\n")
        for _ in range(2):
            out = self.ok("order")
            door = re.search(r"gone for good or an example: (el relink .+? none)", out).group(1)
            self.assertIn("1 link(s) now literal text", self.ok(*shlex.split(door)[1:]))
        self.assertNotIn("broken link", self.ok("order"))


class RoundSeventeen(Case):  # Codex, acceptance of phase 76, round 17
    def test_the_label_follows_the_file_through_any_name(self):  # 76.3 — the name is written and read back, as the target is
        self.doc("docs/source.md")
        index = self.doc("docs/index.md", '[source.md](source.md "Evidence") and [the words](source.md)\n\n[next](index.md)\n')
        self.ok("readme", "add", "context", 'knowledge: [source.md](docs/source.md "Evidence")')
        here = "source.md"
        for name in ("Source ] May.md", "Re`port.md", "a [b.md", "x [1].md", "a ` b ] c.md", "(x.md", "plain.md"):
            with self.subTest(name=name):
                self.ok("mv", f"docs/{here}", f"docs/{name}")
                here = name
                text = index.read_text(encoding="utf-8")
                found = order.links(text)
                self.assertEqual([order.link_parts(x.target, index.parent).path for x in found], [name, name, "index.md"], text)
                self.assertEqual(commands._plain_name(text[slice(*found[0].name)]), name, "the label spelled the file: it follows")
                self.assertEqual(text[slice(*found[1].name)], "the words", "a name in other words is the writer's")
                self.assertIn(name, self.ok("facts"))

    def test_the_rename_steps_around_a_dead_shortcut_in_a_folders_place(self):  # 76.1
        (self.c / "docs" / "Run (").mkdir(parents=True)
        (self.c / "docs" / "Run (" / "report.pdf").write_bytes(b"pdf")
        (self.c / "docs" / "Run -").symlink_to(Path(self.tmp.name) / "gone")
        code, out, err = run("todo", "done", "1.1", "file:docs/Run (/report.pdf", "kept")
        self.assertEqual(code, 4, out + err)
        argv = shlex.split(re.search(r"rename it first: (el mv .+?), then", err.splitlines()[0]).group(1))[1:]
        self.ok(*argv)
        self.ok("todo", "done", "1.1", f"file:{argv[-1]}", "kept")

    def test_orders_door_is_quoted_for_zsh(self):  # 76.5
        self.doc("docs/quote.md", "[sheet](=Budget.pdf)\n")
        self.assertIn("el relink '=Budget.pdf' none", self.ok("order"))


class RoundEighteen(Case):  # Codex, acceptance of phase 76, round 18
    def test_the_rename_stays_in_the_case(self):  # 76.1: a folder link to shared files stands in the proposed place
        (self.c / "docs" / "Run (").mkdir(parents=True)
        (self.c / "docs" / "Run (" / "Report.pdf").write_bytes(b"pdf")
        (Path(self.tmp.name) / "shared").mkdir()
        (self.c / "docs" / "Run -").symlink_to(Path(self.tmp.name) / "shared")
        code, out, err = run("todo", "done", "1.1", "file:docs/Run (/Report.pdf", "kept")
        self.assertEqual(code, 4, out + err)
        argv = shlex.split(re.search(r"rename it first: (el mv .+?), then", err.splitlines()[0]).group(1))[1:]
        self.ok(*argv)
        self.ok("todo", "done", "1.1", f"file:{argv[-1]}", "kept")

    def test_a_name_that_ends_like_a_title_follows_as_order_reads_it(self):  # 76.3
        index = self.doc("docs/index.md", "[report](Report (draft))\n")
        (self.c / "docs" / "Report (draft)").write_text("x\n", encoding="utf-8")
        self.assertNotIn("broken link", self.ok("order"))
        self.ok("mv", "docs/Report (draft)", "docs/Final.md")
        self.assertIn("[report](Final.md)", index.read_text(encoding="utf-8"))

    def test_angle_brackets_in_a_name_are_escaped_in_a_link(self):  # 76.3
        index = self.doc("docs/index.md", "[report](<Review May.md>) [b](Review%20May.md) [c](<Review May.md> 'cap')\n\n[ref]: <Review May.md>\n")
        self.doc("docs/Review May.md")
        here = "Review May.md"
        for name in ("Review > May.md", "a <b> c.md", "x>y.md", "plain.md"):
            with self.subTest(name=name):
                self.ok("mv", f"docs/{here}", f"docs/{name}")
                here = name
                text = index.read_text(encoding="utf-8")
                self.assertEqual([order.link_parts(x.target).path for x in order.links(text)], [name, order.urllib.parse.quote(name), name, name], text)

    def test_retiring_a_link_as_long_as_the_headline(self):  # 76.5
        old = "/tmp/" + "x" * 177 + ".pdf"
        self.ok("log", "RESULT", f"[x]({old})")
        self.assertRegex(self.ok("relink", old, "none"), r"[12] link\(s\) now literal text.*JOURNAL\.md")
        self.assertNotIn("broken link", self.ok("order"))
        self.assertIn(f"`[x]({old})`", (self.c / "JOURNAL.md").read_text(encoding="utf-8"))
        code, out, err = run("check")
        self.assertIn("violations: 0", out + err)

    def test_a_link_an_old_el_cut_in_two_is_reached(self):  # 76.5: the form written before 1.68, read whole by Order
        from elephant import stamp
        old = "/tmp/" + "y" * 200 + ".pdf"
        self.ok("log", "DECISION", "kept outside · instead of a copy · too big\nBODY")
        j = self.c / "JOURNAL.md"
        body, _ = stamp.split(j.read_text(encoding="utf-8"))
        link = f"[x]({old})"
        self.assertIn("    BODY", body)
        j.write_text(stamp.apply(body.replace("    BODY", f"    {link[:160]}\n    {link[160:]}")), encoding="utf-8")
        self.assertIn(old, self.ok("order"))
        self.assertIn("1 link(s) now literal text", self.ok("relink", old, "none"))
        self.assertNotIn("broken link", self.ok("order"))


class RoundNineteen(Case):  # Codex, acceptance of phase 76, round 19
    def test_an_absolute_project_proof_is_never_the_cases_copy(self):  # 76.1
        shared = Path(self.tmp.name).resolve() / "shared"
        for d, words in ((shared, "project"), (self.c / "shared", "case")):
            d.mkdir()
            for n in ("Report -.pdf", "Plain.pdf"):
                (d / n).write_text(words, encoding="utf-8")
        (shared / "Report ].pdf").write_text("project", encoding="utf-8")
        self.ok("todo", "done", "1.2", f"file:{shared}/Plain.pdf", "kept")
        self.assertIn("](../../shared/Plain.pdf)", self.todo())
        code, out, err = run("todo", "done", "1.1", f"file:{shared}/Report ].pdf", "kept")
        self.assertEqual(code, 4, out + err)
        door = re.search(r"rename it first: mv -- (.+?), then (el todo done .+)$", err.splitlines()[0])
        self.assertIsNotNone(door, err)
        os.rename(*shlex.split(door.group(1)))
        self.ok(*[x for x in shlex.split(door.group(2))[1:] if x != "…"], "kept")
        self.assertRegex(self.todo(), r"\]\(\.\./\.\./shared/Report [^)]*\.pdf\)")

    def test_escaped_punctuation_in_a_target_is_markdowns(self):  # 76.3
        for name, spelled in (("Report (draft).pdf", "<Report \\(draft\\).pdf>"), ("Report(draft).pdf", "Report\\(draft\\).pdf"),
                              ("Draft(1.pdf", "Draft\\(1.pdf"), ("my_file.pdf", "my\\_file.pdf")):
            with self.subTest(name=name):
                index = self.doc("docs/Index.md", f'[report]({spelled} "Archived")\n\n[ref]: {spelled} "Archived"\n')
                (self.c / "docs" / name).write_bytes(b"pdf")
                self.assertNotIn("broken link", self.ok("order"))
                self.ok("mv", f"docs/{name}", "docs/Final.pdf")
                text = index.read_text(encoding="utf-8")
                self.assertEqual([order.link_parts(x.target).path for x in order.links(text)], ["Final.pdf"] * 2, text)
                os.rename(self.c / "docs" / "Final.pdf", self.c / "docs" / name)
                self.ok("relink", "docs/Final.pdf", f"docs/{name}")
                text = index.read_text(encoding="utf-8")
                self.assertEqual([order.link_parts(x.target).path for x in order.links(text)], [name] * 2, text)
                (self.c / "docs" / name).unlink()

    def test_a_backtick_left_open_before_the_link_pairs_with_no_fence(self):  # 76.5
        for text in ("To show a backtick, type a literal ` before [the report](Report.pdf).\n", "a ` b `` c [r](Report.pdf) d\n",
                     "[r](Report.pdf) then a ` left open\n", "` [r](Report.pdf) ` x ` [r](Report.pdf)\n"):
            with self.subTest(text=text):
                index = self.doc("docs/Index.md", text + "\n[next](Appendix.pdf)\n")
                self.ok("relink", "docs/Report.pdf", "none")
                out = self.ok("order")
                self.assertNotIn("→ Report.pdf", out, index.read_text(encoding="utf-8"))
                self.assertIn("Appendix.pdf", out)

    def test_a_file_at_the_case_root_is_named_from_the_journal(self):  # 76.5
        self.ok("log", "DECISION", "review retained · instead of a note · it is the record\n[report](Report.pdf) and [name](path)")
        out = self.ok("order")
        self.assertIn("JOURNAL.md → Report.pdf", out)
        self.assertNotIn("→ path", out, "an example names no file")


class RoundTwenty(Case):  # Codex, acceptance of phase 76, round 20
    def repaired(self, name: str, ref: str) -> str:
        code, out, err = run("todo", "done", ref, f"file:{name}", "kept")
        self.assertEqual(code, 4, out + err)
        argv = shlex.split(re.search(r"rename it first: (el mv .+?), then", err.splitlines()[0]).group(1))[1:]
        self.ok(*argv)
        self.ok("todo", "done", ref, f"file:{argv[-1]}", "kept")
        return argv[-1]

    def test_a_name_that_ends_like_a_cited_line_is_refused(self):  # 76.1
        (self.c / "docs").mkdir()
        (self.c / "docs" / "Report.pdf:7").write_bytes(b"pdf")
        self.repaired("docs/Report.pdf:7", "1.1")

    def test_a_trailing_space_names_the_file_that_has_it(self):  # 76.1: never the other one, silently
        (self.c / "docs").mkdir()
        (self.c / "docs" / "Report.pdf").write_text("plain", encoding="utf-8")
        (self.c / "docs" / "Report.pdf ").write_text("spaced", encoding="utf-8")
        new = self.repaired("docs/Report.pdf ", "1.1")
        self.assertEqual((self.c / new).read_text(encoding="utf-8"), "spaced")
        self.assertEqual((self.c / "docs" / "Report.pdf").read_text(encoding="utf-8"), "plain")
        self.doc("docs/Old.md")
        self.ok("todo", "done", "1.2", "file:docs/Old.md", "kept")
        os.rename(self.c / "docs" / "Old.md", self.c / "docs" / "Final.md ")
        self.doc("docs/Final.md")
        self.assertEqual(run("relink", "docs/Old.md", "docs/Final.md ")[0], 4)
        self.ok("todo", "done", "1.2", "file:docs/Final.md  ".rstrip(), "kept")  # a stray space where no file has it: typed by hand

    def test_parentheses_three_deep(self):  # 76.3
        index = self.doc("docs/Index.md", '[Report](Report(May(draft)).pdf "Monthly") [b](a(b(c(d))).pdf)\n\n[report]: Report(May(draft)).pdf "Monthly"\n')
        (self.c / "docs" / "Report(May(draft)).pdf").write_bytes(b"pdf")
        self.ok("mv", "docs/Report(May(draft)).pdf", "docs/Final.pdf")
        text = index.read_text(encoding="utf-8")
        self.assertEqual([order.link_parts(x.target).path for x in order.links(text)], ["Final.pdf", "a(b(c(d))).pdf", "Final.pdf"])

    def test_a_link_after_a_backslash_retires(self):  # 76.5
        for lead in ("\\\\", "\\"):
            self.doc("docs/Index.md", f"{lead}[report](Report.pdf)\n")
            self.ok("relink", "docs/Report.pdf", "none")
            self.assertNotIn("broken link", self.ok("order"))

    def test_a_link_file_that_leads_to_itself(self):  # 76.5: Path.resolve raises on it under Python 3.9
        (self.c / "docs").mkdir()
        (self.c / "docs" / "Report.pdf").symlink_to("Report.pdf")
        self.doc("docs/Index.md", "[report](Report.pdf)\n")
        self.assertIn("docs/Index.md → Report.pdf", self.ok("order"))
        self.assertIn("1 link(s) now literal text", self.ok("relink", "Report.pdf", "none"))
        self.assertNotIn("broken link", self.ok("order"))


class RoundTwentyOne(Case):  # Codex, acceptance of phase 76, round 21
    def test_mv_never_lands_on_another_name_than_the_one_asked_for(self):  # 76.1
        self.doc("docs/Report.md")
        self.ok("todo", "done", "1.1", "file:docs/Report.md", "kept")
        for tail in (" ", "  "):
            code, out, err = run("mv", "docs/Report.md", f"docs/Final.md{tail}")
            self.assertEqual(code, 2, out + err)
            self.assertTrue((self.c / "docs" / "Report.md").exists(), "nothing moved")
        self.ok(*shlex.split(re.search(r"without it: (el mv .+)$", err.splitlines()[0]).group(1))[1:])
        self.assertIn("](docs/Final.md)", self.todo())

    def test_a_name_that_begins_with_a_hash_or_reads_as_an_address_is_followed_again(self):  # 76.3
        index = self.doc("docs/Index.md", '[report](<Report.pdf> "Archived") [b](Report.pdf)\n\n[ref]: <Report.pdf> "Archived"\n')
        (self.c / "docs" / "Report.pdf").write_bytes(b"pdf")
        here = "Report.pdf"
        for name in ("#42.pdf", "#42/Report.pdf", "a:b.pdf", "Final.pdf"):
            with self.subTest(name=name):
                self.ok("mv", f"docs/{here}", f"docs/{name}")
                here = name
                self.assertNotIn("broken link", self.ok("order"))
                text = index.read_text(encoding="utf-8")
                self.assertEqual([os.path.normpath(order.link_parts(x.target, index.parent).path) for x in order.links(text)], [name] * 3, text)

    def test_order_stands_before_a_link_file_that_leads_to_itself(self):  # 76.5: reached from README, Python 3.9 raised
        (self.c / "docs").mkdir()
        (self.c / "docs" / "Report.pdf").symlink_to("Report.pdf")
        self.doc("docs/Index.md", "[report](Report.pdf)\n")
        self.ok("readme", "add", "context", "the index: [index](docs/Index.md)")
        door = re.search(r"an example: (el relink .+? none)", self.ok("order")).group(1)
        self.ok(*shlex.split(door)[1:])
        self.assertNotIn("broken link", self.ok("order"))

    def test_the_very_words_of_a_link_are_not_cut_at_a_line_number(self):  # 76.5
        self.doc("docs/Index.md", "[report](</tmp/el-gone-21/Review Report.pdf:7 >)\n")
        door = re.search(r"an example: (el relink .+? none)", self.ok("order")).group(1)
        self.assertIn("1 link(s) now literal text", self.ok(*shlex.split(door)[1:]))
        self.assertNotIn("broken link", self.ok("order"))

    def test_a_note_in_a_legacy_encoding_keeps_its_bytes_and_its_links_follow(self):  # 76.5
        index = self.c / "docs" / "Index.md"
        index.parent.mkdir()
        index.write_bytes(b"# i\r\nsummary: caf\xe9\r\n\r\n[report](Report.pdf) and [next](next.pdf)\r\n")
        (self.c / "docs" / "next.pdf").write_bytes(b"pdf")
        self.ok("mv", "docs/next.pdf", "docs/last.pdf")
        self.assertEqual(index.read_bytes(), b"# i\r\nsummary: caf\xe9\r\n\r\n[report](Report.pdf) and [next](last.pdf)\r\n")
        door = re.search(r"an example: (el relink .+? none)", self.ok("order")).group(1)
        self.ok(*shlex.split(door)[1:])
        self.assertNotIn("broken link", self.ok("order"))
        self.assertIn(b"caf\xe9\r\n", index.read_bytes())


class RoundTwentyTwo(Case):  # Codex, acceptance of phase 76, round 22
    def test_a_path_that_begins_with_a_space_is_its_own(self):  # 76.1
        for d, words in ((" Evidence", "spaced"), ("Evidence", "plain")):
            (self.c / d).mkdir()
            for n in ("Report.pdf", "Final.pdf"):
                (self.c / d / n).write_text(words, encoding="utf-8")
        self.ok("todo", "done", "1.1", "file: Evidence/Report.pdf", "kept")
        self.assertIn("]( Evidence/Report.pdf)", self.todo())
        self.doc("docs/Old.md")
        self.ok("todo", "done", "1.2", "file:docs/Old.md", "kept")
        self.assertEqual(run("mv", "docs/Old.md", " New/Old.md")[0], 2)
        self.assertTrue((self.c / "docs" / "Old.md").exists())
        os.unlink(self.c / "docs" / "Old.md")
        self.ok("relink", "docs/Old.md", " Evidence/Final.pdf")
        self.assertIn("]( Evidence/Final.pdf)", self.todo())
        self.ok("mv", " Evidence/Final.pdf", "docs/Kept.pdf")
        self.assertEqual((self.c / "docs" / "Kept.pdf").read_text(encoding="utf-8"), "spaced")

    def test_a_note_in_a_legacy_encoding_moves_with_its_links(self):  # 76.3
        raw = b"# i\r\nsummary: caf\xe9\r\n\r\n[review](<Report.pdf> \"Archived\")\r\n"
        (self.c / "docs").mkdir()
        (self.c / "docs" / "Index.md").write_bytes(raw)
        (self.c / "docs" / "Report.pdf").write_bytes(b"pdf")
        self.ok("mv", "docs/Index.md", "notes/Index.md")
        self.assertEqual((self.c / "notes" / "Index.md").read_bytes(), raw.replace(b"<Report.pdf>", b"<../docs/Report.pdf>"))
        self.assertNotIn("broken link", self.ok("order"))

    def test_a_title_after_els_spaced_form(self):  # 76.3
        index = self.doc("docs/Index.md", "[plain](Meeting Notes.pdf) [titled](Meeting Notes.pdf \"Archive\") [one](Meeting Notes.pdf 'a')\n")
        (self.c / "docs" / "Meeting Notes.pdf").write_bytes(b"pdf")
        self.assertNotIn("broken link", self.ok("order"))
        here = "Meeting Notes.pdf"
        for name in ("Final.pdf", "Other Notes.pdf"):
            self.ok("mv", f"docs/{here}", f"docs/{name}")
            here = name
            text = index.read_text(encoding="utf-8")
            self.assertEqual([order.link_parts(x.target).path for x in order.links(text)], [name] * 3, text)

    def test_a_target_with_a_byte_utf8_does_not_read(self):  # 76.5: the printed door, run by a shell
        import subprocess
        index = self.c / "docs" / "Index.md"
        index.parent.mkdir()
        index.write_bytes(b"# i\r\nsummary: i\r\n\r\n[review](<Caf\xe9 Review.pdf> \"Archived\")\r\n")
        el = str(Path(__file__).resolve().parents[1] / "bin" / "el")
        sh = "/bin/zsh" if os.path.exists("/bin/zsh") else "/bin/bash"
        go = lambda line: subprocess.run(line, shell=True, executable=sh, cwd=self.tmp.name, capture_output=True, stdin=subprocess.DEVNULL)  # noqa: E731
        door = re.search(rb"an example: el (relink .+? none)", go(f"{el} order").stdout).group(1).decode("ascii")
        done = go(f"{el} {door}")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn(b"1 link(s) now literal text", done.stdout)
        self.assertIn(b"`[review](<Caf\xe9 Review.pdf> \"Archived\")`\r\n", index.read_bytes())
        self.assertNotIn(b"broken link", go(f"{el} order").stdout)


class RoundTwentyThree(Case):  # Codex, acceptance of phase 76, round 23
    def test_a_folder_link_to_itself_in_the_proposed_place(self):  # 76.1: Path.resolve raised under Python 3.9
        (self.c / "docs" / "Run (").mkdir(parents=True)
        (self.c / "docs" / "Run (" / "Report.pdf").write_bytes(b"pdf")
        (self.c / "docs" / "Run -").symlink_to("Run -")
        code, out, err = run("todo", "done", "1.1", "file:docs/Run (/Report.pdf", "kept")
        self.assertEqual(code, 4, out + err)
        argv = shlex.split(re.search(r"rename it first: (el mv .+?), then", err.splitlines()[0]).group(1))[1:]
        self.ok(*argv)
        self.ok("todo", "done", "1.1", f"file:{argv[-1]}", "kept")
        self.assertEqual(run("mv", argv[-1], "docs/Run (/New.pdf")[0], 4)
        (self.c / "docs" / "Run (").mkdir(exist_ok=True)
        os.rename(self.c / argv[-1], self.c / "docs" / "Run (" / "On Disk.pdf")
        self.assertEqual(run("relink", argv[-1], "docs/Run (/On Disk.pdf")[0], 4)

    def test_a_lone_parenthesis_in_a_quoted_title_after_a_spaced_name(self):  # 76.3
        forms = ['[a](Meeting Notes.pdf "Approved (draft")', '[b](Meeting Notes.pdf "See `)` in the filename")', "[c](Meeting Notes.pdf 'See `(` in it')",
                 '[d](<Meeting Notes.pdf> "Approved (draft")', "[e](Meeting Notes.pdf)", '[f](Report.pdf "Approved (draft")']
        index = self.doc("docs/Index.md", "\n".join(forms) + '\nsee [x](this "and" that) (so)\n')
        for n in ("Meeting Notes.pdf", "Report.pdf"):
            (self.c / "docs" / n).write_bytes(b"pdf")
        self.ok("readme", "add", "context", 'knowledge: [notes](docs/Meeting Notes.pdf "Approved (draft")')
        self.assertIn("Meeting Notes.pdf", self.ok("facts"))
        for a, b in (("Meeting Notes.pdf", "Final.pdf"), ("Final.pdf", "Final Report.pdf"), ("Report.pdf", "Other.pdf")):
            self.ok("mv", f"docs/{a}", f"docs/{b}")
        text = index.read_text(encoding="utf-8")
        self.assertEqual([t.path for x in order.links(text) for t in [order.link_parts(x.target)] if t], ["Final Report.pdf"] * 5 + ["Other.pdf"], text)
        self.assertEqual(text.count('"Approved (draft"'), 3, "the titles stay")

    def test_a_document_that_is_a_link_to_itself_retires(self):  # 76.5
        (self.c / "docs").mkdir()
        (self.c / "docs" / "Report.md").symlink_to("Report.md")
        self.doc("docs/Index.md", "[report](Report.md)\n")
        door = re.search(r"an example: (el relink .+? none)", self.ok("order")).group(1)
        self.assertIn("1 link(s) now literal text", self.ok(*shlex.split(door)[1:]))
        self.assertNotIn("broken link", self.ok("order"))


class RoundTwentyFour(Case):  # Codex, acceptance of phase 76, round 24
    def test_a_file_called_none_and_a_space_is_a_file(self):  # 76.1
        self.doc("docs/Previous.md")
        self.ok("todo", "done", "1.1", "file:docs/Previous.md", "kept")
        os.rename(self.c / "docs" / "Previous.md", Path(self.tmp.name) / "none ")
        before = self.todo()
        self.assertEqual(run("relink", "docs/Previous.md", "none ")[0], 4)
        self.assertEqual(self.todo(), before)
        os.unlink(Path(self.tmp.name) / "none ")
        self.assertIn("now literal text", self.ok("relink", "docs/Previous.md", "none "))  # no such file: the word, typed loosely

    def test_a_place_in_a_note_with_a_space_in_its_name(self):  # 76.3, 76.5
        forms = ["[a](Meeting Notes.md#agenda)", "[b](Meeting Notes.md:7)", "[c](<Meeting Notes.md#agenda>)", "[d](Meeting Notes.md:7-9)",
                 '[e](Meeting Notes.md#agenda "t")', "[f](Meeting Notes.md (Archived))", "[g](Meeting Notes.md)"]
        index = self.doc("docs/index.md", "\n".join(forms) + "\nsee [x](the notes #2) and [y](as of 10:30)\n")
        self.doc("docs/Meeting Notes.md")
        self.ok("mv", "docs/Meeting Notes.md", "docs/Signed Report.md")
        text = index.read_text(encoding="utf-8")
        read = [t for x in order.links(text) for t in [order.link_parts(x.target)] if t]
        self.assertEqual([t.path for t in read], ["Signed Report.md"] * 7, text)
        self.assertEqual([t.tail + t.title for t in read], ["#agenda", ":7", "#agenda", ":7-9", '#agenda "t"', " (Archived)", ""], text)
        (self.c / "docs" / "Signed Report.md").unlink()
        out = self.ok("order")
        self.assertIn("docs/index.md → Signed Report.md", out)
        self.assertNotIn("the notes", out)
        door = re.search(r"an example: (el relink .+? none)", out).group(1)
        self.assertIn("7 link(s) now literal text", self.ok(*shlex.split(door)[1:]))
        self.assertNotIn("broken link", self.ok("order"))

    def test_a_caption_in_parentheses_makes_no_live_file_dead(self):  # 76.5
        self.doc("index/Guide.md", "[r](../docs/Meeting Notes.pdf (Archived)) [s](../docs/My Report (1))\n")
        (self.c / "docs").mkdir()
        (self.c / "docs" / "Meeting Notes.pdf").write_bytes(b"pdf")
        (self.c / "docs" / "My Report (1)").write_bytes(b"x")
        self.assertNotIn("broken link", self.ok("order"))

    def test_a_bom_before_a_definition_on_the_first_line(self):  # 76.3
        index = self.c / "docs" / "index.md"
        index.parent.mkdir()
        index.write_bytes(b'\xef\xbb\xbf[ref]: <Meeting Notes.pdf> "Minutes"\r\nsummary: i\r\n')
        (self.c / "docs" / "Meeting Notes.pdf").write_bytes(b"pdf")
        self.ok("mv", "docs/Meeting Notes.pdf", "docs/Final.pdf")
        self.assertEqual(index.read_bytes(), b'\xef\xbb\xbf[ref]: <Final.pdf> "Minutes"\r\nsummary: i\r\n')


class RoundTwentyFive(Case):  # Codex, acceptance of phase 76, round 25
    def test_a_hash_inside_a_spaced_name_and_a_hash_after_it(self):  # 76.3: each name, bare and in brackets, by mv and by relink
        for name in ("Meeting #1.md", "Meeting Notes.md", "a #2 b #3.md"):
            for door in ("mv", "relink"):
                with self.subTest(name=name, door=door):
                    index = self.doc("docs/Index.md", f"[a]({name}) [b](<{name}>) [c](<{name}#part>) [d]({name}#part)\n\n[r]: <{name}>\n")
                    self.doc(f"docs/{name}")
                    self.assertNotIn("broken link", self.ok("order"))
                    if door == "relink":
                        os.rename(self.c / "docs" / name, self.c / "docs" / "Minutes.md")
                    self.ok(door, f"docs/{name}", "docs/Minutes.md")
                    text = index.read_text(encoding="utf-8")
                    self.assertEqual([t.path for x in order.links(text) for t in [order.link_parts(x.target)]], ["Minutes.md"] * 5, text)
                    self.assertEqual(text.count("#part"), 2, text)
                    self.assertNotIn("broken link", self.ok("order"))
                    os.unlink(self.c / "docs" / "Minutes.md")

    def test_a_gone_name_with_a_hash_is_named_whole(self):  # the printed path is the file's, and the door runs on it
        for name, rest in (("Report #1.pdf", ""), ("Report #1.pdf", "#p2"), ("notes.md", "#v1.2"), ("a b.md", ":7"), ("Report#1.pdf", "")):
            with self.subTest(name=name, rest=rest):
                self.doc("docs/Index.md", f"[a](<{name}{rest}>)\n")
                out = self.ok("order")
                self.assertIn(f"docs/Index.md → {name} ", out)
                self.ok(*shlex.split(re.search(r"an example: (el relink .+? none)", out).group(1))[1:])
                self.assertNotIn("broken link", self.ok("order"))


class RoundTwentySix(Case):  # Codex, acceptance of phase 76, round 26 — the doors read a target by Order's own reader
    FORMS = "[a]({0}) [b](<{0}> \"t\")\n\n[r]: <{0}> \"t\"\n"

    def paths(self, index):
        text = index.read_text(encoding="utf-8")
        return [(t.path, t.tail) for x in order.links(text) for t in [order.link_parts(x.target, index.parent)]]

    def test_the_shorter_name_moves_alone(self):  # 76.3
        for door in ("mv", "relink"):
            with self.subTest(door=door):
                for n in ("Minutes.md", "Minutes.md#2.md"):
                    self.doc(f"docs/{n}")
                index = self.doc("docs/Index.md", self.FORMS.format("Minutes.md#2.md#agenda") + "\n[s](Minutes.md) [t](Minutes.md#agenda)\n")
                if door == "relink":
                    os.rename(self.c / "docs/Minutes.md", self.c / "docs/Final.md")
                self.ok(door, "docs/Minutes.md", "docs/Final.md")
                self.assertEqual(self.paths(index), [("Minutes.md#2.md", "#agenda")] * 3 + [("Final.md", ""), ("Final.md", "#agenda")])
                os.unlink(self.c / "docs/Final.md")

    def test_an_anchor_beside_a_file_called_so(self):  # 76.3
        self.doc("docs/Draft.md")
        (self.c / "docs" / "Final.md#agenda").write_text("another\n", encoding="utf-8")
        index = self.doc("docs/Index.md", self.FORMS.format("Draft.md#agenda"))
        self.ok("readme", "add", "context", 'knowledge: [d](<docs/Draft.md#agenda> "t")')
        self.ok("mv", "docs/Draft.md", "docs/Final.md")
        self.assertEqual(self.paths(index), [("Final.md", "#agenda")] * 3)
        self.assertNotIn("Final.md#agenda'", self.ok("facts"))
        self.assertEqual(run("todo", "done", "1.1", "file:docs/Final.md#agenda", "kept")[0], 4, "a proof of it would open the other file")

    def test_a_caption_after_a_spaced_name_with_no_extension(self):  # 76.3: the disk knows a name from a caption
        for door in ("mv", "relink"):
            with self.subTest(door=door):
                (self.c / "docs").mkdir(exist_ok=True)
                (self.c / "docs" / "Release Notes").write_text("x\n", encoding="utf-8")
                (self.c / "docs" / "My Report (1)").write_text("x\n", encoding="utf-8")
                index = self.doc("docs/Index.md", "[r](./Release Notes (Published)) [m](./My Report (1))\n")
                self.assertNotIn("broken link", self.ok("order"))
                if door == "relink":
                    os.rename(self.c / "docs/Release Notes", self.c / "docs/Release Notes Final")
                self.ok(door, "docs/Release Notes", "docs/Release Notes Final")
                self.assertEqual([os.path.normpath(p) for p, _ in self.paths(index)], ["Release Notes Final", "My Report (1)"])
                self.assertIn("(Published)", index.read_text(encoding="utf-8"))
                self.assertNotIn("broken link", self.ok("order"))
                os.unlink(self.c / "docs/Release Notes Final")


class AMoveChangesOnlyThePath(Case):  # Codex, acceptance of phase 76, round 27 — the property behind rounds 25–27
    """Every link names after the move what it named before it, the moved file by its new path — or the move is refused
    whole and the printed door carries it through. Run over four names to move and seven neighbours on 2026-12-18, on both
    Pythons; the pairs that had failed are kept."""
    SRC = ("Draft.md", "Meeting Notes.md")
    DST = ("Final.md", "Final.md (Published)", "Final.md#v1.2", "Final Notes.md", "New (1).md", "Final.md#part.md")
    BESIDE = (None, "Final.md", "Final.md (Published)", "Final.md#v1.2", "Final.md#part.md", "Final.md:7", "Final%20Notes.md")

    def tree(self, *names):
        d = self.c / "docs"
        if d.exists():
            for f in d.iterdir():
                f.unlink()
        d.mkdir(exist_ok=True)
        for n in names:
            (d / n).write_text(f"summary: {n[:5]}\n", encoding="utf-8")
        files = ("Draft.md", "Meeting Notes.md", "Meeting%20Notes.md", "Final.md")
        tails = ("", "#v1.2", "#part.md:7", ":7")
        lines = []
        for f in files:
            for tail in tails:
                for title in ("", " (Published)", ' "Copy (a"'):
                    forms = [f"<{f}{tail}>{title}"] + ([f"{f}{tail}{title}"] if not title or "(" not in f else [])
                    for form in forms:
                        lines += [f"[x]({form})", f"[r{len(lines)}]: {form}"]
        (d / "Index.md").write_text("\n\n".join(lines) + "\n", encoding="utf-8")
        return d

    def read(self, d):
        out = []
        for x in order.links((d / "Index.md").read_text(encoding="utf-8")):
            t = order.link_parts(x.target, d)
            out.append((t.path, t.tail, t.title) if t else None)
        return out

    def test_by_mv(self):
        refused = 0
        for src in self.SRC:
            for dst in self.DST:
                for beside in self.BESIDE:
                    if beside == dst:
                        continue
                    with self.subTest(src=src, dst=dst, beside=beside):
                        d = self.tree(*filter(None, (src, "Third.md", beside)))
                        was, text = self.read(d), (d / "Index.md").read_bytes()
                        live = [w is not None and (d / w[0]).exists() for w in was]  # a dead link has no file to lose
                        code, out, err = run("mv", f"docs/{src}", f"docs/{dst}")
                        place = {src: dst}
                        if code == 4:
                            refused += 1
                            self.assertEqual((d / "Index.md").read_bytes(), text)
                            self.assertTrue((d / src).exists() and not (d / dst).exists())
                            doors = re.findall(r"el mv .+?(?=, then |$)", err.split("nothing was changed; ")[1].splitlines()[0])
                            for door in doors:
                                a, b = [w for w in shlex.split(door)[2:] if w != "--"]
                                place[a[5:]] = b[5:]
                                self.ok("mv", a, b)
                        else:
                            self.assertEqual(code, 0, out + err)
                        self.assertEqual([n for n, a in zip(self.read(d), live) if a],
                                         [(place.get(w[0], w[0]), *w[1:]) for w, a in zip(was, live) if a])
        self.assertGreater(refused, 0)

    def test_by_relink(self):
        for src in self.SRC:
            for dst in self.DST:
                for beside in self.BESIDE:
                    if beside == dst:
                        continue
                    with self.subTest(src=src, dst=dst, beside=beside):
                        d = self.tree(*filter(None, (src, "Third.md", beside)))
                        was = self.read(d)
                        os.rename(d / src, d / dst)
                        text = (d / "Index.md").read_bytes()
                        code, out, err = run("relink", f"docs/{src}", f"docs/{dst}")
                        if code == 4:
                            self.assertEqual((d / "Index.md").read_bytes(), text)
                            first, then = re.search(r"rename it first: (el mv .+?), then (el relink .+)", err).groups()
                            self.ok(*shlex.split(first)[1:])
                            self.ok(*shlex.split(then)[1:])
                            dst_now = [w for w in shlex.split(then)[2:] if w != "--"][1][5:]
                        else:
                            self.assertEqual(code, 0, out + err)
                            dst_now = dst
                        now = self.read(d)
                        self.assertEqual([n for n, w in zip(now, was) if w and w[0] == src], [(dst_now, *w[1:]) for w in was if w and w[0] == src])


class RoundTwentySeven(Case):  # Codex, acceptance of phase 76, round 27
    def test_a_path_with_percent_signs(self):  # 76.3: the form GitHub and editors write
        for door in ("mv", "relink"):
            with self.subTest(door=door):
                self.doc("docs/Meeting Notes.md")
                index = self.doc("docs/Index.md", '[a](Meeting%20Notes.md "Copy") [b](Meeting%20Notes.md#agenda) [c](Meeting%20Notes.md:7) [d](<Meeting%20Notes.md>)\n\n[r]: Meeting%20Notes.md "Copy"\n')
                self.assertNotIn("broken link", self.ok("order"))
                if door == "relink":
                    os.rename(self.c / "docs/Meeting Notes.md", self.c / "docs/Final (a) Notes.md")
                self.ok(door, "docs/Meeting Notes.md", "docs/Final (a) Notes.md")
                self.assertEqual(index.read_text(encoding="utf-8").split("\n\n", 1)[1], '[a](Final%20%28a%29%20Notes.md "Copy") [b](Final%20%28a%29%20Notes.md#agenda) [c](Final%20%28a%29%20Notes.md:7) [d](<Final%20%28a%29%20Notes.md>)\n\n[r]: Final%20%28a%29%20Notes.md "Copy"\n')
                self.assertNotIn("broken link", self.ok("order"))
                os.unlink(self.c / "docs/Final (a) Notes.md")
        out = self.ok("order")
        door = re.search(r"an example: (el relink .+? none)", out).group(1)
        self.ok(*shlex.split(door)[1:])
        self.assertNotIn("broken link", self.ok("order"))

    def test_a_name_with_a_percent_sign_is_itself(self):
        for n in ("100%25.md", "100%.md"):
            self.doc(f"docs/{n}")
        index = self.doc("docs/Index.md", "[a](100%25.md) [b](100%.md)\n")
        self.ok("mv", "docs/100%25.md", "docs/A.md")
        self.assertEqual(index.read_text(encoding="utf-8").split("\n\n", 1)[1], "[a](A.md) [b](100%.md)\n")


class RenameReadsTheJournalByEvent(Case):  # beside 76.5 — Codex, acceptance of phase 76
    def test_a_backtick_left_open_does_not_hide_a_link_from_rename(self):
        self.doc("docs/a.md")
        folder = self.c.name
        self.ok("log", "DECISION", "an open ` quote · instead of none · quoted as it came")
        self.ok("log", "DECISION", f"kept in [a](../{folder}/docs/a.md) · instead of the chat · it is the notes")
        self.ok("log", "DECISION", "a closing ` quote · instead of none · quoted as it came")
        self.ok("--case", folder, "case", "rename", "sample and more", "--by", "owner", "yes, rename it to sample and more")
        renamed = next(p for p in (Path(self.tmp.name) / ".cases").iterdir() if p.is_dir())
        self.assertNotEqual(renamed.name, folder)
        journal = (renamed / "JOURNAL.md").read_text(encoding="utf-8")
        self.assertIn(f"](../{renamed.name}/docs/a.md)", journal)
        self.c = renamed
        self.assertNotIn("broken link", self.ok("--case", renamed.name, "order"))


class ArchiveHolderWords(Base):  # 76.6 — Codex, acceptance of 74.8, 2026-12-17
    def test_the_items_own_proof_is_not_said_to_be_named(self):
        code, err = self.accept()
        self.assertEqual(code, 0, err)
        backup = self.case().parent.parent / ".backup"
        backup.mkdir()
        shutil.copy(self.case() / "docs/note.txt", backup / "note.txt")
        code, out, err = run("todo", "done", "1.1", "file:.backup/note.txt", "Keep the approved note")
        self.assertEqual(code, 4, out + err)
        self.assertIn("docs/note.txt — the item's own proof — keeps it in the case already", err)
        self.assertNotIn("named in the same call", err)
        code, out, err = run("todo", "done", "1.1", "file:.backup/note.txt", "file:docs/note.txt", "Keep the approved note")
        self.assertEqual(code, 4, out + err)
        self.assertIn("docs/note.txt — named in the same call — keeps it", err)


if __name__ == "__main__":
    unittest.main()
