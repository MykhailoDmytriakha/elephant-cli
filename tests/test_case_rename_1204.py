"""A report of 2026-12-04: a case opened about one person's pension widened to a couple's whole retirement, and its name
said the narrow thing at the first line of every entry. No door renamed it — `el case` knew new · list · use · cancel ·
reopen; the way round was `mv` by hand and a README rewritten past el.

The owner's word the same day: a case is renamed only on his direct word to THIS rename — «yes, rename it», never a
general one. el cannot hear the owner and does not judge words: without `--by owner "<his words>"` nothing is written and
the refusal prints the question to put to him; with it, the folder takes the new name (its date of birth kept), every
link into it follows — in every case of the space and in `.someday/` — and so does every session's hand, and the journal
keeps the old name, the new one and his words side by side. A file el does not write (CLAUDE.md, a recipe, a person's
card) is named, not rewritten. A refusal on the way moves the folder back."""
import os
import re
import shlex
import shutil
import tempfile
from pathlib import Path
from unittest import mock

from elephant import commands, grammar, stamp
from tests.test_commands import run
from tests.test_own_lines_1028 import Base

NEW = "shop and the cafe"
YES = "yes, rename it to shop and the cafe"


class Rename(Base):
    def cases(self) -> Path:
        return Path(self.tmp.name, ".cases")

    def find(self, suffix: str) -> Path:
        return next(p for p in self.cases().rglob(f"*-{suffix}") if p.is_dir())

    def snapshot(self) -> dict:
        return {p.relative_to(self.tmp.name).as_posix(): p.read_bytes()
                for p in Path(self.tmp.name).rglob("*") if p.is_file() and "hands" not in p.parts}

    def refused(self, *argv, code=4):
        c, out, err = run(*argv)
        self.assertEqual(c, code, out + err)
        return err

    def renamed(self, *extra):
        return self.ok("case", "rename", NEW, "--by", "owner", YES, *extra)[0]


class TheOwnersWordGates(Rename):
    def test_without_his_word_nothing_moves_and_the_question_is_printed(self):
        before = self.snapshot()
        err = self.refused("case", "rename", NEW)
        self.assertEqual(self.snapshot(), before, "nothing written, nothing moved")
        self.assertIn("renamed only on the owner's direct word to this rename", err)
        self.assertRegex(err, r'ask the owner, and wait for the answer: rename the case "shop" to "shop and the cafe" — '
                              r'folder \d{4}-\d{2}-\d{2}-shop → \d{4}-\d{2}-\d{2}-shop-and-the-cafe\?')
        self.assertIn("a general word is not one", err)
        last = err.strip().split("\n")[-1]  # the door is the last line, for a `tail -1` reader
        self.assertRegex(last, r'el --case=\d{4}-\d{2}-\d{2}-shop case rename "shop and the cafe" --by owner')

    def test_the_printed_door_runs_once_the_owners_words_stand_in_the_place(self):
        err = self.refused("case", "rename", NEW)
        door = re.search(r"recovery: (el --case=\S+ case rename .*)$", err, re.M).group(1)
        argv = shlex.split(door)[1:]
        self.refused(*argv)  # as printed — the place, not his words: refused, never recorded as the owner's word
        self.assertTrue(self.find("shop").is_dir())
        argv[-1] = YES
        self.ok(*argv)
        self.assertTrue(self.find("shop-and-the-cafe").is_dir())

    def test_another_hand_is_not_the_owner(self):
        err = self.refused("case", "rename", NEW, "--by", "codex", "looks right")
        self.assertIn("--by codex is not the owner's word", err)
        self.assertTrue(self.find("shop").is_dir())

    def test_the_owner_named_without_his_words_is_refused(self):
        err = self.refused("case", "rename", NEW, "--by", "owner")
        self.assertIn("the owner's words are missing", err)

    def test_the_words_may_come_before_the_option(self):  # the late positional, as the older argparse leaves it
        self.ok("case", "rename", NEW, YES, "--by", "owner")
        self.assertTrue(self.find("shop-and-the-cafe").is_dir())

    def test_a_general_word_or_a_no_is_not_the_owners_word(self):  # Codex, acceptance of 72.1: both moved the folder
        before = self.snapshot()
        for words in ("do everything", "делай всё до конца", "go ahead", "no, keep the name", "нет", "не переименовывай",
                      "yes, do everything",  # r10: a yes that does not speak of the rename
                      "No, keep Shop. Did you ask the team about shop and the cafe? Yes, I did.",
                      "You may rename any case whenever you want", "Rename the shop to kiosk",  # Codex, round 2
                      "rename to «shop and the cafe»? — no", "no, not shop and the cafe",
                      "Should we rename to shop and the cafe?", "Don’t rename it to shop and the cafe",  # round 3
                      "rename to «shop and the cafe»? — no. Could we keep shop?",
                      "I’d rather keep the current name than rename it to shop and the cafe.",  # round 4
                      "Rename to shop and the cafe？ No, keep the current name.", "«Rename to shop and the cafe?»",
                      "do everything with shop and the cafe", "maybe shop and the cafe",
                      "Call me before you rename it to shop and the cafe.",  # round 5: a verb that begins other requests
                      "go ask the team about shop and the cafe", "назови причины, потом shop and the cafe",
                      "Давай сначала обсудим название «shop and the cafe»", "ok, let us talk about shop and the cafe",  # r7
                      "хорошо бы сначала спросить про shop and the cafe",
                      "Yes/no? Should we rename it?", "Yes, send the shop and the cafeteria invoice.",  # r11
                      "Yes or no? Should we rename it?", "Да или нет? Переименовать?",  # r12
                      "Yes / no? Should we rename it?", "Да — или нет? Переименовать?", "Yes-or-no: rename it?",  # r13
                      "Yes ? Should we rename it?",  # r14
                      "Yes, or no? Should we rename it?", "«Да» или «нет»? Переименовать?",  # r15
                      "Yes／no on the rename",  # r16
                      "Yes, or no to shop and the cafe", "Да, или нет — shop and the cafe",  # r20
                      "Yes and no about the rename.", "Да и нет, переименовать?",  # r28
                      "Yes and… no, I have mixed feelings about the rename.", "Да и… нет, с переименованием не решил.",
                      "Yes, rename it — but don't touch the folder.",  # r29: a no anywhere
                      "Yes-ish about the rename.", "Yes–ish about the rename.", "Да—ну, переименуй",  # r37, r38
                      "“Yes” / “maybe” about the rename.",  # r39
                      "„Да“ / „может быть“, переименовать.", "Yes―ish about the rename."):  # r40: by Unicode class
            self.refused("case", "rename", NEW, "--by", "owner", words)
        self.assertEqual(self.snapshot(), before)

    def test_a_bare_yes_goes_with_its_question(self):
        err = self.refused("case", "rename", NEW, "--by", "owner", "yes")
        self.assertIn("does not speak of the rename", err)
        self.ok("case", "rename", NEW, "--by", "owner", "да, переименуй")  # the owner's own example: el asked the question
        self.assertTrue(self.find("shop-and-the-cafe").is_dir())

    def test_the_owners_words_in_his_language(self):
        self.ok("case", "rename", NEW, "--by", "owner", "да, переименуй в «shop and the cafe»")
        self.assertIn("ответ владельца на вопрос el: «да, переименуй в «shop and the cafe»»", (self.find("shop-and-the-cafe") / "JOURNAL.md").read_text(encoding="utf-8"))

    def test_the_door_names_its_case_when_the_hand_is_elsewhere(self):  # Codex, 72.1: the door renamed the hand's case
        shop = self.find("shop").name
        self.ok("case", "new", "bakery", "--goal", "bread")  # the hand moves to bakery
        err = self.refused("--case", shop, "case", "rename", NEW)
        door = re.search(r"recovery: (el --case=\S+ case rename .*)$", err, re.M).group(1)
        argv = shlex.split(door)[1:]
        argv[-1] = YES
        self.ok(*argv)
        self.assertTrue(self.find("shop-and-the-cafe").is_dir())
        self.assertTrue(self.find("bakery").is_dir())

    def test_a_second_text_is_renames_only(self):
        self.refused("case", "cancel", "not needed", "extra words", code=2)
        self.refused("case", "cancel", "not needed", "--by", "owner", code=2)


class TheCaseTakesTheName(Rename):
    def setUp(self):
        super().setUp()
        self.ok("phase", "open", "1", "Stock", "--goal", "the stock is counted [file: docs/stock.md]")
        (self.find("shop") / "docs").mkdir()
        (self.find("shop") / "docs" / "stock.md").write_text("# Stock\nsummary: what is on the shelves\n", encoding="utf-8")
        self.ok("todo", "add", "1", "count the stock", "--expect", "[file: docs/stock.md]")
        self.ok("todo", "done", "1.1", "file:docs/stock.md", "counted")
        self.was = self.find("shop").name

    def test_the_reports_acceptance(self):
        out = self.renamed()
        case = self.find("shop-and-the-cafe")
        self.assertEqual(case.name[:10], self.was[:10], "the folder keeps its date of birth")
        self.assertFalse((self.cases() / self.was).exists())
        self.assertIn(f"folder {self.was} → {case.name}", out)
        for name, head in (("README.md", f"# {NEW}"), ("TODO.md", f"# TODO — {NEW}"), ("JOURNAL.md", f"# JOURNAL — {NEW}")):
            text = (case / name).read_text(encoding="utf-8")
            self.assertTrue(text.startswith(head + "\n"), name)
            self.assertEqual(stamp.verify(text), (True, "ok"), name)
        journal = (case / "JOURNAL.md").read_text(encoding="utf-8")
        self.assertIn(f"дело переименовано: «shop» → «{NEW}»", journal)
        self.assertIn(self.was, journal, "the old folder is in the journal")
        self.assertIn(f"ответ владельца на вопрос el: «{YES}»", journal)
        code, out, err = run("check")
        self.assertEqual(code, 0, out + err)
        entry = self.ok()[0]
        self.assertIn(NEW, entry)
        self.assertNotIn("changed", entry.split("— the case on disk")[0], "the proof is the version it was done against")
        listing = self.ok("case", "list")[0]
        self.assertIn(case.name, listing)
        self.assertNotRegex(listing, rf"{re.escape(self.was)}(?![\w-])")

    def test_the_hand_follows_the_folder(self):
        self.renamed()
        out, _ = self.ok("log", "DECISION", "after the rename")
        self.assertIn("after the rename", (self.find("shop-and-the-cafe") / "JOURNAL.md").read_text(encoding="utf-8"))
        self.assertNotIn("had no case in hand", out)

    def test_the_same_name_is_refused(self):
        err = self.refused("case", "rename", "shop", "--by", "owner", "yes, call it shop")
        self.assertIn("named «shop» already", err)

    def test_words_that_keep_the_folder_change_the_title_only(self):
        out = self.ok("case", "rename", "Shop!", "--by", "owner", "yes, call it Shop!")[0]
        self.assertIn(f"folder stays {self.was}", out)
        self.assertTrue((self.find("shop") / "README.md").read_text(encoding="utf-8").startswith("# Shop!\n"))

    def test_a_closed_case_is_opened_first(self):
        self.ok("phase", "close", "1", "counted", "--reflect", "the shelves were plain", "--align", "nothing changes")
        self.ok("done", "the stock is known")
        err = self.refused("case", "rename", NEW, "--by", "owner", YES)
        self.assertIn("case reopen", err)
        self.assertTrue(self.find("shop").is_dir())

    def test_a_refusal_on_the_way_moves_the_folder_back(self):
        before = self.snapshot()
        boom = commands.StoreError("the system refused a write", 4)
        with mock.patch.object(commands, "_carry_versions", side_effect=boom):  # the last step, after the move
            code, out, err = run("case", "rename", NEW, "--by", "owner", YES)
        self.assertEqual(code, 4, out + err)
        self.assertEqual(self.snapshot(), before, "the folder back in its place, every file as it was")
        self.assertFalse(list(self.cases().glob("*-shop-and-the-cafe")))


class LinksIntoItFollow(Rename):
    def setUp(self):
        super().setUp()
        self.ok("phase", "open", "1", "Stock", "--goal", "the stock is counted")
        self.ok("spawn", "supplier", "--goal", "a supplier is found")
        self.ok("case", "use", self.find("shop").name)
        self.ok("case", "new", "bakery", "--goal", "bread on the shelves")
        bakery = self.find("bakery")
        (bakery / "docs").mkdir()
        self.note = bakery / "docs" / "next-door.md"
        self.note.write_text(f"# Next door\nsummary: the shop next door\n\nIts supplier: "
                             f"[supplier](../../{self.find('shop').name}/{self.find('supplier').name}/README.md) · "
                             f"[the shop](../../{self.find('shop').name}/README.md)\n", encoding="utf-8")
        self.ok("phase", "open", "1", "Neighbours", "--goal", "the neighbours known")
        self.ok("todo", "add", "1", "write down the neighbours")
        self.ok("todo", "done", "1.1", "file:docs/next-door.md", "written")  # a versioned proof that links into the shop
        self.ok("case", "use", self.find("shop").name)
        self.was = self.find("shop").name

    def test_every_link_into_the_case_follows_and_its_names_too(self):
        out = self.renamed()
        shop, child = self.find("shop-and-the-cafe"), self.find("supplier")
        self.assertEqual(child.parent, shop, "the nested case moved with it")
        self.assertIn(f"[the shop](../../{shop.name}/README.md)", self.note.read_text(encoding="utf-8"))
        self.assertIn(f"../../{shop.name}/{child.name}/README.md", self.note.read_text(encoding="utf-8"))
        self.assertIn(f"- parent: [{shop.name}](../README.md)", (child / "README.md").read_text(encoding="utf-8"))
        self.assertIn("next-door.md", out)
        code, out, err = run("check", "--all")
        self.assertEqual(code, 0, out + err)
        self.assertNotRegex((child / "README.md").read_text(encoding="utf-8"), rf"{re.escape(self.was)}(?![\w-])")

    def test_a_versioned_proof_of_a_rewritten_document_stays_fresh(self):
        self.renamed()
        out = self.ok("--case", self.find("bakery").name)[0]
        self.assertNotIn("changed since", out)
        self.assertNotIn("changed", out.split("— the case on disk")[0])

    def test_renaming_the_nested_case_moves_the_parents_wait(self):
        self.ok("--case", self.find("supplier").name, "case", "rename", "flour supplier", "--by", "owner", "yes, rename it")
        child = self.find("flour-supplier")
        shop = self.find("shop")
        todo = (shop / "TODO.md").read_text(encoding="utf-8")
        readme = (shop / "README.md").read_text(encoding="utf-8")
        self.assertIn(f"  - waits: [{child.name}]({child.name}/README.md)", todo)
        self.assertIn(f"- ждёт: [{child.name}]({child.name}/README.md)", readme)
        self.assertNotIn("-supplier/README", readme.replace(child.name, ""))
        self.assertIn(f"вложенное дело переименовано: ", (shop / "JOURNAL.md").read_text(encoding="utf-8"))
        code, out, err = run("check", "--all")
        self.assertEqual(code, 0, out + err)


class HandsAndEnv(Rename):
    def test_a_hand_el_may_not_write_is_said(self):  # Codex, 72.1: it stayed on the old path without a word
        shop = self.find("shop").name
        os.environ["EL_SESSION"] = "other1204"
        self.ok("case", "use", shop)
        os.environ["EL_SESSION"] = "doer1028"
        hands = [f for f in Path(self.tmp.name, "hands").iterdir() if f.is_file() and f.read_text(encoding="utf-8").strip()
                 == f".cases/{shop}"]
        for f in hands:
            f.chmod(0o444)
        try:
            out = self.ok("--case", shop, "case", "rename", NEW, "--by", "owner", YES)[0]
        finally:
            for f in hands:
                f.chmod(0o644)
        if os.access(hands[0], os.W_OK) and os.geteuid() == 0:
            self.skipTest("root writes a read-only file")
        self.assertIn("hand NOT followed", out)
        self.assertIn("el case use", out)

    def test_el_case_naming_a_nested_case_gets_its_new_path(self):  # Codex, 72.1: the parent was printed
        self.ok("phase", "open", "1", "Stock", "--goal", "the stock is counted")
        self.ok("spawn", "supplier", "--goal", "a supplier is found")
        shop, child = self.find("shop").name, self.find("supplier").name
        os.environ["EL_CASE"] = f".cases/{shop}/{child}"
        try:
            out = self.ok("--case", shop, "case", "rename", NEW, "--by", "owner", YES)[0]
        finally:
            os.environ.pop("EL_CASE", None)
        value = re.search(r"export EL_CASE=(\S+)", out).group(1)
        os.environ["EL_CASE"] = value  # the printed value picks the nested case, not its parent
        try:
            entry = self.ok()[0]
        finally:
            os.environ.pop("EL_CASE", None)
        self.assertIn(f"case in hand: {self.find('shop-and-the-cafe').name} › {child}", entry)


class OutsideTheCases(Rename):
    def test_a_file_el_does_not_write_is_named_not_rewritten(self):
        old = self.find("shop").name
        claude = Path(self.tmp.name, "CLAUDE.md")
        claude.write_text(f"# Project\n\n| case | folder |\n| shop | .cases/{old} |\n", encoding="utf-8")
        out = self.renamed()
        self.assertIn(f"CLAUDE.md:4", out)
        self.assertIn(old, claude.read_text(encoding="utf-8"), "el writes no file outside the cases")

    def test_an_idea_in_someday_follows_its_case(self):
        self.ok("todo", "add", "later", "warm the cache on deploy")
        self.ok("done", "the shop works")
        old = self.find("shop").name
        self.ok("--case", old, "case", "reopen", "the cafe joins the shop")
        self.ok("case", "use", old)
        idea = next(Path(self.tmp.name, ".someday").glob("*.md"))
        self.assertIn(old, idea.read_text(encoding="utf-8"))
        self.renamed()
        new = self.find("shop-and-the-cafe").name
        text = idea.read_text(encoding="utf-8")
        self.assertIn(f"from: [{new}](../.cases/{new}/README.md)", text)
        self.assertNotRegex(text, rf"{re.escape(old)}(?![\w-])")


class FilesElLeavesAlone(Rename):
    def test_a_document_that_is_a_link_to_a_recipe_is_named_not_written(self):  # Codex, 72.1: the recipe changed
        shop = self.find("shop").name
        self.ok("case", "new", "bakery", "--goal", "bread")
        howto = Path(self.tmp.name, ".howto")
        howto.mkdir()
        recipe = howto / "bake.md"
        recipe.write_text(f"when: baking\n\n[the shop](../../{shop}/README.md)\n", encoding="utf-8")
        docs = self.find("bakery") / "docs"
        docs.mkdir()
        (docs / "bake.md").symlink_to(recipe)
        before = recipe.read_bytes()
        out = self.ok("--case", shop, "case", "rename", NEW, "--by", "owner", YES)[0]
        self.assertEqual(recipe.read_bytes(), before)
        self.assertIn("docs/bake.md", out.split("still naming the old folder")[1])

    def test_a_case_from_before_el_is_named(self):  # Codex, 72.1: its README kept the old link, the output said nothing
        shop = self.find("shop").name
        legacy = self.cases() / "2001-02-03-Legacy"
        legacy.mkdir()
        (legacy / "README.md").write_text(f"# Legacy\n\nsee [shop](../{shop}/README.md)\n", encoding="utf-8")
        out = self.renamed()
        self.assertIn("2001-02-03-Legacy/README.md", out)

    def test_a_link_in_other_letters_case_follows_where_the_file_system_reads_them_as_one(self):  # Codex, 72.1
        shop = self.find("shop")
        self.ok("case", "new", "bakery", "--goal", "bread")
        docs = self.find("bakery") / "docs"
        docs.mkdir()
        upper = shop.name.upper()
        note = docs / "case.md"
        note.write_text(f"# x\nsummary: x\n\n[shop](../../{upper}/README.md)\n", encoding="utf-8")
        if not (docs / f"../../{upper}/README.md").exists():
            self.skipTest("a file system that reads letters' case apart")
        self.ok("--case", shop.name, "case", "rename", NEW, "--by", "owner", YES)
        new = self.find("shop-and-the-cafe").name
        self.assertIn(f"../../{new}/README.md", note.read_text(encoding="utf-8"))


class Round2(Rename):  # Codex, acceptance of 72.1, round 2
    def test_a_link_to_a_link_file_in_the_case_follows_the_folder(self):
        shop = self.find("shop")
        self.ok("case", "new", "bakery", "--goal", "bread")
        bakery = self.find("bakery")
        (shop / "docs").mkdir()
        (shop / "docs" / "linked.md").symlink_to(bakery / "README.md")
        (bakery / "docs").mkdir()
        note = bakery / "docs" / "alias.md"
        note.write_text(f"# a\nsummary: a\n\n[linked](../../{shop.name}/docs/linked.md)\n", encoding="utf-8")
        self.ok("--case", shop.name, "case", "rename", NEW, "--by", "owner", YES)
        new = self.find("shop-and-the-cafe").name
        self.assertIn(f"(../../{new}/docs/linked.md)", note.read_text(encoding="utf-8"))

    def test_an_alias_of_the_folder_is_named(self):
        shop = self.find("shop")
        self.ok("case", "new", "bakery", "--goal", "bread")
        alias = self.cases() / "alias-to-shop"
        alias.symlink_to(shop.name)
        docs = self.find("bakery") / "docs"
        docs.mkdir()
        note = docs / "alias.md"
        note.write_text("# a\nsummary: a\n\n[shop](../../alias-to-shop/README.md)\n", encoding="utf-8")
        out = self.ok("--case", shop.name, "case", "rename", NEW, "--by", "owner", YES)[0]
        self.assertIn("alias-to-shop", out.split("still naming the old folder")[1], "el writes no link of anyone's: named")

    def test_a_legacy_cases_documents_are_named_not_written(self):
        shop = self.find("shop").name
        legacy = self.cases() / "2001-02-03-Legacy"
        (legacy / "docs").mkdir(parents=True)
        (legacy / "README.md").write_text(f"# Legacy\n\nsee [shop](../{shop}/README.md)\n", encoding="utf-8")
        old = legacy / "docs" / "old.md"
        old.write_text(f"# old\n[shop](../../{shop}/README.md)\n", encoding="utf-8")
        before = old.read_bytes()
        out = self.renamed()
        self.assertEqual(old.read_bytes(), before)
        self.assertIn("2001-02-03-Legacy/docs/old.md", out.split("still naming the old folder")[1])

    def test_a_hand_on_a_nested_case_el_may_not_rewrite_gets_its_own_door(self):
        self.ok("phase", "open", "1", "Stock", "--goal", "the stock is counted")
        self.ok("spawn", "supplier", "--goal", "a supplier is found")
        shop, child = self.find("shop").name, self.find("supplier").name
        os.environ["EL_SESSION"] = "other1204"
        self.ok("case", "use", child)
        os.environ["EL_SESSION"] = "doer1028"
        hands = [f for f in Path(self.tmp.name, "hands").iterdir() if f.is_file()
                 and f.read_text(encoding="utf-8").strip() == f".cases/{shop}/{child}"]
        for f in hands:
            f.chmod(0o444)
        try:
            out = self.ok("--case", shop, "case", "rename", NEW, "--by", "owner", YES)[0]
        finally:
            for f in hands:
                f.chmod(0o644)
        if os.geteuid() == 0:
            self.skipTest("root writes a read-only file")
        self.assertIn(f"el case use {child}", out)
        self.assertNotIn(f"el case use {self.find('shop-and-the-cafe').name}", out)

    def test_a_name_with_a_leading_dash_has_a_door_that_runs(self):
        err = self.refused("case", "rename", "--", "-cafe")
        door = re.search(r"recovery: (el .*)$", err, re.M).group(1)
        argv = shlex.split(door)[1:]
        argv[-1] = "yes, rename it"
        self.ok(*argv)
        self.assertTrue(self.find("cafe").is_dir())


class Round3(Rename):  # Codex, acceptance of 72.1, round 3
    def test_an_alias_of_a_nested_case_is_named(self):
        self.ok("phase", "open", "1", "Stock", "--goal", "the stock is counted")
        self.ok("spawn", "supplier", "--goal", "a supplier is found")
        shop, child = self.find("shop").name, self.find("supplier").name
        (self.cases() / "alias-nested").symlink_to(f"{shop}/{child}")
        out = self.ok("--case", shop, "case", "rename", NEW, "--by", "owner", YES)[0]
        self.assertIn("alias-nested", out.split("still naming the old folder")[1])

    def test_a_link_inside_the_case_is_named_where_it_lies_now(self):
        shop = self.find("shop")
        howto = Path(self.tmp.name, ".howto")
        howto.mkdir()
        recipe = howto / "bake.md"
        recipe.write_text(f"when: baking\n\n[the shop](../../{shop.name}/README.md)\n", encoding="utf-8")
        (shop / "docs").mkdir()
        (shop / "docs" / "recipe.md").symlink_to(recipe)
        before = recipe.read_bytes()
        out = self.renamed()
        new = self.find("shop-and-the-cafe").name
        self.assertEqual(recipe.read_bytes(), before)
        named = out.split("still naming the old folder")[1]
        self.assertIn(f"{new}/docs/recipe.md", named)
        self.assertNotIn(f"{shop.name}/docs/recipe.md", named)


class Round4(Rename):  # Codex, acceptance of 72.1, round 4
    def test_a_name_with_a_question_mark_reads_as_a_name(self):
        self.ok("case", "rename", "Where next?", "--by", "owner", "Yes, call it Where next?")
        self.assertTrue(self.find("where-next").is_dir())

    def test_an_absolute_link_inside_the_case_is_named(self):
        self.ok("phase", "open", "1", "Stock", "--goal", "the stock is counted")
        self.ok("spawn", "supplier", "--goal", "a supplier is found")
        shop, child = self.find("shop"), self.find("supplier")
        (shop / "docs").mkdir()
        (shop / "docs" / "to-child").symlink_to(child.resolve())  # absolute: it dangles after the move
        (shop / "docs" / "near").symlink_to(f"../{child.name}")  # relative: it moves with the folder
        out = self.ok("--case", shop.name, "case", "rename", NEW, "--by", "owner", YES)[0]
        named = out.split("still naming the old folder")[1]
        self.assertIn("docs/to-child", named)
        self.assertNotIn("docs/near", named)

    def test_a_case_file_linked_by_an_absolute_path_into_the_folder_is_refused_first(self):
        shop = self.find("shop")
        (shop / "data").mkdir()
        target = shop / "data" / "TODO.md"
        (shop / "TODO.md").rename(target)
        (shop / "TODO.md").symlink_to(target.resolve())
        before = self.snapshot()
        err = self.refused("case", "rename", NEW, "--by", "owner", YES)
        self.assertEqual(self.snapshot(), before)
        self.assertIn("ln -sfn data/TODO.md", err)
        fix = re.search(r"^\s+(ln -sfn .*)$", err, re.M).group(1)
        argv = shlex.split(fix)
        os.unlink(argv[3])
        os.symlink(argv[2], argv[3])  # what `ln -sfn` does — the printed fix, run
        door = re.search(r"recovery: (el .*)$", err, re.M).group(1)
        self.ok(*shlex.split(door)[1:])
        self.assertTrue((self.find("shop-and-the-cafe") / "TODO.md").exists())


class Round5(Rename):  # Codex, acceptance of 72.1, round 5
    def test_a_name_with_a_typographic_apostrophe_and_a_question_mark(self):
        self.ok("case", "rename", "What’s next?", "--by", "owner", "Yes, call it What’s next?")
        self.assertTrue(self.find("what-s-next").is_dir())

    def test_links_inside_the_case_that_name_the_old_place_are_named_where_they_lie_now(self):
        shop = self.find("shop")
        (shop / "docs").mkdir()
        (shop / "docs" / "stock.md").write_text("# s\nsummary: s\n", encoding="utf-8")
        (shop / "docs" / "abs").symlink_to((shop / "docs" / "stock.md").resolve())
        (shop / "docs" / "rel").symlink_to(f"../../{shop.name}/docs/stock.md")
        (shop / "docs" / "near").symlink_to("stock.md")
        out = self.renamed()
        new = self.find("shop-and-the-cafe").name
        named = out.split("still naming the old folder")[1]
        self.assertIn(f"{new}/docs/abs", named)
        self.assertIn(f"{new}/docs/rel", named)
        self.assertNotIn("docs/near", named)
        self.assertNotIn(f"{shop.name}/docs/abs", named)


class Round6(Rename):  # Codex, acceptance of 72.1, round 6
    def test_a_case_named_yes(self):
        self.ok("case", "rename", "Yes", "--by", "owner", "Yes, rename it to Yes")
        self.assertTrue(self.find("yes").is_dir())

    def test_a_proof_with_a_space_into_the_old_folder_follows(self):  # L15, fixed 2026-12-17: every door reads el's own form
        shop = self.find("shop")
        (shop / "docs").mkdir()
        (shop / "docs" / "stock proof.md").write_text("# s\nsummary: s\n", encoding="utf-8")
        self.ok("case", "new", "bakery", "--goal", "bread")
        self.ok("phase", "open", "1", "Stock", "--goal", "the stock is known")
        self.ok("todo", "add", "1", "check the neighbour's stock")
        self.ok("todo", "done", "1.1", f"file:../{shop.name}/docs/stock proof.md", "recorded")
        out = self.ok("--case", shop.name, "case", "rename", NEW, "--by", "owner", YES)[0]
        self.assertNotIn("does not rewrite yet", out)
        todo = (self.find("bakery") / "TODO.md").read_text(encoding="utf-8")
        new = self.find("shop-and-the-cafe").name
        self.assertIn(f"](../{new}/docs/stock proof.md)", todo)
        self.assertNotIn(f"](../{shop.name}/docs/", todo)

    def test_links_through_another_spelling_of_the_old_place_are_named(self):
        shop = self.find("shop")
        (shop / "docs").mkdir()
        (shop / "docs" / "stock.md").write_text("# s\nsummary: s\n", encoding="utf-8")
        upper = f"../../{shop.name.upper()}/docs/stock.md"
        if not (shop / "docs" / upper).exists():
            self.skipTest("a file system that reads letters' case apart")
        (shop / "docs" / "upper").symlink_to(upper)
        out = self.renamed()
        self.assertIn("docs/upper", out.split("still naming the old folder")[1])

    def test_a_case_file_linked_relatively_through_the_old_name_is_refused_first(self):
        shop = self.find("shop")
        (shop / "data").mkdir()
        (shop / "JOURNAL.md").rename(shop / "data" / "journal.md")
        (shop / "JOURNAL.md").symlink_to(f"../{shop.name}/data/journal.md")
        before = self.snapshot()
        err = self.refused("case", "rename", NEW, "--by", "owner", YES)
        self.assertEqual(self.snapshot(), before)
        self.assertIn("ln -sfn data/journal.md", err)


class Round7(Rename):  # Codex, acceptance of 72.1, round 7
    def test_a_yes_followed_by_a_question_of_its_own(self):  # r7 passed it; r15: a question anywhere is quoted apart
        self.refused("case", "rename", NEW, "--by", "owner", "Yes, rename it to shop and the cafe. When will the links update?")
        self.ok("case", "rename", NEW, "--by", "owner", "Yes, rename it to shop and the cafe.")
        self.assertTrue(self.find("shop-and-the-cafe").is_dir())

    def test_a_path_through_a_link_folder_keeps_its_file(self):
        shop = self.find("shop")
        shared = Path(self.tmp.name, "shared")
        (shared / "deep").mkdir(parents=True)
        (shared / "source.md").write_text("EXPECTED\n", encoding="utf-8")
        (shop / "docs").mkdir()
        (shop / "docs" / "alias").symlink_to(shared / "deep")
        (shop / "docs" / "source.md").write_text("DIFFERENT\n", encoding="utf-8")
        self.ok("case", "new", "bakery", "--goal", "bread")
        docs = self.find("bakery") / "docs"
        docs.mkdir()
        note = docs / "n.md"
        note.write_text(f"# n\nsummary: n\n\n[src](../../{shop.name}/docs/alias/../source.md)\n", encoding="utf-8")
        self.ok("--case", shop.name, "case", "rename", NEW, "--by", "owner", YES)
        text = note.read_text(encoding="utf-8")
        target = re.search(r"\[src\]\(([^)]+)\)", text).group(1)
        self.assertEqual((docs / target).read_text(encoding="utf-8"), "EXPECTED\n", "the same file as before the move")

    def test_an_absolute_link_through_another_spelling_of_the_path_follows(self):
        shop = self.find("shop")
        self.ok("case", "new", "bakery", "--goal", "bread")
        docs = self.find("bakery") / "docs"
        docs.mkdir()
        spelled = str(shop)  # the path as the temp folder gives it — on macOS /var, really /private/var
        note = docs / "abs.md"
        note.write_text(f"# a\nsummary: a\n\n[shop](<{spelled}/README.md>)\n", encoding="utf-8")
        self.ok("--case", shop.name, "case", "rename", NEW, "--by", "owner", YES)
        new = self.find("shop-and-the-cafe")
        target = re.search(r"\(<([^>]+)>\)", note.read_text(encoding="utf-8")).group(1)
        self.assertTrue(Path(target).exists(), target)
        self.assertEqual(Path(target).resolve(), (new / "README.md").resolve())

    def test_an_el_case_that_now_picks_another_case_says_so(self):
        shop = self.find("shop").name
        self.ok("case", "new", f"archive {shop}", "--goal", "old things")  # its folder ends with the shop's name
        os.environ["EL_CASE"] = shop
        try:
            out = self.ok("--case", shop, "case", "rename", NEW, "--by", "owner", YES)[0]
        finally:
            os.environ.pop("EL_CASE", None)
        self.assertIn("named the old folder — bare commands go to", out)

    def test_links_in_hidden_folders_someday_and_the_project_top_are_named(self):
        shop = self.find("shop")
        (shop / ".cache").mkdir()
        (shop / ".cache" / "abs").symlink_to(shop.resolve() / "README.md")
        sd = Path(self.tmp.name, ".someday")
        sd.mkdir()
        (sd / "shortcut").symlink_to(shop.resolve())
        Path(self.tmp.name, "shop-link").symlink_to(shop.resolve())
        out = self.renamed()
        named = out.split("still naming the old folder")[1]
        for n in (".cache/abs", ".someday/shortcut", "shop-link"):
            self.assertIn(n, named)

    def test_a_legacy_document_with_an_unread_link_form_is_named(self):
        shop = self.find("shop").name
        legacy = self.cases() / "2001-02-03-legacy"
        (legacy / "docs").mkdir(parents=True)
        (legacy / "README.md").write_text("# Legacy\n", encoding="utf-8")
        (legacy / "docs" / "archive.md").write_text(f"# a\n[p](<../../{shop}/docs/stock proof.md>)\n", encoding="utf-8")
        out = self.renamed()
        self.assertIn("2001-02-03-legacy/docs/archive.md", out)


class Round8(Rename):  # Codex, acceptance of 72.1, round 8
    def test_els_own_question_with_a_dot_in_the_old_title_and_a_no(self):
        self.ok("case", "new", "Shop. Phase 1", "--goal", "x")
        err = self.refused("case", "rename", "Cafe")
        question = re.search(r"wait for the answer: (.*)$", err, re.M).group(1)
        self.refused("case", "rename", "Cafe", "--by", "owner", f"{question} — No, keep the current name")
        self.ok("case", "rename", "Cafe", "--by", "owner", "yes, rename it")  # the answer to el's question

    def test_a_path_through_the_folder_twice_follows_whole(self):
        shop = self.find("shop")
        self.ok("case", "new", "bakery", "--goal", "bread")
        docs = self.find("bakery") / "docs"
        docs.mkdir()
        note = docs / "n.md"
        note.write_text(f"# n\nsummary: n\n\n[r](../../{shop.name}/../{shop.name}/README.md)\n", encoding="utf-8")
        self.ok("--case", shop.name, "case", "rename", NEW, "--by", "owner", YES)
        target = re.search(r"\[r\]\(([^)]+)\)", note.read_text(encoding="utf-8")).group(1)
        self.assertTrue((docs / target).exists(), target)

    def test_a_chain_and_a_project_folder_alias_are_named(self):
        shop = self.find("shop")
        (shop / "direct").symlink_to(shop.resolve() / "README.md")
        (shop / "chain").symlink_to("direct")
        tools = Path(self.tmp.name, "tools")
        tools.mkdir()
        (tools / "alias").symlink_to(f"../.cases/{shop.name}")
        out = self.renamed()
        named = out.split("still naming the old folder")[1]
        new = self.find("shop-and-the-cafe").name
        for n in (f"{new}/direct", f"{new}/chain", "tools/alias"):
            self.assertIn(n, named)


class Round9(Rename):  # Codex, acceptance of 72.1, round 9
    def test_an_old_title_with_a_question_mark_does_not_swallow_the_question(self):
        self.ok("case", "new", "Cafe?", "--goal", "x")
        cafe = self.find("cafe")
        self.refused("--case", cafe.name, "case", "rename", "Cafe", "--by", "owner", "Rename to Cafe? — No, keep the current name.")
        self.assertTrue((cafe / "README.md").read_text(encoding="utf-8").startswith("# Cafe?\n"))
        self.ok("--case", cafe.name, "case", "rename", "Cafe", "--by", "owner", "yes, rename it")

    def test_a_link_through_another_spelling_of_the_cases_folder_follows(self):
        shop = self.find("shop")
        self.ok("case", "new", "bakery", "--goal", "bread")
        docs = self.find("bakery") / "docs"
        docs.mkdir()
        note = docs / "n.md"
        note.write_text(f"# n\nsummary: n\n\n[s](../../../.CASES/{shop.name}/README.md)\n", encoding="utf-8")
        if not (docs / f"../../../.CASES/{shop.name}/README.md").exists():
            self.skipTest("a file system that reads letters' case apart")
        self.ok("--case", shop.name, "case", "rename", NEW, "--by", "owner", YES)
        target = re.search(r"\[s\]\(([^)]+)\)", note.read_text(encoding="utf-8")).group(1)
        self.assertTrue((docs / target).exists(), target)

    def test_every_dangling_link_is_named(self):
        shop = self.find("shop")
        for k in range(10):
            Path(self.tmp.name, f"alias-{k:02}").symlink_to(shop.resolve() / "README.md")
        out = self.renamed()
        for k in range(10):
            self.assertIn(f"alias-{k:02}", out)
        self.assertNotIn("… +", out)


class Round10(Rename):  # Codex, acceptance of 72.1, round 10
    def test_a_new_name_with_a_question_mark_and_a_no(self):
        self.refused("case", "rename", "Cafe?", "--by", "owner", "Rename to Cafe? — No, keep the current name.")
        self.assertTrue(self.find("shop").is_dir())

    def test_a_yes_with_a_question_of_its_own_is_quoted_alone(self):  # r15: no question in the answer at all
        err = self.refused("case", "rename", "Cafe", "--by", "owner", "Yes, rename it to Cafe — when will the links update?")
        self.assertIn("holds a question or a no", err)
        self.ok("case", "rename", "Cafe", "--by", "owner", "Yes, rename it to Cafe")
        self.assertTrue(self.find("cafe").is_dir())

    def test_a_fix_whose_target_begins_with_a_dash_runs(self):
        shop = self.find("shop")
        (shop / "-data").mkdir()
        (shop / "TODO.md").rename(shop / "-data" / "TODO.md")
        (shop / "TODO.md").symlink_to((shop / "-data" / "TODO.md").resolve())
        err = self.refused("case", "rename", NEW, "--by", "owner", YES)
        fix = re.search(r"^\s+(ln -sfn .*)$", err, re.M).group(1)
        argv = shlex.split(fix)
        self.assertFalse(argv[2].startswith("-"), argv)
        os.unlink(argv[3])
        os.symlink(argv[2], argv[3])
        self.ok("case", "rename", NEW, "--by", "owner", YES)


class Round11(Rename):  # Codex, acceptance of 72.1, round 11
    def test_the_yes_is_not_the_name(self):
        self.refused("case", "rename", "Yes", "--by", "owner", "Yes")
        self.ok("case", "rename", "Yes", "--by", "owner", "Yes, rename it")

    def test_re_name_is_the_verb(self):
        self.ok("case", "rename", "Cafe", "--by", "owner", "Yes, please re-name it.")

    def test_a_case_file_linked_to_a_recipe_is_not_said_to_be_left(self):
        shop = self.find("shop")
        howto = Path(self.tmp.name, ".howto")
        howto.mkdir()
        (shop / "README.md").rename(howto / "shared.md")
        (shop / "README.md").symlink_to(f"../../.howto/shared.md")
        out = self.ok("case", "rename", "Cafe", "--by", "owner", "Yes, rename it")[0]
        self.assertNotIn(".howto/shared.md", out.split("still naming the old folder")[-1] if "still naming" in out else "")


class Round12(Rename):  # Codex, acceptance of 72.1, round 12
    def test_a_yes_with_an_ellipsis(self):
        self.ok("case", "rename", "Cafe", "--by", "owner", "Yes… rename it.")
        self.ok("case", "rename", "Bistro", "--by", "owner", "Да… переименуй.")

    def test_an_instruction_file_and_a_linked_idea_in_someday_are_named_not_written(self):
        shop = self.find("shop")
        sd = Path(self.tmp.name, ".someday")
        sd.mkdir()
        agents = sd / "AGENTS.md"
        agents.write_text(f"# rules\n[the shop](../.cases/{shop.name}/README.md)\n", encoding="utf-8")
        shared = Path(self.tmp.name, "shared")
        shared.mkdir()
        (shared / "idea.md").write_text(f"# idea\n\nfrom: [{shop.name}](../.cases/{shop.name}/README.md) · L1 · since x\n",
                                        encoding="utf-8")
        (sd / "idea.md").symlink_to("../shared/idea.md")
        before = (agents.read_bytes(), (shared / "idea.md").read_bytes())
        out = self.renamed()
        self.assertEqual((agents.read_bytes(), (shared / "idea.md").read_bytes()), before)
        named = out.split("still naming the old folder")[1]
        self.assertIn(".someday/AGENTS.md", named)
        self.assertIn(".someday/idea.md", named)

    def test_a_dead_markdown_link_inside_the_case_does_not_break_the_rename(self):  # L21
        shop = self.find("shop")
        (shop / "docs").mkdir()
        (shop / "docs" / "stock.md").write_text("# s\nsummary: s\n", encoding="utf-8")
        (shop / "docs" / "shortcut.md").symlink_to((shop / "docs" / "stock.md").resolve())
        out = self.renamed()
        self.assertIn("docs/shortcut.md", out.split("still naming the old folder")[1])
        code, out, err = run()
        self.assertEqual(code, 0, out + err)


class Round13(Rename):  # Codex, acceptance of 72.1, round 13
    def test_a_yes_with_a_full_width_stop(self):
        self.ok("case", "rename", "Cafe", "--by", "owner", "Yes． Rename it.")

    def test_a_someday_that_links_to_a_folder_elsewhere_is_named_not_written(self):
        shop = self.find("shop")
        other = tempfile.TemporaryDirectory()
        self.addCleanup(other.cleanup)
        idea = Path(other.name, "idea.md")
        idea.write_text(f"# idea\n\nfrom: [{shop.name}](../.cases/{shop.name}/README.md) · L1 · since x\n", encoding="utf-8")
        Path(self.tmp.name, ".someday").symlink_to(other.name)
        before = idea.read_bytes()
        out = self.renamed()
        self.assertEqual(idea.read_bytes(), before)
        self.assertIn(".someday/idea.md", out.split("still naming the old folder")[1])

    def test_a_refusal_puts_back_a_hard_linked_document_under_every_name(self):
        shop = self.find("shop")
        self.ok("case", "new", "bakery", "--goal", "bread")
        docs = self.find("bakery") / "docs"
        docs.mkdir()
        a = docs / "a.md"
        a.write_text(f"# a\nsummary: a\n\n[s](../../{shop.name}/README.md)\n", encoding="utf-8")
        shared = Path(self.tmp.name, "shared.md")
        os.link(a, shared)
        before = shared.read_bytes()
        boom = commands.StoreError("the system refused a write", 4)
        with mock.patch.object(commands, "_carry_versions", side_effect=boom):
            code, out, err = run("--case", shop.name, "case", "rename", NEW, "--by", "owner", YES)
        self.assertEqual(code, 4, out + err)
        self.assertEqual(shared.read_bytes(), before, "the other name of the file reads the bytes it had")
        self.assertEqual(a.read_bytes(), before)


class Round14(Rename):  # Codex, acceptance of 72.1, round 14
    def test_re_name_with_a_non_breaking_hyphen(self):
        self.ok("case", "rename", "Cafe", "--by", "owner", "Yes, re‑name it.")
        self.ok("case", "rename", "Bistro", "--by", "owner", "Yes, re－name it.")  # full width (r15)

    def test_a_document_with_another_name_is_named_not_written(self):
        shop = self.find("shop")
        self.ok("case", "new", "bakery", "--goal", "bread")
        docs = self.find("bakery") / "docs"
        docs.mkdir()
        note = docs / "note.md"
        note.write_text(f"# n\nsummary: n\n\n[s](../../{shop.name}/README.md)\n", encoding="utf-8")
        claude = Path(self.tmp.name, "CLAUDE.md")
        os.link(note, claude)
        before = claude.read_bytes()
        out = self.ok("--case", shop.name, "case", "rename", NEW, "--by", "owner", YES)[0]
        self.assertEqual(claude.read_bytes(), before)
        self.assertIn("docs/note.md", out.split("still naming the old folder")[1])

    def test_a_someday_that_links_to_the_recipes_is_named_not_written(self):
        shop = self.find("shop")
        howto = Path(self.tmp.name, ".howto")
        howto.mkdir()
        recipe = howto / "stock.md"
        recipe.write_text(f"when: stock\n\n[s](../.cases/{shop.name}/README.md)\n", encoding="utf-8")
        Path(self.tmp.name, ".someday").symlink_to(".howto")
        before = recipe.read_bytes()
        self.renamed()
        self.assertEqual(recipe.read_bytes(), before)

    def test_a_rollback_puts_back_both_names_of_a_hard_linked_file(self):  # store: kept once, by its inode
        from elephant import store
        a = Path(self.tmp.name, "a.md")
        a.write_text("before\n", encoding="utf-8")
        b = Path(self.tmp.name, "b.md")
        os.link(a, b)
        store.begin()
        store.write_file(a, "after a\n")
        store.write_file(b, "after b\n")
        store.rollback()
        self.assertEqual((a.read_text(encoding="utf-8"), b.read_text(encoding="utf-8")), ("before\n", "before\n"))
        self.assertEqual(a.stat().st_ino, b.stat().st_ino, "still one file under two names")


class Round16(Rename):  # Codex, acceptance of 72.1, round 16
    def test_re_name_with_a_soft_hyphen(self):
        self.ok("case", "rename", "Cafe", "--by", "owner", "Yes, please re\u00adname it.")

    def test_a_case_file_through_a_chain_of_links_is_refused_first(self):
        shop = self.find("shop")
        (shop / "data").mkdir()
        (shop / "TODO.md").rename(shop / "data" / "plan.md")
        (shop / "data" / "alias").symlink_to((shop / "data" / "plan.md").resolve())  # absolute: names the old place
        (shop / "TODO.md").symlink_to("data/alias")
        before = self.snapshot()
        err = self.refused("case", "rename", NEW, "--by", "owner", YES)
        self.assertEqual(self.snapshot(), before)
        self.assertIn("ln -sfn data/plan.md", err)

    def test_instruction_files_in_any_case_and_folder_are_named(self):
        shop = self.find("shop").name
        upper = Path(self.tmp.name, "AGENTS.MD")
        upper.write_text(f"[shop](.cases/{shop}/README.md)\n", encoding="utf-8")
        (Path(self.tmp.name, "src")).mkdir()
        nested = Path(self.tmp.name, "src", "CLAUDE.md")
        nested.write_text(f"[shop](../.cases/{shop}/README.md)\n", encoding="utf-8")
        out = self.renamed()
        named = out.split("still naming the old folder")[1]
        self.assertIn("AGENTS.MD:1", named)
        self.assertIn("src/CLAUDE.md:1", named)

    def test_a_hands_folder_el_cannot_list_is_said(self):
        shop = self.find("shop").name
        old_dir = os.environ["EL_HANDS_DIR"]
        hands = Path(self.tmp.name, "Hands: Team")  # a path with «: » in it is printed whole (r37)
        hands.mkdir()
        os.environ["EL_HANDS_DIR"] = str(hands)
        self.addCleanup(lambda: os.environ.__setitem__("EL_HANDS_DIR", old_dir))
        hands.chmod(0o333)
        try:
            out = self.ok("--case", shop, "case", "rename", NEW, "--by", "owner", YES)[0]
        finally:
            hands.chmod(0o755)
        if os.geteuid() == 0:
            self.skipTest("root lists any folder")
        self.assertIn("hands NOT followed", out)
        self.assertIn("chmod u+rwx", out)
        self.assertIn(shlex.quote(str(hands)), out)


class Round17(Rename):  # Codex, acceptance of 72.1, round 17
    def test_a_case_file_through_a_folder_link_on_its_way_is_refused_first(self):
        shop = self.find("shop")
        (shop / "data").mkdir()
        (shop / "TODO.md").rename(shop / "data" / "plan.md")
        (shop / "alias").symlink_to((shop / "data").resolve())  # absolute: names the old place
        (shop / "TODO.md").symlink_to("alias/plan.md")
        before = self.snapshot()
        err = self.refused("case", "rename", NEW, "--by", "owner", YES)
        self.assertEqual(self.snapshot(), before)
        self.assertIn("ln -sfn data/plan.md", err)

    def test_a_hand_el_may_not_read_is_said(self):
        shop = self.find("shop").name
        os.environ["EL_SESSION"] = "other1204"
        self.ok("case", "use", shop)
        os.environ["EL_SESSION"] = "doer1028"
        hands = [f for f in Path(os.environ["EL_HANDS_DIR"]).iterdir() if f.is_file()
                 and f.read_text(encoding="utf-8").strip() == f".cases/{shop}"]
        for f in hands:
            f.chmod(0o000)
        try:
            out = self.ok("--case", shop, "case", "rename", NEW, "--by", "owner", YES)[0]
        finally:
            for f in hands:
                f.chmod(0o644)
        if os.geteuid() == 0:
            self.skipTest("root reads any file")
        self.assertIn("hand NOT followed", out)
        self.assertIn("chmod u+rw", out)
        self.assertIn("el could not read which it held", out)
        self.assertIn(f"el case use {self.find('shop-and-the-cafe').name}", out)

    def test_an_instruction_file_spelling_the_folder_in_other_letters_is_named(self):
        shop = self.find("shop").name
        (Path(self.tmp.name, "src")).mkdir()
        f = Path(self.tmp.name, "src", "AGENTS.MD")
        f.write_text(f"[shop](../.cases/{shop.upper()}/README.md)\n", encoding="utf-8")
        out = self.renamed()
        self.assertIn("src/AGENTS.MD:1", out)

    def test_an_el_case_made_ambiguous_by_the_new_name_says_why(self):
        self.ok("case", "new", "coffee cafe", "--goal", "coffee")
        coffee = self.find("coffee-cafe").name
        os.environ["EL_CASE"] = "cafe"
        try:
            out = self.ok("--case", self.find("shop").name, "case", "rename", "tea cafe", "--by", "owner",
                          "yes, rename it")[0]
        finally:
            os.environ.pop("EL_CASE", None)
        self.assertIn("picked another case, and the new name now matches it too", out)
        self.assertIn(f"export EL_CASE={coffee}", out)


class Round18(Rename):  # Codex, acceptance of 72.1, round 18
    def test_any_question_mark_and_invisible_marks(self):
        self.refused("case", "rename", "Cafe", "--by", "owner", "Yes﹖ Rename it.")
        self.ok("case", "rename", "Cafe", "--by", "owner", "Yes, please re\u200ename it.")

    def test_a_document_that_is_not_utf8_follows_byte_for_byte(self):  # named and left before 2026-12-18 (76.3 r22)
        shop = self.find("shop").name
        self.ok("case", "new", "bakery", "--goal", "bread")
        docs = self.find("bakery") / "docs"
        docs.mkdir()
        notes = docs / "notes.md"
        notes.write_bytes(f"# n\n[s](../../{shop}/README.md)\n".encode() + b"\xff\n")
        before = notes.read_bytes()
        out = self.ok("--case", shop, "case", "rename", NEW, "--by", "owner", YES)[0]
        self.assertEqual(notes.read_bytes(), before.replace(shop.encode(), self.find("shop-and-the-cafe").name.encode()))
        self.assertNotIn("docs/notes.md", out.partition("still naming the old folder")[2])

    def test_an_instruction_file_in_a_hidden_folder_of_a_case_is_named(self):
        shop = self.find("shop").name
        self.ok("case", "new", "bakery", "--goal", "bread")
        hidden = self.find("bakery") / ".agents"
        hidden.mkdir()
        (hidden / "AGENTS.md").write_text(f"[s](../../{shop}/README.md)\n", encoding="utf-8")
        out = self.ok("--case", shop, "case", "rename", NEW, "--by", "owner", YES)[0]
        self.assertIn(".agents/AGENTS.md", out)


class Round19(Rename):  # Codex, acceptance of 72.1, round 19
    def test_an_idea_and_an_instruction_file_with_bad_bytes_are_named(self):
        shop = self.find("shop").name
        sd = Path(self.tmp.name, ".someday")
        sd.mkdir()
        (sd / "idea.md").write_bytes(f"# i\n\nfrom: [{shop}](../.cases/{shop}/README.md) · L1 · since x\n".encode() + b"\xff\n")
        self.ok("case", "new", "bakery", "--goal", "bread")
        docs = self.find("bakery") / "docs"
        docs.mkdir()
        (docs / "aGeNtS.md").write_bytes(f"[s](../../{shop}/README.md)\n".encode() + b"\xff\n")
        out = self.ok("--case", shop, "case", "rename", NEW, "--by", "owner", YES)[0]
        named = out.split("still naming the old folder")[1]
        raw = (sd / "idea.md").read_bytes()  # an idea follows, its bytes kept (76.3 r22); an instruction file is named only
        self.assertIn(f"](../.cases/{self.find('shop-and-the-cafe').name}/README.md)".encode(), raw)
        self.assertTrue(raw.endswith(b"\xff\n"))
        self.assertIn("docs/aGeNtS.md", named)

    def test_the_fix_for_a_case_file_link_runs_when_the_cases_folder_is_a_link(self):
        storage = Path(self.tmp.name, "storage")
        storage.mkdir()
        Path(self.tmp.name, ".cases").rename(storage / "cases")
        Path(self.tmp.name, ".cases").symlink_to("storage/cases")
        shop = self.find("shop")
        (shop / "docs").mkdir()
        (shop / "TODO.md").rename(shop / "docs" / "plan.md")
        (shop / "TODO.md").symlink_to((shop / "docs" / "plan.md").resolve())
        err = self.refused("case", "rename", NEW, "--by", "owner", YES)
        argv = shlex.split(re.search(r"^\s+(ln -sfn .*)$", err, re.M).group(1))
        os.unlink(argv[3])
        os.symlink(argv[2], argv[3])
        self.assertTrue(Path(argv[3]).exists(), "the fix leaves TODO.md opening")
        self.ok(*shlex.split(re.search(r"recovery: (el .*)$", err, re.M).group(1))[1:])

    def test_sessions_memory_inside_the_case_is_refused_first(self):
        shop = self.find("shop")
        old = os.environ["EL_HANDS_DIR"]
        os.environ["EL_HANDS_DIR"] = str(shop / "hands")
        try:
            before = self.snapshot()
            err = self.refused("case", "rename", NEW, "--by", "owner", YES)
        finally:
            os.environ["EL_HANDS_DIR"] = old
        self.assertIn("sessions' memory inside this case", err)
        self.assertTrue(self.find("shop").is_dir())


class Round20(Rename):  # Codex, acceptance of 72.1, round 20
    def test_a_name_in_another_unicode_form(self):
        self.ok("case", "rename", "Caf\u00e9?", "--by", "owner", "Yes, rename it to Cafe\u0301?")


class Round22(Rename):  # Codex, acceptance of 72.1, round 22
    def test_an_image_inside_a_link_follows_too(self):
        shop = self.find("shop")
        (shop / "docs").mkdir()
        (shop / "docs" / "preview.svg").write_text("<svg/>\n", encoding="utf-8")
        self.ok("case", "new", "bakery", "--goal", "bread")
        docs = self.find("bakery") / "docs"
        docs.mkdir()
        note = docs / "n.md"
        note.write_text(f"# n\nsummary: n\n\n[![Preview](../../{shop.name}/docs/preview.svg)](../../{shop.name}/README.md)\n",
                        encoding="utf-8")
        self.ok("--case", shop.name, "case", "rename", NEW, "--by", "owner", YES)
        new = self.find("shop-and-the-cafe").name
        text = note.read_text(encoding="utf-8")
        self.assertIn(f"[![Preview](../../{new}/docs/preview.svg)](../../{new}/README.md)", text)

    def test_an_image_inside_a_link_to_a_url_or_an_anchor_follows(self):  # r23
        shop = self.find("shop")
        (shop / "docs").mkdir()
        (shop / "docs" / "preview.svg").write_text("<svg/>\n", encoding="utf-8")
        self.ok("case", "new", "bakery", "--goal", "bread")
        docs = self.find("bakery") / "docs"
        docs.mkdir()
        note = docs / "n.md"
        note.write_text(f"# n\nsummary: n\n\n[![P](../../{shop.name}/docs/preview.svg)](https://example.com/gallery)\n"
                        f"[![Q](../../{shop.name}/docs/preview.svg)](#details)\n", encoding="utf-8")
        self.ok("--case", shop.name, "case", "rename", NEW, "--by", "owner", YES)
        new = self.find("shop-and-the-cafe").name
        text = note.read_text(encoding="utf-8")
        self.assertIn(f"[![P](../../{new}/docs/preview.svg)](https://example.com/gallery)", text)
        self.assertIn(f"[![Q](../../{new}/docs/preview.svg)](#details)", text)


class Round24(Rename):  # Codex, acceptance of 72.1, round 24
    def test_a_legacy_readme_with_bad_bytes_does_not_break_the_rename(self):
        shop = self.find("shop").name
        legacy = self.cases() / "2001-02-03-Legacy"
        legacy.mkdir()
        (legacy / "README.md").write_bytes(f"# Legacy\n[shop](../{shop}/README.md)\n".encode() + b"\xff\n")
        out = self.renamed()
        self.assertIn("2001-02-03-Legacy/README.md", out)

    def test_an_el_case_that_picked_no_single_case_and_now_picks_one_is_said(self):
        self.ok("case", "new", "coffee bar shop", "--goal", "coffee")
        self.ok("case", "new", "candy bar shop", "--goal", "sweets")
        coffee = self.find("coffee-bar-shop").name
        os.environ["EL_CASE"] = "bar-shop"  # two cases end so — no single one; after the rename, one
        try:
            out = self.ok("--case", coffee, "case", "rename", "Roastery", "--by", "owner", "yes, rename it")[0]
        finally:
            os.environ.pop("EL_CASE", None)
        self.assertIn("picked no single case before", out)


class Round25(Rename):  # Codex, acceptance of 72.1, round 25
    def test_a_parent_whose_readme_el_cannot_read_does_not_break_the_childs_rename(self):
        self.ok("phase", "open", "1", "Stock", "--goal", "the stock is counted")
        self.ok("spawn", "supplier", "--goal", "a supplier is found")
        shop, child = self.find("shop"), self.find("supplier")
        (shop / "README.md").write_bytes(f"# Shop\n[s]({child.name}/README.md)\n".encode() + b"\xff\n")
        self.ok("--case", child.name, "case", "rename", "Flour Supplier", "--by", "owner", "да, переименуй")
        self.assertTrue(self.find("flour-supplier").is_dir())


class Round26(Rename):  # Codex, acceptance of 72.1, round 26
    def test_a_parent_whose_todo_el_cannot_read_does_not_break_the_childs_rename(self):
        self.ok("phase", "open", "1", "Stock", "--goal", "the stock is counted")
        self.ok("spawn", "supplier", "--goal", "a supplier is found")
        shop, child = self.find("shop"), self.find("supplier")
        (child / "docs").mkdir()
        (child / "docs" / "self.md").write_text(f"# s\nsummary: s\n\n[me](../../{child.name}/README.md)\n", encoding="utf-8")
        with (shop / "TODO.md").open("ab") as fh:
            fh.write(b"\xff\n")
        self.ok("--case", child.name, "case", "rename", "Flour Supplier", "--by", "owner", "да, переименуй")
        self.assertTrue(self.find("flour-supplier").is_dir())


class Round27(Rename):  # Codex, acceptance of 72.1, round 27
    def test_a_link_an_old_el_cut_in_a_journal_follows(self):
        shop = self.find("shop").name
        self.ok("case", "new", "bakery", "--goal", "bread")
        bakery = self.find("bakery")
        target = f"../{shop}/README.md"
        self.ok("log", "DECISION", f"the shop next door\n[x]({target})")  # a body line holds the link
        j = (bakery / "JOURNAL.md").read_text(encoding="utf-8")
        line = f"[x]({target})"
        # the old form: a body line cut hard at BODY_WRAP chars inside the link's target, the tail on the next body line
        # (el before 1.68.0); padded with a long name so the cut falls inside the folder's name
        pad = "n" * (grammar.BODY_WRAP - len("[](../") - len(shop) // 2)
        line = f"[{pad}]({target})"
        head_cut, tail_cut = line[:grammar.BODY_WRAP], line[grammar.BODY_WRAP:]
        broken = j.replace(f"    [x]({target})", f"    {head_cut}\n    {tail_cut}")
        self.assertNotEqual(broken, j)
        self.assertNotIn(shop, broken.replace(f"{head_cut}\n    {tail_cut}", ""), "the folder is spelled only across the cut")
        self.assertIn(shop, grammar.mend_cuts(broken), "the cut is the form el sews back")
        body, _ = stamp.split(broken)
        (bakery / "JOURNAL.md").write_text(stamp.apply(body), encoding="utf-8")
        self.ok("--case", shop, "case", "rename", NEW, "--by", "owner", YES)
        new = self.find("shop-and-the-cafe").name
        self.assertIn(new, grammar.mend_cuts((bakery / "JOURNAL.md").read_text(encoding="utf-8")))

    def test_a_bare_wait_of_another_parent_with_a_child_of_the_same_name_stays(self):
        self.ok("phase", "open", "1", "Stock", "--goal", "the stock is counted")
        self.ok("spawn", "supplier", "--goal", "a supplier is found")
        shop = self.find("shop")
        self.ok("case", "new", "bakery", "--goal", "bread")
        bakery = self.find("bakery")
        self.ok("--case", bakery.name, "phase", "open", "1", "Flour", "--goal", "flour")
        self.ok("--case", bakery.name, "spawn", "supplier", "--goal", "flour supplier found")
        before = (bakery / "TODO.md").read_text(encoding="utf-8")
        child = next(p for p in shop.iterdir() if p.name.endswith("-supplier"))
        self.ok("--case", f".cases/{shop.name}/{child.name}", "case", "rename", "Flour Supplier", "--by", "owner",
                "yes, rename it")
        self.assertEqual((bakery / "TODO.md").read_text(encoding="utf-8"), before)
        code, out, err = run("check", "--all")
        self.assertEqual(code, 0, out + err)

    def test_an_item_after_the_child_waits_for_it_under_its_new_name(self):
        self.ok("phase", "open", "1", "Stock", "--goal", "the stock is counted")
        self.ok("spawn", "supplier", "--goal", "a supplier is found")
        shop = self.find("shop")
        child = self.find("supplier")
        self.ok("--case", shop.name, "todo", "add", "1", "order flour")
        self.ok("--case", shop.name, "todo", "after", "1.1", child.name)
        self.ok("--case", child.name, "case", "rename", "Flour Supplier", "--by", "owner", "yes, rename it")
        new = self.find("flour-supplier").name
        self.assertIn(f"— after: {new}", (shop / "TODO.md").read_text(encoding="utf-8"))
        out = self.ok("--case", shop.name, "order")[0]
        self.assertNotIn("gone", out)

    def test_project_markdown_outside_the_cases_is_named(self):
        shop = self.find("shop").name
        rules = self.cases() / "RULES.md"
        rules.write_text(f"[shop]({shop}/README.md)\n", encoding="utf-8")
        (Path(self.tmp.name, "docs")).mkdir()
        handbook = Path(self.tmp.name, "docs", "handbook.md")
        handbook.write_text(f"[shop](../.cases/{shop}/README.md)\n", encoding="utf-8")
        out = self.renamed()
        named = out.split("still naming the old folder")[1]
        self.assertIn(".cases/RULES.md:1", named)
        self.assertIn("docs/handbook.md:1", named)


class Round28(Rename):  # Codex, acceptance of 72.1, round 28
    def test_a_dated_folder_under_docs_is_a_folder_not_a_case(self):
        shop = self.find("shop").name
        dated = Path(self.tmp.name, "docs", "2026-12-04-release")
        dated.mkdir(parents=True)
        (dated / "notes.md").write_text(f"[shop](../../.cases/{shop}/README.md)\n", encoding="utf-8")
        out = self.renamed()
        self.assertIn("docs/2026-12-04-release/notes.md:1", out)


class Round30(Rename):  # Codex, acceptance of 72.1, round 30
    def test_a_new_name_that_begins_with_no(self):
        self.ok("case", "rename", "No More Delays", "--by", "owner", "Yes — No More Delays.")
        self.ok("case", "rename", "Нет Хаоса", "--by", "owner", "Да — Нет Хаоса.")

    def test_the_new_folder_copied_from_els_question(self):  # r31
        folder = self.find("shop").name[:10] + "-no-more-delays"
        self.ok("case", "rename", "No More Delays", "--by", "owner", f"Yes, rename it to {folder}.")
        self.assertTrue(self.find("no-more-delays").is_dir())


class Round32(Rename):  # Codex, acceptance of 72.1, round 32
    def test_an_old_title_that_is_a_question_or_a_no_does_not_hide_the_answers(self):
        self.ok("case", "new", "Yes?", "--goal", "x")
        self.refused("--case", self.find("yes").name, "case", "rename", "Cafe", "--by", "owner", "Yes? Rename it.")
        self.ok("case", "new", "No", "--goal", "y")
        self.refused("--case", self.find("no").name, "case", "rename", "Bistro", "--by", "owner", "Yes and no about the rename.")
        self.ok("--case", self.find("no").name, "case", "rename", "Bistro", "--by", "owner", "Yes, rename it.")


class Round33(Rename):  # Codex, acceptance of 72.1, round 33
    def test_the_new_folder_with_its_own_date(self):
        folder = self.find("shop").name[:10] + "-bakery"
        self.ok("case", "rename", "2025-01-01 Bakery", "--by", "owner", f"Yes, {folder}.")
        self.assertTrue(self.find("bakery").is_dir())


class ProjectFolderNamedLikeAnAnswer(Rename):  # Codex, 72.1, r33: root mode prints no folder, none is masked
    def test_a_project_folder_named_yes_does_not_hide_the_answers_question(self):
        other = tempfile.TemporaryDirectory()
        self.addCleanup(other.cleanup)
        project = Path(other.name, "Yes?")
        (project / ".cases").mkdir(parents=True)
        os.chdir(project)
        self.ok("case", "new", "--root", "Shop", "--goal", "track work")
        self.refused("--case", "root", "case", "rename", "Bakery", "--by", "owner", "Yes? Rename it.")
        self.ok("--case", "root", "case", "rename", "Bakery", "--by", "owner", "Yes, rename it.")


class Round34(Rename):  # Codex, acceptance of 72.1, round 34
    def test_a_new_name_that_is_the_answer_itself(self):
        self.refused("case", "rename", "Yes?", "--by", "owner", "Yes?")
        self.refused("case", "rename", "No", "--by", "owner", "Yes and no about the rename.")
        self.ok("case", "rename", "No", "--by", "owner", "Yes, rename it.")  # the door such a rename has

    def test_the_slug_of_the_new_name_and_an_en_dash(self):
        self.ok("case", "rename", "No More Delays", "--by", "owner", "Yes, rename it to no-more-delays.")
        self.ok("case", "rename", "Bakery", "--by", "owner", "Yes, re–name it.")


class Round35(Rename):  # Codex, acceptance of 72.1, round 35
    def test_a_one_letter_name_does_not_hide_a_no(self):
        self.refused("case", "rename", "O", "--by", "owner", "Yes and no about the rename.")
        self.ok("case", "rename", "O", "--by", "owner", "Yes, rename it to O.")


class Round39(Rename):  # Codex, acceptance of 72.1, round 39
    def test_a_link_to_a_document_el_rewrote_is_not_said_to_be_left(self):
        shop = self.find("shop").name
        self.ok("case", "new", "bakery", "--goal", "bread")
        docs = self.find("bakery") / "docs"
        docs.mkdir()
        (docs / "note.md").write_text(f"# n\nsummary: n\n\n[Shop](../../{shop}/README.md)\n", encoding="utf-8")
        (docs / "notes-alias.md").symlink_to("note.md")
        out = self.ok("--case", shop, "case", "rename", NEW, "--by", "owner", YES)[0]
        self.assertNotIn("notes-alias.md", out)


class DeadMarkdownLink(Rename):  # L21 (a crash found in the acceptance of batch 71): the entry draws Links over it
    def test_the_entry_reads_a_case_with_a_dead_markdown_link(self):
        (self.find("shop") / "docs").mkdir()
        (self.find("shop") / "docs" / "gone.md").symlink_to("/nonexistent/gone.md")
        code, out, err = run()
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("Traceback", out + err)


class TitleInAnotherScript(Rename):
    def setUp(self):
        super().setUp()
        shutil.rmtree(Path(self.tmp.name, ".cases"))
        self.ok("case", "new", "--root", "案内", "--goal", "the current guide")

    def test_the_owners_yes_with_a_name_that_spells_no_folder(self):  # Codex, 72.1, r9
        self.ok("--case", "root", "case", "rename", "新案内", "--by", "owner", "Yes, rename it to 新案内.")
        self.assertTrue(Path(self.tmp.name, "README.md").read_text(encoding="utf-8").startswith("# 新案内\n"))


class ANestedCaseInSomeday(Rename):
    def test_the_idea_of_a_nested_case_follows_its_parents_rename(self):
        self.ok("phase", "open", "1", "Stock", "--goal", "the stock is counted")
        self.ok("spawn", "supplier", "--goal", "a supplier is found")
        child = self.find("supplier")
        shop = self.find("shop")
        sd = Path(self.tmp.name, ".someday")
        sd.mkdir()
        idea = sd / "find-a-second-supplier.md"
        idea.write_text(f"# find a second supplier\n\nfrom: [{shop.name}/{child.name}](../.cases/{shop.name}/{child.name}/README.md)"
                        f" · L1 · since 2026-12-01 · carried 2026-12-02\n", encoding="utf-8")
        self.ok("case", "use", shop.name)
        self.renamed()
        new = self.find("shop-and-the-cafe").name
        self.assertIn(f"from: [{new}/{child.name}](../.cases/{new}/{child.name}/README.md) · L1", idea.read_text(encoding="utf-8"))


class EnvCase(Rename):
    def test_an_el_case_naming_the_old_folder_is_said(self):
        old = self.find("shop").name
        os.environ["EL_CASE"] = old
        try:
            out = self.renamed()
        finally:
            os.environ.pop("EL_CASE", None)
        self.assertIn(f"EL_CASE={old} is set in this shell", out)


class RootMode(Rename):
    def setUp(self):
        super().setUp()
        shutil.rmtree(Path(self.tmp.name, ".cases"))  # a project of its own: the project folder is the top case
        self.ok("case", "new", "--root", "my app", "--goal", "the app ships")

    def proj(self) -> Path:
        return Path(self.tmp.name)

    def test_the_project_case_takes_the_title_only(self):
        out = self.ok("--case", "root", "case", "rename", "my app and its site", "--by", "owner", "yes — my app and its site")[0]
        self.assertIn("the project case is the project's folder: its title only", out)
        self.assertTrue((self.proj() / "README.md").read_text(encoding="utf-8").startswith("# my app and its site\n"))
        self.assertTrue((self.proj() / "TODO.md").read_text(encoding="utf-8").startswith("# TODO — my app and its site\n"))
        self.assertTrue(self.proj().is_dir())

    def test_a_case_under_the_project_case_moves_its_line(self):
        self.ok("--case", "root", "phase", "open", "1", "Site", "--goal", "the site is up")
        self.ok("--case", "root", "spawn", "landing page", "--goal", "the landing page is live")
        child = next((self.proj() / ".cases").glob("*-landing-page"))
        self.ok("--case", child.name, "case", "rename", "landing and pricing", "--by", "owner", "yes, call it landing and pricing")
        new = next((self.proj() / ".cases").glob("*-landing-and-pricing"))
        readme = (self.proj() / "README.md").read_text(encoding="utf-8")
        todo = (self.proj() / "TODO.md").read_text(encoding="utf-8")
        self.assertIn(f"[{new.name}](.cases/{new.name}/README.md)", readme)
        self.assertIn(f"  - waits: [{new.name}](.cases/{new.name}/README.md)", todo)
        self.assertIn(f"- parent: [{self.proj().name}](../../README.md)", (new / "README.md").read_text(encoding="utf-8"))
        code, out, err = run("check", "--all")
        self.assertEqual(code, 0, out + err)

    def test_a_versioned_proof_of_the_project_case_stays_fresh(self):  # Codex, 72.1, round 2: «changed since done»
        self.ok("--case", "root", "phase", "open", "1", "Site", "--goal", "the site is up")
        self.ok("--case", "root", "spawn", "landing page", "--goal", "the landing page is live")
        child = next((self.proj() / ".cases").glob("*-landing-page"))
        (self.proj() / "docs").mkdir()
        doc = self.proj() / "docs" / "landing.md"
        doc.write_text(f"# Landing\nsummary: the landing page\n\n[landing](../.cases/{child.name}/README.md)\n", encoding="utf-8")
        self.ok("--case", "root", "todo", "add", "1", "write the landing note")
        self.ok("--case", "root", "todo", "done", "1.1", "file:docs/landing.md", "written")
        self.ok("--case", child.name, "case", "rename", "landing and pricing", "--by", "owner", "yes, call it landing and pricing")
        out = self.ok("--case", "root")[0]
        self.assertNotIn("changed since done", out)

    def test_the_agents_instruction_file_is_named_not_written(self):  # Codex, 72.1, r10
        self.ok("--case", "root", "phase", "open", "1", "Site", "--goal", "the site is up")
        self.ok("--case", "root", "spawn", "landing page", "--goal", "the landing page is live")
        child = next((self.proj() / ".cases").glob("*-landing-page"))
        claude = self.proj() / "CLAUDE.md"
        claude.write_text(f"# rules\n\n[landing](.cases/{child.name}/README.md)\n", encoding="utf-8")
        before = claude.read_bytes()
        out = self.ok("--case", child.name, "case", "rename", "landing and pricing", "--by", "owner", "yes, rename it")[0]
        self.assertEqual(claude.read_bytes(), before)
        self.assertIn("CLAUDE.md:3", out)

    def test_an_instruction_file_in_a_folder_is_named_not_written(self):  # Codex, 72.1, r11
        self.ok("--case", "root", "phase", "open", "1", "Site", "--goal", "the site is up")
        self.ok("--case", "root", "spawn", "landing page", "--goal", "the landing page is live")
        child = next((self.proj() / ".cases").glob("*-landing-page"))
        (self.proj() / "docs").mkdir()
        agents = self.proj() / "docs" / "AGENTS.md"
        agents.write_text(f"# rules\n\n[landing](../.cases/{child.name}/README.md)\n", encoding="utf-8")
        before = agents.read_bytes()
        out = self.ok("--case", child.name, "case", "rename", "landing and pricing", "--by", "owner", "yes, rename it")[0]
        self.assertEqual(agents.read_bytes(), before)
        self.assertIn("docs/AGENTS.md", out)

    def test_an_instruction_file_in_lower_case_is_named_not_written(self):  # Codex, 72.1, r15
        self.ok("--case", "root", "phase", "open", "1", "Site", "--goal", "the site is up")
        self.ok("--case", "root", "spawn", "landing page", "--goal", "the landing page is live")
        child = next((self.proj() / ".cases").glob("*-landing-page"))
        (self.proj() / "docs").mkdir()
        lower = self.proj() / "docs" / "claude.md"
        lower.write_text(f"# rules\n\n[landing](../.cases/{child.name}/README.md)\n", encoding="utf-8")
        before = lower.read_bytes()
        self.ok("--case", child.name, "case", "rename", "landing and pricing", "--by", "owner", "yes, rename it")
        self.assertEqual(lower.read_bytes(), before)

    def test_a_phase_file_of_the_project_case_follows(self):  # Codex, 72.1, r18: el's own file, written
        self.ok("--case", "root", "phase", "open", "1", "Orders", "--goal", "orders flow")
        self.ok("--case", "root", "spawn", "supplier", "--goal", "a supplier is found")
        child = next((self.proj() / ".cases").glob("*-supplier"))
        pf = next((self.proj() / "phases").glob("1-*.md"))
        pf.write_text(pf.read_text(encoding="utf-8") + f"\n[supplier](../.cases/{child.name}/README.md)\n", encoding="utf-8")
        self.ok("--case", child.name, "case", "rename", "flour supplier", "--by", "owner", "yes, rename it")
        new = next((self.proj() / ".cases").glob("*-flour-supplier"))
        self.assertIn(f"(../.cases/{new.name}/README.md)", pf.read_text(encoding="utf-8"))

    def test_a_source_folders_readme_is_the_projects(self):  # Codex, 72.1, r12: src/ is not the case's content
        self.ok("--case", "root", "phase", "open", "1", "Site", "--goal", "the site is up")
        self.ok("--case", "root", "spawn", "landing page", "--goal", "the landing page is live")
        child = next((self.proj() / ".cases").glob("*-landing-page"))
        (self.proj() / "src").mkdir()
        readme = self.proj() / "src" / "README.md"
        readme.write_text(f"# src\n[landing](../.cases/{child.name}/README.md)\n", encoding="utf-8")
        before = readme.read_bytes()
        out = self.ok("--case", child.name, "case", "rename", "landing and pricing", "--by", "owner", "yes, rename it")[0]
        self.assertEqual(readme.read_bytes(), before)
        self.assertIn("src/README.md", out)

    def test_a_closed_project_case_with_a_space_prints_a_door_that_runs(self):  # Codex, 72.1, r12
        other = tempfile.TemporaryDirectory()
        self.addCleanup(other.cleanup)
        spaced = Path(other.name, "shop project")
        (spaced / ".cases").mkdir(parents=True)
        os.chdir(spaced)
        self.ok("case", "new", "--root", "--goal", "the shop ships")
        self.ok("--case", "root", "done", "the shop shipped")
        err = run("--case", "root", "case", "rename", "shop two", "--by", "owner", "yes, rename it")[2]
        door = re.search(r"(el --case=.+? case reopen \"why it goes on\")", err).group(1)
        self.ok(*shlex.split(door)[1:])

    def test_a_link_to_itself_among_the_project_documents(self):  # Codex, 72.1, r21: RuntimeError on Python 3.9
        self.ok("case", "new", "shop", "--goal", "x")
        (self.proj() / "docs").mkdir()
        os.symlink("cycle.md", self.proj() / "docs" / "cycle.md")
        shop = next((self.proj() / ".cases").glob("*-shop"))
        self.ok("--case", shop.name, "case", "rename", "Bakery", "--by", "owner", "Yes, rename it")
        self.assertTrue(next((self.proj() / ".cases").glob("*-bakery")).is_dir())

    def test_a_document_of_the_project_case_follows(self):  # Codex, 72.1: docs/landing.md kept the old link
        self.ok("--case", "root", "phase", "open", "1", "Site", "--goal", "the site is up")
        self.ok("--case", "root", "spawn", "landing page", "--goal", "the landing page is live")
        child = next((self.proj() / ".cases").glob("*-landing-page"))
        (self.proj() / "docs").mkdir()
        doc = self.proj() / "docs" / "landing.md"
        doc.write_text(f"# Landing\nsummary: the landing page\n\n[landing](../.cases/{child.name}/README.md)\n", encoding="utf-8")
        self.ok("--case", child.name, "case", "rename", "landing and pricing", "--by", "owner", "yes, call it landing and pricing")
        new = next((self.proj() / ".cases").glob("*-landing-and-pricing"))
        self.assertIn(f"(../.cases/{new.name}/README.md)", doc.read_text(encoding="utf-8"))
