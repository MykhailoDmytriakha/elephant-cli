"""Two feedbacks on the move of a proof to a kept copy.

2026-12-02: the item accepted on version A of a case file, the file edited, the accepted bytes kept as a copy in the
project's `.backup/` — `done N.M file:<the copy>`, the door Order printed, ADDED the copy beside the stale proof and Order
named the item again. el versions the case's files only, so a copy outside the case cannot carry the version: refused,
with the `cp` that puts it inside the case and the done that moves the proof there.

2026-12-05: a copy that first held other bytes (recorded as a line of its own), then the accepted bytes — one done said
«the proof moved … the acceptance stays» and «new version recorded … acceptance starts over», and the close refused.
A line brought back to the bytes the item was done against is the move, not a new claim.
"""
import os
import re
import shlex
import unittest
import shutil
import subprocess

from elephant import grammar
from tests.test_commands import run
from tests.test_proof_version_1002 import Base


def follow(door: str, call):
    """Do what the refusal says: run each printed `cp` (and `mkdir`), then the same call with the copies in place."""
    head, _, tail = door.partition("then your call again with ")
    if "copy it into the case — " in head:
        for step in head.split(": ", 1)[1].rstrip("; ").split(" && "):
            subprocess.run(shlex.split(step), check=True)
    args = list(call)
    for swap in tail.split(" — the version done against")[0].split(" · "):
        new, olds = swap.split(" in place of ")
        new = shlex.split(new)[0]
        olds = olds[len("each of "):] if olds.startswith("each of ") else olds
        for old in olds.split(" and "):
            old = shlex.split(old)[0]
            args = [new if a == old else a for a in args]
    return run("todo", "done", *args)


class CopyOutsideTheCase(Base):
    def setUp(self):
        super().setUp()
        code, err = self.accept()
        self.assertEqual(code, 0, err)
        backup = self.case().parent.parent / ".backup"
        backup.mkdir()
        shutil.copy(self.case() / "docs/note.txt", backup / "note.txt")  # the accepted bytes, kept in the project
        self.write("Version B: the live file goes on.\n")

    def item(self):
        return grammar.parse_todo(self.todo()).phase(1).items[0]

    def test_the_reports_repro_is_refused_with_a_door_that_clears_order(self):
        before = self.todo()
        code, out, err = run("todo", "done", "1.1", "file:.backup/note.txt", "Note written")
        self.assertEqual(code, 4, out + err)
        self.assertIn("lies outside the case", err)
        self.assertIn("nothing was written", err)
        self.assertEqual(self.todo(), before, "a refusal writes nothing")
        door = err.split("recovery: ", 1)[1].strip()
        self.assertIn("cp -- ", door)
        code, out, err = follow(door, ("1.1", "file:.backup/note.txt", "Note written"))
        self.assertEqual(code, 0, out + err)
        self.assertIn("the proof moved to docs/note.", out + err)
        item = self.item()
        self.assertTrue(item.accepted, "the acceptance stays: the bytes are the ones accepted")
        self.assertEqual(len([pr for k, pr in item.evidence if k == "file"]), 1, self.todo())
        self.assertNotIn("changed since done", run("order")[1])

    def test_the_hint_says_where_the_copy_lies(self):
        out = run("order")[1]
        self.assertIn("kept a copy of the version done against inside the case?", out)

    def test_an_outside_file_of_other_bytes_is_still_a_proof(self):
        (self.case().parent.parent / ".backup" / "other.txt").write_text("other\n", encoding="utf-8")
        code, out, err = run("todo", "done", "1.1", "file:.backup/other.txt", "Note written")
        self.assertNotIn("lies outside the case", out + err)


class TheDoorRunsAtItsEdges(CopyOutsideTheCase):  # Codex acceptance, 2026-12-09: three printed doors that did not run
    def run_door(self, proof: str):
        code, out, err = run("todo", "done", "1.1", proof, "Note written")
        self.assertEqual(code, 4, out + err)
        code, out, err = follow(err.split("recovery: ", 1)[1].strip(), ("1.1", proof, "Note written"))
        self.assertEqual(code, 0, out + err)
        self.assertIn("the proof moved to docs/note.", out + err)
        self.assertTrue(self.item().accepted)
        self.assertNotIn("changed since done", run("order")[1])

    def test_the_folder_of_the_proof_is_gone(self):
        shutil.rmtree(self.case() / "docs")
        self.run_door("file:.backup/note.txt")

    def test_a_link_out_of_the_case_stands_in_the_place(self):
        (self.case() / "docs").joinpath(f"note.{self.version()}.txt").symlink_to(self.case().parent.parent / ".backup/note.txt")
        self.run_door("file:.backup/note.txt")

    def test_a_name_that_starts_with_a_dash(self):
        shutil.copy(self.case().parent.parent / ".backup/note.txt", self.case().parent.parent / "-archive.txt")
        self.run_door("file:-archive.txt")

    def version(self) -> str:
        return next(pr for k, pr in self.item().evidence if k == "file").rsplit("#", 1)[1]


class BackToTheAcceptedBytes(Base):
    """The 2026-12-05 report: one done said «the proof moved … the acceptance stays» and «acceptance starts over». The copy had
    held other bytes as a proof line of its own; an acceptance does not record which bytes it saw, so el cannot tell bytes
    added after it from bytes it was given on (the Codex acceptance, round 2: keeping it dropped an accepted file's own
    bytes). That line changed — a new version; the output tells one story."""

    def test_one_done_tells_one_story(self):
        code, err = self.accept()
        self.assertEqual(code, 0, err)
        kept = (self.case() / "docs/note.txt").read_bytes()
        self.write("Version B: the live file goes on.\n")
        shutil.copy(self.case() / "docs/note.txt", self.case() / "docs/note-kept.txt")  # first: the edited bytes
        code, out, err = run("todo", "done", "1.1", "file:docs/note-kept.txt", "Note written")
        self.assertEqual(code, 0, out + err)
        (self.case() / "docs/note-kept.txt").write_bytes(kept)  # then: the bytes accepted
        code, out, err = run("todo", "done", "1.1", "file:docs/note-kept.txt", "Note written")
        self.assertEqual(code, 0, out + err)
        said = out + err
        self.assertIn("the proof in docs/note.txt moved to docs/note-kept.txt", said)
        self.assertIn("acceptance starts over", said)
        self.assertNotIn("the acceptance and the result stay", said, "no second story that contradicts the first")

    def test_two_accepted_files_one_made_a_copy_of_the_other(self):  # Codex acceptance, round 2
        self.write("Other accepted bytes.\n", "docs/b.txt")
        code, out, err = run("todo", "reopen", "1.1", "two files")
        code, out, err = run("todo", "done", "1.1", "file:docs/note.txt", "file:docs/b.txt", "Both ready")
        self.assertEqual(code, 0, out + err)
        code, err = self.accept()
        self.assertEqual(code, 0, err)
        shutil.copy(self.case() / "docs/note.txt", self.case() / "docs/b.txt")
        code, out, err = run("todo", "done", "1.1", "file:docs/b.txt", "Both ready")
        self.assertEqual(code, 0, out + err)
        self.assertIn("acceptance starts over", out + err)
        item = grammar.parse_todo(self.todo()).phase(1).items[0]
        self.assertFalse(item.accepted, "the accepted bytes of b.txt are gone: el does not keep a verdict it cannot place")


class OutsideCopyEdges(Base):  # Codex acceptance, round 2: doors that did not run, a door that served one item of two
    def setUp(self):
        super().setUp()
        code, err = self.accept()
        self.assertEqual(code, 0, err)
        self.root = self.case().parent.parent
        shutil.copy(self.case() / "docs/note.txt", self.root / "archive.txt")
        self.write("Version B: the live file goes on.\n")

    def door(self, *args):
        self.call = args
        code, out, err = run("todo", "done", *args)
        self.assertEqual(code, 4, out + err)
        return err.split("recovery: ", 1)[1].strip()

    def run_door(self, door: str):
        code, out, err = follow(door, self.call)
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("changed since done", run("order")[1])
        return out + err

    @staticmethod
    def made(door: str) -> str:
        cp = [s for s in door.split("then your call")[0].split(": ", 1)[1].rstrip("; ").split(" && ") if s.startswith("cp ")]
        return shlex.split(cp[-1])[-1].rsplit("/", 1)[-1]

    def test_a_file_where_the_folder_was_takes_evidence(self):  # round 2 → round 7: evidence/ is a place el versions
        shutil.rmtree(self.case() / "docs")
        (self.case() / "docs").write_text("a file now\n", encoding="utf-8")
        door = self.door("1.1", "file:archive.txt", "Note written")
        self.assertIn("evidence/", door)
        self.run_door(door)

    def test_a_folder_the_copy_cannot_be_written_into_takes_evidence(self):  # Codex acceptance, round 8
        (self.case() / "docs").chmod(0o555)
        try:
            door = self.door("1.1", "file:archive.txt", "Note written")
            self.assertIn("evidence/", door)
            self.run_door(door)
        finally:
            (self.case() / "docs").chmod(0o755)

    def test_a_folder_that_cannot_be_entered_takes_evidence(self):  # Codex acceptance, round 9: mode 600
        (self.case() / "docs").chmod(0o600)
        try:
            door = self.door("1.1", "file:archive.txt", "Note written")
            self.assertIn("evidence/", door)
            self.run_door(door)
        finally:
            (self.case() / "docs").chmod(0o755)

    def test_a_dead_link_where_the_folder_was_takes_evidence(self):
        shutil.rmtree(self.case() / "docs")
        (self.case() / "docs").symlink_to(self.root / "nowhere")
        self.run_door(self.door("1.1", "file:archive.txt", "Note written"))

    def test_words_that_start_with_a_dash(self):
        self.run_door(self.door("1.1", "file:archive.txt", "--", "--fact"))

    def test_a_name_the_door_would_read_as_another(self):
        code, out, err = run("todo", "reopen", "1.1", "rename")
        (self.case() / "~note.txt").write_bytes((self.root / "archive.txt").read_bytes())
        code, out, err = run("todo", "done", "1.1", "file:./~note.txt", "Note written")
        self.assertEqual(code, 0, out + err)
        code, err = self.accept()
        self.assertEqual(code, 0, err)
        (self.case() / "~note.txt").write_text("changed\n", encoding="utf-8")
        door = self.door("1.1", "file:archive.txt", "Note written")
        self.assertNotIn("file:~", door)
        self.run_door(door)

    def test_every_item_it_serves(self):
        self.write("Version A: approved content.\n")  # back to A for the second item's done
        run("todo", "add", "1", "Second item", "--expect", "[file: docs/note.txt]")
        code, out, err = run("todo", "done", "1.2", "file:docs/note.txt", "Second written")
        self.assertEqual(code, 0, out + err)
        self.as_("reviewer1002")
        run("todo", "accept", "1.2", "--by", "subagent", "Read version A")
        self.as_("doer1002")
        self.write("Version B: the live file goes on.\n")
        door = self.door("1.1,1.2", "file:archive.txt", "Note written")
        self.assertIn("1.1, 1.2: ", run("todo", "done", "1.1,1.2", "file:archive.txt", "Note written")[2])
        self.run_door(door)


class OutsideCopyRound3(OutsideCopyEdges):  # Codex acceptance, round 3
    def test_a_name_that_is_a_proof_of_the_item_is_no_place(self):
        fp = next(pr for k, pr in grammar.parse_todo(self.todo()).phase(1).items[0].evidence if k == "file").rsplit("#", 1)[1]
        self.write("Version A: approved content.\n")
        self.write("other bytes\n", f"docs/note.{fp}.txt")
        run("todo", "reopen", "1.1", "two files")
        code, out, err = run("todo", "done", "1.1", "file:docs/note.txt", f"file:docs/note.{fp}.txt", "Both ready")
        self.assertEqual(code, 0, out + err)
        code, err = self.accept()
        self.assertEqual(code, 0, err)
        self.write("Version B: the live file goes on.\n")
        door = self.door("1.1", "file:archive.txt", "Both ready")
        self.assertNotIn(f"file:docs/note.{fp}.txt", door, "a proof line of its own is not a free place")
        self.run_door(door)
        self.assertTrue(grammar.parse_todo(self.todo()).phase(1).items[0].accepted, "the promise «the acceptance stays» holds")

    def test_the_calls_other_proofs_ride_along(self):
        door = self.door("1.1", "file:archive.txt", "run:printf proof → OK", "Note written")
        self.run_door(door)
        self.assertIn("run: printf proof → OK", self.todo())

    def test_a_long_name_stays_a_name_the_file_system_takes(self):
        long = "n" * 250
        self.write("Version A: approved content.\n", f"docs/{long}.txt")
        run("todo", "reopen", "1.1", "long name")
        code, out, err = run("todo", "done", "1.1", f"file:docs/{long}.txt", "Note written")
        self.assertEqual(code, 0, out + err)
        code, err = self.accept()
        self.assertEqual(code, 0, err)
        self.write("changed\n", f"docs/{long}.txt")
        door = self.door("1.1", "file:archive.txt", "Note written")
        name = self.made(door)
        self.assertLessEqual(len(name.encode("utf-8")), 255)
        self.run_door(door)


class OutsideCopyRound4(OutsideCopyEdges):  # Codex acceptance, round 4
    def test_the_retry_is_the_whole_call(self):
        run("todo", "add", "1", "Second item", "--expect", "[file: docs/note.txt]")
        door = self.door("1.1-1.2", "file:archive.txt", "Evidence ready", "--fact", "the copy was checked")
        self.assertNotIn("el todo done", door, "the retry is the agent's own call, not a rebuild (rounds 3–5)")
        self.run_door(door)
        self.assertIn("fact: the copy was checked", self.todo())
        self.assertTrue(grammar.parse_todo(self.todo()).phase(1).items[1].done, "the open item of the range is done too")

    def test_a_long_suffix_is_no_part_of_the_name(self):
        name = "n." + "x" * 248
        self.write("Version A: approved content.\n", f"docs/{name}")
        run("todo", "reopen", "1.1", "long suffix")
        self.assertEqual(run("todo", "done", "1.1", f"file:docs/{name}", "Note written")[0], 0)
        code, err = self.accept()
        self.assertEqual(code, 0, err)
        self.write("changed\n", f"docs/{name}")
        door = self.door("1.1", "file:archive.txt", "Note written")
        made = self.made(door)
        self.assertLessEqual(len(made.encode("utf-8")), 255)
        self.run_door(door)

    def test_the_door_promises_nothing_a_renewal_in_the_same_call_breaks(self):
        self.write("b accepted\n", "docs/b.txt")
        run("todo", "reopen", "1.1", "two files")
        self.write("Version A: approved content.\n")
        run("todo", "done", "1.1", "file:docs/note.txt", "file:docs/b.txt", "Both ready")
        code, err = self.accept()
        self.assertEqual(code, 0, err)
        self.write("Version B: the live file goes on.\n")
        self.write("b changed\n", "docs/b.txt")
        door = self.door("1.1", "file:archive.txt", "file:docs/b.txt", "Both ready")
        self.assertNotIn("the acceptance stays", door)
        code, out, err = follow(door, self.call)
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("the doer, the acceptance and the result stay", out + err, "one story: the acceptance starts over")
        self.assertIn("acceptance starts over", out + err)

    def test_order_never_offers_another_proof_of_the_item_as_the_copy(self):
        self.write("b accepted\n", "docs/b.txt")
        run("todo", "reopen", "1.1", "two files")
        self.write("Version A: approved content.\n")
        run("todo", "done", "1.1", "file:docs/note.txt", "file:docs/b.txt", "Both ready")
        code, err = self.accept()
        self.assertEqual(code, 0, err)
        shutil.copy(self.case() / "docs/note.txt", self.case() / "docs/b.txt")
        self.write("Version B: the live file goes on.\n")
        line = next(ln for ln in run("order")[1].split("\n") if "docs/note.txt changed since done" in ln)
        self.assertNotIn("kept in docs/b.txt", line, "another proof of the item is a claim of its own, not a kept copy")


class TwoArchives(OutsideCopyEdges):  # Codex acceptance, round 5: one door per archive — the first retry left the second
    def test_one_door_for_every_archive_of_the_call(self):
        self.write("b accepted\n", "docs/b.txt")
        run("todo", "reopen", "1.1", "two files")
        self.write("Version A: approved content.\n")
        run("todo", "done", "1.1", "file:docs/note.txt", "file:docs/b.txt", "Both ready")
        code, err = self.accept()
        self.assertEqual(code, 0, err)
        shutil.copy(self.case() / "docs/b.txt", self.root / "archive-b.txt")
        self.write("Version B: the live file goes on.\n")
        self.write("b changed\n", "docs/b.txt")
        door = self.door("1.1", "file:archive.txt", "file:archive-b.txt", "Both ready")
        self.assertEqual(door.count("cp -- "), 2, door)
        self.run_door(door)
        self.assertTrue(grammar.parse_todo(self.todo()).phase(1).items[0].accepted)

    def test_an_archive_with_no_place_does_not_hide_the_other(self):  # Codex acceptance, round 6
        (self.case() / "letters").mkdir()
        self.write("b accepted\n", "letters/b.txt")
        run("todo", "reopen", "1.1", "two files")
        self.write("Version A: approved content.\n")
        run("todo", "done", "1.1", "file:docs/note.txt", "file:letters/b.txt", "Both ready")
        code, err = self.accept()
        self.assertEqual(code, 0, err)
        shutil.copy(self.case() / "letters/b.txt", self.root / "archive-b.txt")
        self.write("Version B: the live file goes on.\n")
        shutil.rmtree(self.case() / "letters")
        (self.case() / "letters").write_text("a file now\n", encoding="utf-8")
        door = self.door("1.1", "file:archive.txt", "file:archive-b.txt", "Both ready")
        self.assertEqual(door.count("cp -- "), 2, "neither archive is dropped (round 6); the blocked one goes to evidence/")
        self.run_door(door)


class OneArchiveTypedTwice(OutsideCopyEdges):  # Codex acceptance, round 10 — and the class: a link, the absolute path
    def test_every_spelling_of_the_one_file_is_swapped(self):
        (self.root / "link.txt").symlink_to(self.root / "archive.txt")
        call = ("1.1", "file:archive.txt", "file:./archive.txt", f"file:{self.root / 'archive.txt'}", "file:link.txt",
                "Note written")
        door = self.door(*call)
        self.assertEqual(door.count("cp -- "), 1, "one file, one copy")
        self.run_door(door)
        self.assertTrue(grammar.parse_todo(self.todo()).phase(1).items[0].accepted)

    def test_a_name_el_could_not_read_back_from_its_link(self):  # Codex acceptance, round 11: «Archive [signed].txt»
        import os as os_
        os_.link(self.root / "archive.txt", self.root / "Archive [signed].txt")
        door = self.door("1.1", "file:Archive [signed].txt", "Note written")
        self.run_door(door)
        self.assertEqual(len([pr for k, pr in grammar.parse_todo(self.todo()).phase(1).items[0].evidence if k == "file"]), 1)

    def test_two_names_one_with_a_bracket(self):
        import os as os_
        os_.link(self.root / "archive.txt", self.root / "Archive [signed].txt")
        door = self.door("1.1", "file:archive.txt", "file:Archive [signed].txt", "Note written")
        self.assertEqual(door.count("cp -- "), 1)
        self.run_door(door)
        self.assertEqual(len([pr for k, pr in grammar.parse_todo(self.todo()).phase(1).items[0].evidence if k == "file"]), 1)


class OrderOfProofs(Base):  # Codex acceptance, round 12: the outcome of one call hung on the order of its two proofs
    def test_a_move_and_a_new_version_in_one_call_in_either_order(self):
        outcomes = []
        for first in ("copy", "live"):
            self.tearDown()
            self.setUp()
            code, err = self.accept()
            self.assertEqual(code, 0, err)
            shutil.copy(self.case() / "docs/note.txt", self.case() / "docs/kept.txt")
            self.write("Version B: the live file goes on.\n")
            pair = ["file:docs/kept.txt", "file:docs/note.txt"] if first == "copy" else ["file:docs/note.txt", "file:docs/kept.txt"]
            code, out, err = run("todo", "done", "1.1", *pair, "Now covers the revised note")
            self.assertEqual(code, 0, out + err)
            outcomes.append(bool(grammar.parse_todo(self.todo()).phase(1).items[0].accepted))
            self.assertIn("acceptance starts over", out + err, first)
        self.assertEqual(outcomes, [False, False], "a new version of the live file restarts the acceptance, in any order")

    def lines_after(self, order):
        self.tearDown()
        self.setUp()
        self.write("b accepted\n", "docs/b.txt")
        run("todo", "reopen", "1.1", "two files")
        run("todo", "done", "1.1", "file:docs/note.txt", "file:docs/b.txt", "Both ready")
        code, err = self.accept()
        self.assertEqual(code, 0, err)
        shutil.copy(self.case() / "docs/b.txt", self.case() / "docs/note.txt")  # one accepted file given the other's bytes
        code, out, err = run("todo", "done", "1.1", *order, "Both revised")
        self.assertEqual(code, 0, out + err)
        return sorted(pr.split(" · ")[0] for k, pr in grammar.parse_todo(self.todo()).phase(1).items[0].evidence if k == "file")

    def test_two_accepted_files_one_given_the_others_bytes_in_either_order(self):  # Codex acceptance, round 13
        self.assertEqual(self.lines_after(["file:docs/note.txt", "file:docs/b.txt"]),
                         self.lines_after(["file:docs/b.txt", "file:docs/note.txt"]))

    def test_two_accepted_files_given_the_same_new_bytes_in_either_order(self):  # Codex acceptance, round 14
        def once(order):
            self.tearDown()
            self.setUp()
            self.write("b accepted\n", "docs/b.txt")
            run("todo", "reopen", "1.1", "two files")
            run("todo", "done", "1.1", "file:docs/note.txt", "file:docs/b.txt", "Both ready")
            code, err = self.accept()
            self.assertEqual(code, 0, err)
            self.write("C\n")
            self.write("C\n", "docs/b.txt")
            code, out, err = run("todo", "done", "1.1", *order, "Same revised note")
            self.assertEqual(code, 0, out + err)
            return sorted(pr.split(" · ")[0] for k, pr in grammar.parse_todo(self.todo()).phase(1).items[0].evidence if k == "file")
        self.assertEqual(once(["file:docs/note.txt", "file:docs/b.txt"]), once(["file:docs/b.txt", "file:docs/note.txt"]))

    def test_an_archive_of_bytes_still_held_promises_no_move(self):  # Codex acceptance, round 14
        code, err = self.accept()
        self.assertEqual(code, 0, err)
        shutil.copy(self.case() / "docs/note.txt", self.case().parent.parent / "archive.txt")
        code, out, err = run("todo", "done", "1.1", "file:archive.txt", "file:docs/note.txt", "Checked")
        self.assertNotIn("the proof moves to the copy", out + err, "nothing to move: the proof's file holds its version")

    def test_no_copy_asked_where_a_named_file_of_the_item_holds_the_version(self):  # 74.6 — round 15
        shutil.copy(self.case() / "docs/note.txt", self.case() / "docs/b.txt")
        run("todo", "reopen", "1.1", "two files")
        run("todo", "done", "1.1", "file:docs/note.txt", "file:docs/b.txt", "Both ready")
        code, err = self.accept()
        self.assertEqual(code, 0, err)
        shutil.copy(self.case() / "docs/note.txt", self.case().parent.parent / "archive.txt")
        self.write("Version B: the live file goes on.\n")
        code, out, err = run("todo", "done", "1.1", "file:archive.txt", "file:docs/b.txt", "Checked")
        self.assertEqual(code, 4, out + err)
        self.assertIn("your call again without file:archive.txt", err, "b.txt holds the version: nothing to copy (round 20)")
        code, out, err = run("todo", "done", "1.1", "file:docs/b.txt", "Checked")
        self.assertEqual(code, 0, out + err)
        shutil.rmtree(self.case().parent.parent / ".backup") if (self.case().parent.parent / ".backup").exists() else None
        self.assertNotIn("changed since done", run("order")[1])
        self.assertEqual(run("check")[0], 0, "no line stands on an archive that can be cleared away")

    def test_bytes_written_by_this_call_are_no_version_done_against(self):  # 74.7 — round 15
        self.write("b accepted\n", "docs/b.txt")
        run("todo", "reopen", "1.1", "two files")
        run("todo", "done", "1.1", "file:docs/note.txt", "file:docs/b.txt", "Both ready")
        code, err = self.accept()
        self.assertEqual(code, 0, err)
        self.write("C\n")
        self.write("C\n", "docs/b.txt")
        for order in (["file:docs/note.txt", "file:docs/b.txt"], ["file:docs/b.txt", "file:docs/note.txt"]):
            code, out, err = run("todo", "done", "1.1", *order, "Revised proofs")
            self.assertEqual(code, 0, out + err)
            self.assertNotIn("the version done against", out + err, "C was written now, nothing was done against it")

    def test_an_inside_copy_named_beside_the_archive_needs_no_cp(self):  # 74.4 — Codex acceptance, round 16
        code, err = self.accept()
        self.assertEqual(code, 0, err)
        shutil.copy(self.case() / "docs/note.txt", self.case().parent.parent / "archive a.txt")
        shutil.copy(self.case() / "docs/note.txt", self.case() / "docs/kept a.txt")
        self.write("C\n")
        code, out, err = run("todo", "done", "1.1", "file:archive a.txt", "file:docs/kept a.txt", "Keep accepted A")
        self.assertEqual(code, 4, out + err)
        self.assertIn("your call again without 'file:archive a.txt'", err, "the inside copy keeps it; the archive is not needed")
        self.assertNotIn("cp -- ", err)
        code, out, err = run("todo", "done", "1.1", "file:docs/kept a.txt", "Keep accepted A")
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("changed since done", run("order")[1])

    def test_the_door_promises_no_move_beside_a_new_version(self):  # 74.4 — Codex acceptance, round 17
        code, err = self.accept()
        self.assertEqual(code, 0, err)
        shutil.copy(self.case() / "docs/note.txt", self.case().parent.parent / "archive.txt")
        self.write("Later draft\n")
        call = ("1.1", "file:archive.txt", "file:docs/note.txt", "Use the approved and revised notes")
        code, out, err = run("todo", "done", *call)
        self.assertEqual(code, 4, out + err)
        door = err.split("recovery: ", 1)[1].strip()
        self.assertNotIn("moves", door)
        code, out, err = follow(door, call)
        self.assertEqual(code, 0, out + err)
        self.assertIn("acceptance starts over", out + err)

    def test_a_hard_link_inside_the_case_is_the_cases_file(self):  # 74.4 — Codex acceptance, round 17
        import os as os_
        code, err = self.accept()
        self.assertEqual(code, 0, err)
        shutil.copy(self.case() / "docs/note.txt", self.case().parent.parent / "archive.txt")
        os_.link(self.case().parent.parent / "archive.txt", self.case() / "docs/approved.txt")
        self.write("Later draft\n")
        code, out, err = run("todo", "done", "1.1", "file:archive.txt", "file:docs/approved.txt", "Use approved bytes")
        self.assertNotIn("lies outside the case", out + err)

    def test_two_new_copies_tell_the_move_from_before_the_call(self):  # 74.7 — Codex acceptance, round 17
        code, err = self.accept()
        self.assertEqual(code, 0, err)
        for name in ("approved-a.txt", "approved-b.txt"):
            shutil.copy(self.case() / "docs/note.txt", self.case() / "docs" / name)
        self.write("Later draft\n")
        code, out, err = run("todo", "done", "1.1", "file:docs/approved-b.txt", "file:docs/approved-a.txt", "Use approved bytes")
        self.assertEqual(code, 0, out + err)
        self.assertIn("the proof moved to docs/approved-b.txt", out + err)
        self.assertNotIn("the proof in docs/approved-a.txt named", out + err)
        self.assertEqual((out + err).count("the proof moved to"), 1, "one move, from where the proof stood before the call")

    def test_an_archive_named_like_a_folder_el_cannot_enter(self):  # 74.4 — Codex acceptance, round 18 (Python 3.9)
        code, err = self.accept()
        self.assertEqual(code, 0, err)
        root = self.case().parent.parent
        (root / "docs").mkdir()
        shutil.copy(self.case() / "docs/note.txt", root / "docs/archive.txt")
        self.write("B\n")
        (self.case() / "docs").chmod(0o600)
        try:
            code, out, err = run("todo", "done", "1.1", "file:docs/archive.txt", "Notes ready")
        finally:
            (self.case() / "docs").chmod(0o755)
        self.assertEqual(code, 4, out + err)
        self.assertIn("lies outside the case", err, "the archive is read, not a write error")

    def test_a_name_with_brackets_reads_back_and_holds(self):
        # 74.4 — Codex acceptance, round 19: `approved [signed].txt` was a name el's proof line could not read back, so it
        # held nothing and a copy of the archive was asked; since 2026-12-17 (76.1) the proof line reads a name with one
        # level of brackets as every other door does — it holds the version, and the archive is refused as not needed
        code, err = self.accept()
        self.assertEqual(code, 0, err)
        shutil.copy(self.case() / "docs/note.txt", self.case().parent.parent / "archive.txt")
        shutil.copy(self.case() / "docs/note.txt", self.case() / "docs/approved [signed].txt")
        self.write("B\n")
        code, out, err = run("todo", "done", "1.1", "file:archive.txt", "file:docs/approved [signed].txt", "Notes ready")
        self.assertEqual(code, 4, out + err)
        self.assertNotIn("cp -- ", err)
        self.assertIn("your call again without file:archive.txt", err)
        code, out, err = run("todo", "done", "1.1", "file:docs/approved [signed].txt", "Notes ready")
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("changed since done", run("order")[1])

    def test_two_archives_are_swapped_each(self):  # 74.6 — Codex acceptance, round 19: «or» read as «either»
        code, err = self.accept()
        self.assertEqual(code, 0, err)
        backup = self.case().parent.parent / ".backup"
        backup.mkdir()
        for name in ("a.txt", "b.txt"):
            shutil.copy(self.case() / "docs/note.txt", backup / name)
        self.write("B\n")
        call = ("1.1", "file:.backup/a.txt", "file:.backup/b.txt", "Notes ready")
        code, out, err = run("todo", "done", *call)
        self.assertEqual(code, 4, out + err)
        door = err.split("recovery: ", 1)[1].strip()
        self.assertIn("in place of each of file:.backup/a.txt and file:.backup/b.txt", door)
        code, out, err = follow(door, call)
        self.assertEqual(code, 0, out + err)
        shutil.rmtree(backup)
        self.assertEqual(run("check")[0], 0)

    def test_the_receipt_says_a_renewed_line_is_one_proof_with_another(self):  # Codex acceptance, round 20
        self.write("b accepted\n", "docs/b.txt")
        run("todo", "reopen", "1.1", "two files")
        run("todo", "done", "1.1", "file:docs/note.txt", "file:docs/b.txt", "Both ready")
        code, err = self.accept()
        self.assertEqual(code, 0, err)
        shutil.copy(self.case() / "docs/note.txt", self.case() / "docs/b.txt")
        shutil.copy(self.case() / "docs/note.txt", self.case() / "docs/c.txt")
        code, out, err = run("todo", "done", "1.1", "file:docs/b.txt", "file:docs/c.txt", "A kept")
        self.assertEqual(code, 0, out + err)
        self.assertIn("one proof with docs/c.txt now", out + err)

    def test_a_hard_link_inside_is_not_named_as_the_archive(self):  # 74.8 — Codex acceptance, round 21
        import os as os_
        code, err = self.accept()
        self.assertEqual(code, 0, err)
        backup = self.case().parent.parent / ".backup"
        backup.mkdir()
        shutil.copy(self.case() / "docs/note.txt", backup / "note.txt")
        os_.link(backup / "note.txt", self.case() / "docs/kept.txt")
        self.write("B\n")
        code, out, err = run("todo", "done", "1.1", "file:.backup/note.txt", "file:docs/kept.txt", "Keep the approved note")
        self.assertEqual(code, 4, out + err)
        self.assertIn("your call again without file:.backup/note.txt", err)
        self.assertNotIn("file:docs/kept.txt", err.split("recovery: ", 1)[1])

    def test_an_archive_beside_an_unchanged_file_is_not_needed(self):  # 74.8 — Codex acceptance, round 21
        code, err = self.accept()
        self.assertEqual(code, 0, err)
        backup = self.case().parent.parent / ".backup"
        backup.mkdir()
        shutil.copy(self.case() / "docs/note.txt", backup / "note.txt")
        code, out, err = run("todo", "done", "1.1", "file:.backup/note.txt", "file:docs/note.txt", "Keep the approved note")
        self.assertEqual(code, 4, out + err)
        self.assertIn("your call again without file:.backup/note.txt", err)

    def test_a_batch_receipt_reads_each_items_own_proofs(self):  # 74.9 — Codex acceptance, round 21
        self.write("A\n", "docs/a.txt")
        self.write("B\n", "docs/b.txt")
        self.write("A\n", "docs/c.txt")
        run("todo", "reopen", "1.1", "batch")
        run("todo", "add", "1", "Second", "--expect", "[file: docs/b.txt]")
        run("todo", "done", "1.1", "file:docs/a.txt", "file:docs/b.txt", "one")
        run("todo", "done", "1.2", "file:docs/b.txt", "file:docs/c.txt", "two")
        self.as_("reviewer1002")
        run("todo", "accept", "1.1", "--by", "subagent", "ok")
        run("todo", "accept", "1.2", "--by", "subagent", "ok")
        self.as_("doer1002")
        shutil.copy(self.case() / "docs/a.txt", self.case() / "docs/b.txt")
        code, out, err = run("todo", "done", "1.1-1.2", "file:docs/b.txt", "file:docs/c.txt", "Use the shared revision")
        self.assertEqual(code, 0, out + err)
        line = next(ln for ln in (out + err).split("\n") if "new version recorded" in ln)
        self.assertIn("1.1 docs/b.txt", line)
        self.assertIn("one proof with", line)

    def test_the_move_story_follows_the_line_to_where_it_ends(self):  # 74.7 — Codex acceptance, round 19
        self.write("b accepted\n", "docs/b.txt")
        run("todo", "reopen", "1.1", "two files")
        run("todo", "done", "1.1", "file:docs/note.txt", "file:docs/b.txt", "Both ready")
        code, err = self.accept()
        self.assertEqual(code, 0, err)
        shutil.copy(self.case() / "docs/note.txt", self.case() / "docs/b.txt")
        shutil.copy(self.case() / "docs/note.txt", self.case() / "docs/c.txt")
        code, out, err = run("todo", "done", "1.1", "file:docs/b.txt", "file:docs/c.txt", "A kept")
        self.assertEqual(code, 0, out + err)
        lines = [pr for k, pr in grammar.parse_todo(self.todo()).phase(1).items[0].evidence if k == "file"]
        final = {re.search(r"\((docs/[^)]+)\)", pr).group(1) for pr in lines}
        for m in re.finditer(r"the proof (?:in \S+ )?moved to (\S+?)(?: —|$)", out + err):
            self.assertIn(m.group(1), final, f"the story names a path the item holds: {out + err}")

    def test_a_file_and_its_copy_of_new_bytes_are_one_proof(self):  # 74.7 — Codex acceptance, round 18
        code, err = self.accept()
        self.assertEqual(code, 0, err)
        self.write("C\n", "docs/revised.txt")
        shutil.copy(self.case() / "docs/revised.txt", self.case() / "docs/revised copy.txt")
        code, out, err = run("todo", "done", "1.1", "file:docs/revised.txt", "file:docs/revised copy.txt", "Notes ready")
        self.assertEqual(code, 0, out + err)
        lines = [pr for k, pr in grammar.parse_todo(self.todo()).phase(1).items[0].evidence if k == "file"]
        self.assertEqual(sum("#" in pr and pr.rsplit("#", 1)[1] == lines[-1].rsplit("#", 1)[1] for pr in lines), 1, self.todo())
        self.assertNotIn("the version done against", out + err)

    def test_two_new_copies_in_either_order_leave_the_same_line(self):
        def once(order):
            self.tearDown()
            self.setUp()
            for name in ("x.txt", "y.txt"):
                shutil.copy(self.case() / "docs/note.txt", self.case() / "docs" / name)
            run("todo", "done", "1.1", *order, "Moved")
            return sorted(pr.split(" · ")[0] for k, pr in grammar.parse_todo(self.todo()).phase(1).items[0].evidence if k == "file")
        self.assertEqual(once(["file:docs/x.txt", "file:docs/y.txt"]), once(["file:docs/y.txt", "file:docs/x.txt"]))


class RootModeCopy(unittest.TestCase):  # Codex acceptance, round 4: in root mode «inside the case» is the whole project
    def setUp(self):
        import os
        import tempfile
        from pathlib import Path
        self.tmp = tempfile.TemporaryDirectory()
        self.old = os.getcwd()
        os.chdir(self.tmp.name)
        self.saved = {k: os.environ.get(k) for k in ("EL_HINTS", "EL_SESSION", "EL_TWO_HANDS", "EL_CASE")}
        os.environ.pop("EL_CASE", None)
        os.environ.update(EL_HINTS="0", EL_SESSION="root1209", EL_TWO_HANDS="1")
        self.root = Path(self.tmp.name)
        run("case", "new", "--root", "project", "--goal", "Keep the notes")
        run("phase", "open", "1", "Draft", "--goal", "notes [file: docs/a.txt]")
        run("todo", "add", "1", "Write a", "--expect", "[file: docs/a.txt]")
        (self.root / "docs").mkdir()
        (self.root / "docs/a.txt").write_text("A\n", encoding="utf-8")
        code, out, err = run("todo", "done", "1.1", "file:docs/a.txt", "a written")
        self.assertEqual(code, 0, out + err)
        os.environ["EL_SESSION"] = "root1209b"
        code, out, err = run("todo", "accept", "1.1", "--by", "subagent", "read a")
        self.assertEqual(code, 0, out + err)
        os.environ["EL_SESSION"] = "root1209"
        shutil.copy(self.root / "docs/a.txt", self.root / "archive.txt")
        (self.root / "docs/a.txt").write_text("B\n", encoding="utf-8")

    def tearDown(self):
        import os
        os.chdir(self.old)
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def test_a_place_el_would_not_version_gives_way_to_evidence(self):  # Codex acceptance, round 6
        code, out, err = run("mv", "docs/a.txt", "parking/a.txt")
        self.assertEqual(code, 0, out + err)
        (self.root / "parking/a.txt").write_text("C\n", encoding="utf-8")
        code, out, err = run("todo", "done", "1.1", "file:archive.txt", "a written")
        self.assertEqual(code, 4, out + err)
        self.assertNotIn("parking/a.", err, "a copy into parking/ would carry no version in root mode")
        code, out, err = follow(err.split("recovery: ", 1)[1].strip(), ("1.1", "file:archive.txt", "a written"))
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("changed since done", run("order")[1])

    def test_two_archives_of_the_same_bytes_are_one_copy(self):  # 74.6 — Codex acceptance, round 17
        (self.root / "docs/b.txt").write_text("A\n", encoding="utf-8")
        run("todo", "reopen", "1.1", "two files")
        (self.root / "docs/a.txt").write_text("A\n", encoding="utf-8")
        self.assertEqual(run("todo", "done", "1.1", "file:docs/a.txt", "file:docs/b.txt", "both")[0], 0)
        os.environ["EL_SESSION"] = "root1209b"
        self.assertEqual(run("todo", "accept", "1.1", "--by", "subagent", "read both")[0], 0)
        os.environ["EL_SESSION"] = "root1209"
        self.assertEqual(run("mv", "docs/b.txt", "parking/b.txt")[0], 0)
        (self.root / "docs/a.txt").write_text("B\n", encoding="utf-8")
        call = ("1.1", "file:archive.txt", "file:parking/b.txt", "Use the accepted copy")
        code, out, err = run("todo", "done", *call)
        self.assertEqual(code, 4, out + err)
        door = err.split("recovery: ", 1)[1].strip()
        self.assertEqual(door.count("cp -- "), 1, "one version, one copy")
        code, out, err = follow(door, call)
        self.assertEqual(code, 0, out + err)

    def test_a_named_file_el_does_not_version_holds_nothing(self):  # 74.6 — Codex acceptance, round 16
        (self.root / "docs/b.txt").write_text("A\n", encoding="utf-8")
        run("todo", "reopen", "1.1", "two files")
        (self.root / "docs/a.txt").write_text("A\n", encoding="utf-8")
        self.assertEqual(run("todo", "done", "1.1", "file:docs/a.txt", "file:docs/b.txt", "both")[0], 0)
        os.environ["EL_SESSION"] = "root1209b"
        self.assertEqual(run("todo", "accept", "1.1", "--by", "subagent", "read both")[0], 0)
        os.environ["EL_SESSION"] = "root1209"
        self.assertEqual(run("mv", "docs/b.txt", "parking/b.txt")[0], 0)
        (self.root / "docs/a.txt").write_text("B\n", encoding="utf-8")
        code, out, err = run("todo", "done", "1.1", "file:archive.txt", "file:parking/b.txt", "Use the accepted copy")
        self.assertEqual(code, 4, out + err)

    def test_a_first_version_written_by_this_call_is_no_version_done_against(self):  # 74.7 — round 16
        (self.root / "records").mkdir()
        (self.root / "records/r.txt").write_text("R\n", encoding="utf-8")
        run("todo", "reopen", "1.1", "records")
        self.assertEqual(run("todo", "done", "1.1", "file:records/r.txt", "r")[0], 0)
        (self.root / "records/r.txt").write_text("C\n", encoding="utf-8")
        (self.root / "docs/c.txt").write_text("C\n", encoding="utf-8")
        run("readme", "add", "links", "records/ — notes")
        code, out, err = run("todo", "done", "1.1", "file:records/r.txt", "file:docs/c.txt", "Latest draft")
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("the version done against", out + err)

    def test_a_project_file_that_carries_no_version_is_refused_with_a_door(self):
        code, out, err = run("todo", "done", "1.1", "file:archive.txt", "a written")
        self.assertEqual(code, 4, out + err)
        code, out, err = follow(err.split("recovery: ", 1)[1].strip(), ("1.1", "file:archive.txt", "a written"))
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("changed since done", run("order")[1])


class TheMoveStoryReadsItsOwnFile(Base):  # Codex acceptance, round 3: the story was chosen by the item, not the file
    def test_a_renewal_of_another_file_is_told_as_that_file(self):
        self.write("Other accepted bytes.\n", "docs/b.txt")
        run("todo", "reopen", "1.1", "two files")
        run("todo", "done", "1.1", "file:docs/note.txt", "file:docs/b.txt", "Both ready")
        code, err = self.accept()
        self.assertEqual(code, 0, err)
        shutil.copy(self.case() / "docs/note.txt", self.case() / "docs/kept.txt")
        self.write("Version B: the live file goes on.\n")
        self.write("b changed\n", "docs/b.txt")
        code, out, err = run("todo", "done", "1.1", "file:docs/kept.txt", "file:docs/b.txt", "Both ready")
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("docs/kept.txt was a proof of 1.1 of its own", out + err)
        self.assertIn("new version recorded", out + err)


if __name__ == "__main__":
    unittest.main()
