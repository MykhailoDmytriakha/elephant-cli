"""Two reports from another machine (2026-12-18, el 1.95.0 · 2026-12-21, el 1.96.0).

1. `el case list` ended in an import traceback — order.py asked grammar.py for a name it did not have — and the agent read it
   as «el does not support this Python». The same error comes from a clone whose files are of two versions. el broke before
   its first line, so its own crash refusal (1.94.0) could not speak: the entry point says it now.
2. At a phase close el printed `el todo expect N.M` for a done item, the agent ran it, and the item's other promises were
   gone: the output showed only `was:`. Where the line had no room el printed «… [slot] …», which run as printed keeps one
   promise of three. The door is the item's whole line or none, and a done item that promises less is told so, with its old line.
"""
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from elephant import grammar
from tests.test_commands import run
from tests.test_near_promise_and_walls_1012 import Base

ROOT = Path(__file__).resolve().parent.parent


class AClonePartlyUpdated(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.clone = Path(self.tmp.name) / "it's a clone"
        shutil.copytree(ROOT / "elephant", self.clone / "elephant", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copytree(ROOT / "bin", self.clone / "bin")
        shutil.copy(ROOT / "elephant.py", self.clone / "elephant.py")

    def tearDown(self):
        self.tmp.cleanup()

    def start(self, *cmd):
        env = {**os.environ, "EL_SESSION": "clone1221", "EL_HANDS_DIR": str(Path(self.tmp.name) / "hands")}
        return subprocess.run([*cmd, "help", "start"], cwd=self.tmp.name, env=env, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=60)

    def test_files_of_two_versions_are_said_not_traced(self):
        old = self.clone / "elephant" / "grammar.py"
        text = old.read_text(encoding="utf-8")
        self.assertIn("\nLINK_NAME = ", text)
        old.write_text(re.sub(r"(?m)^LINK_NAME = .*$", "", text), encoding="utf-8")
        for cmd in ([str(self.clone / "bin" / "el")], [sys.executable, str(self.clone / "elephant.py")]):
            r = self.start(*cmd)
            self.assertEqual(r.returncode, 1, r.stderr)
            self.assertNotIn("Traceback", r.stderr)
            self.assertIn("el: ERROR [exit 1] el cannot start", r.stderr)
            self.assertIn("LINK_NAME", r.stderr)
            self.assertRegex(r.stderr, r"\((order|commands)\.py:\d+\)")
            self.assertIn("(el runs on 3.9 and newer)", r.stderr)
            door = re.search(r"(git -C .+ status), then (git -C .+ pull)", r.stderr)
            for d in door.groups():
                self.assertEqual(Path(shlex.split(d)[2]).resolve(), self.clone.resolve(), "the printed path runs as printed")

    def test_a_file_cut_short_is_said_too(self):
        (self.clone / "elephant" / "store.py").write_text("def half(", encoding="utf-8")
        r = self.start(sys.executable, str(self.clone / "elephant.py"))
        self.assertEqual((r.returncode, "Traceback" in r.stderr), (1, False), r.stderr)
        self.assertIn("SyntaxError", r.stderr)

    def test_a_whole_clone_starts(self):
        r = self.start(str(self.clone / "bin" / "el"))
        self.assertEqual((r.returncode, r.stderr), (0, ""))


class TheDoorKeepsTheOtherPromises(Base):
    GOAL = "[file: DEV logs of the override call, saved from the gateway]"
    HELD = "[file: raw/dev-override-trace.txt] [owner]"

    def done_item(self, words):
        run("phase", "open", "1", "Override", "--goal", f"the override works on DEV {self.GOAL}")
        (self.case / "raw").mkdir()
        (self.case / "raw" / "dev-override-trace.txt").write_text("trace\n", encoding="utf-8")
        code, _, err = run("todo", "add", "1", "trace the override", "--expect", f"{words} {self.HELD}".strip())
        self.assertEqual(code, 0, err)
        code, _, err = run("todo", "done", "1.1", "file:raw/dev-override-trace.txt", "the override is in the trace")
        self.assertEqual(code, 0, err)
        run("todo", "done", "1.1", "owner", "--words", "yes, that is it", "the owner saw the trace")

    def close(self):
        code, _, err = run("phase", "close", "1", "done", "--reflect", "r", "--align", "a")
        self.assertEqual(code, 4)
        self.assertIn("1.1 expects [file: raw/dev-override-trace.txt]: one promise in other words?", err)
        return err

    def test_with_room_the_whole_line_is_printed(self):
        self.done_item("seen in the trace")
        args = shlex.split(re.search(r"el (todo expect 1\.1 '[^']*')", self.close()).group(1))
        self.assertEqual(args[3], f"seen in the trace {self.GOAL} [owner]")
        code, out, err = run(*args)
        self.assertEqual(code, 0, err)
        self.assertNotIn("not meant?", out, "el does not complain about the line it printed")

    def test_without_room_no_line_is_printed(self):
        words = "the trace shows the override applied to the second request, whole, with its answer beside it"
        self.assertLessEqual(grammar.visible_len(f"{words} {self.HELD}"), grammar.POCKET_CHARS)
        self.assertGreater(grammar.visible_len(f"{words} {self.GOAL} [owner]"), grammar.POCKET_CHARS)
        self.done_item(words)
        err = self.close()
        self.assertNotIn("el todo expect 1.1", err, "«… [slot] …» run as printed wiped the item's words and its other promises")
        self.assertIn("its expect has no room for them: the goal in the item's words: the goal line in phases/1-override.md", err)

    def told(self, line, gone):
        """`expect` with fewer promises: what is gone is named, and the printed door puts the old line back to the letter."""
        before = (self.case / "TODO.md").read_text(encoding="utf-8")
        code, out, err = run("todo", "expect", "1.1", line)
        self.assertEqual(code, 0, err)
        self.assertIn(f"not in the new line: {gone}; expect replaces the whole line", out)
        code, out, err = run(*shlex.split(re.search(r"not meant\? el (todo expect 1\.1 .+) puts it back", out).group(1)))
        self.assertEqual(code, 0, err)
        self.assertNotIn("not meant?", out)
        strip = lambda t: re.sub(r"(?m)^<!-- stamp:.*$|^stamp:.*$", "", t)
        self.assertEqual(strip((self.case / "TODO.md").read_text(encoding="utf-8")), strip(before))

    def test_a_done_item_that_loses_promises_is_told_and_the_door_restores_them(self):
        self.done_item("seen in the trace")
        self.told("[file: DEV logs]", self.HELD)  # the report's own command: one promise given, two gone
        self.told("[owner]", "[file: raw/dev-override-trace.txt]")

    def test_a_fork_comes_back_as_a_fork_and_a_promise_said_twice_counts_twice(self):
        self.HELD = "[file: raw/dev-override-trace.txt] | [run: the call answers] [owner]"
        self.done_item("")
        self.told("[file: raw/dev-override-trace.txt] [owner]", "[run: the call answers]")
        run("todo", "expect", "1.1", "[run: smoke] [run: smoke] [owner] [ref: x]")
        self.told("[run: smoke] [owner] [ref: x]", "[run: smoke]")

    def test_an_open_item_is_still_a_plan(self):
        run("phase", "open", "1", "Override", "--goal", "x")
        run("todo", "add", "1", "trace the override", "--expect", self.HELD)
        self.assertNotIn("not meant?", run("todo", "expect", "1.1", "[file: DEV logs]")[1])


if __name__ == "__main__":
    unittest.main()
