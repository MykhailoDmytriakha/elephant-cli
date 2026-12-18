"""Order — what keeps a case tidy by itself (rules F14, F15, S5, P12 of .cases/RULES.md).

The three files are held by their grammars; the layer below them (docs/, research/, …) is where
water used to settle: a new file is cheap, merging two is never done. This module makes that layer
visible from the top:
- every .md file in a content folder carries `summary: <one line>` near its top (F14) — the file
  describes itself, README Links is rendered from those lines and never rots;
- two files that share their TEXT are named aloud (F15): verbatim phrasing, not vocabulary — two
  documents about one subject always share the words, only a copy shares the sentences;
- a file over its budget is named aloud (F15) — split by summary or trim; a folder total is not
  (a byte count cannot tell deliverables from water);
- README State carries `as of: <journal entry>`: RESULT/PHASE events after it mean the "now" is
  behind the history (S5).
Nothing here refuses a write: the lower layer is written by the agent directly, so the tool can
only show what is out of order, with the command that fixes it — on every entry (P12).
"""
import math
import os
import posixpath
import contextlib
import re
import shlex
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from . import grammar, store

SUMMARY_RE = re.compile(r"^summary: (.+)$")
SUMMARY_SCAN_LINES = 5
# measured 2026-10-14 on 533 live case files: over 120 — 14 %, over 150 — 9 %, median 101, p90 140 (the owner's word the same
# day: «and the limit by the measure, and the freeze») — 120 asked a seventh of good one-liners to be rewritten
SUMMARY_CHARS = 150
FILE_WARN_BYTES = 24 * 1024
COUNTED_AFTER = 3  # more lines of one kind than this: one line with the count — what grows keeps a form that holds (2026-10-28)
# F15 duplicate = verbatim overlap: word 3-grams (shingles) of the smaller file found in the other.
# Measured 2026-09-03 on a live case (8 documents in one folder): the pair the 0.10 word-set metric
# flagged at 0.46 — a document drawn from another, kept apart on purpose — shares 0.34 of its
# phrasing; every other pair ≤ 0.11; a copy scores 0.8+. 0.50 sits between with margin.
SHINGLE_WORDS = 3
DUP_SHARE = 0.50
DUP_MIN_SHINGLES = 30  # a file of ~30 words is too short to call anything a copy of it
TOKEN_RE = re.compile(r"[a-zа-яё0-9]+", re.I)
# legacy/ = byte-for-byte archive, never nagged; archive/ = the parking Order itself offers («park it: el mv <file>
# archive/»), so nothing in it is nagged either — summary, copies, the folder's description (feedback 2026-11-29: four
# files parked by that advice came back as three new Order lines; only F21 knew archive/ was parking)
SKIP_DIRS = {"phases", "node_modules", "scripts", "legacy", "archive"}
PARKED_DIRS = {"archive", "legacy"}
DEPENDENCY_DIRS = store.DEPENDENCY_DIRS  # one list: what the walk and the map never enter
# L4 kinds — in root mode only these (plus folders already listed in Links) are content folders,
# because the project folder also holds source code, build output and whatever else.
KNOWN_KINDS = {"docs", "research", "logs", "meetings", "jira", "data", "inbox", "notes", "forms",
               "briefing", "print", "reports", "letters", "evidence", "correspondence"}
POINTER_RE = re.compile(rf"\[{grammar.LINK_NAME}\]\(({grammar.LINK_DEST})\)|`([^`]+)`|(?<![\w/])((?:[\w.-]+/)+[\w.-]*)")
# A folder line as el draws it — `- docs/`, `- docs/notes/ — what is here` — with any name a folder may have. The word
# class above knows no `(`, `[` or space, so `- artifacts/app/(pages)/` was read as the agent's line, kept, and drawn again
# under it: every README write added the tree once more (found measuring a live case, 2026-10-28: 985 copies, a 7 MB README).
_FOLDER_REST = r"(?:\s*[—–]\s*(?P<desc>.*)|\s+-\s+(?P<desc2>.*))?$"
_FOLDER_PATH = r"(?:(?! [—–] )[^`])*?"
FOLDER_FORMS = (re.compile(r"^- `(?P<path>[^`]+?)/`" + _FOLDER_REST),
                re.compile(r"^- \[(?P<path>[^\]]+?)/\]\([^)]*\)" + _FOLDER_REST),
                re.compile(r"^- (?P<path>[^\s`\[]" + _FOLDER_PATH + r")/" + _FOLDER_REST))


def folder_line(line: str) -> Optional[Tuple[str, str]]:
    """(the folder's path from the case, its description) for a top-level folder line of Links, or None."""
    for rx in FOLDER_FORMS:
        m = rx.match(line)
        if m:
            return m.group("path"), (m.group("desc") or m.group("desc2") or "").strip()
    return None
STATE_ANCHOR_RE = re.compile(r"^- as of: (\d{4}-\d{2}-\d{2}) (\d{2}:\d{2})(?: · (p\d+(?:\.\d+)?))?(?: \((\d+) events?\))?\s*$", re.M)
# What el wrote into Links before 1.49.0 for a folder without a description and a file without `summary:` — an instruction
# to the agent inside the owner's page (the cold reader, 2026-10-08: six of sixteen readers took it for an unfinished
# template). Read back as «no description» so an old README re-renders clean; Order alone names the gap now.
PLACEHOLDER_FOLDER = "(describe this folder:"
PLACEHOLDER_FILE = "summary: missing"
LINK_RE = re.compile(rf"(\]\()({grammar.LINK_DEST})(\))")  # a markdown link target — grammar.LINK_DEST, every form
# A reference definition, `[label]: path` on a line of its own (CommonMark): the target of every `[text][label]` — read and
# rewritten as a link is (L23, 2026-12-17: 182 such lines in live cases, read by no door; their files moved, nothing said)
REFDEF_RE = re.compile(rf"(?m)^(\ufeff?[ \t]*\[(?:[^\[\]\n\\]|\\.)+\]:[ \t]*)({grammar.LINK_ANGLE}(?:{grammar.LINK_TITLE})?"
                       rf"|\S+(?:{grammar.LINK_TITLE})?)([ \t]*\r?)$")  # a CRLF line too: a door that keeps the
# file's bytes reads `\r` before the end (Codex, acceptance of 76, round 3 — Order read the file with its line ends made one)
# fenced blocks and inline code: examples, not links — a code span as CommonMark reads it, a run of backticks closed by a
# run as long (Codex, acceptance of 1.89.0: ``a `b` [x](never.md)`` read as a link to check and to rewrite)
# — a fence of three or more backticks or tildes closes with a run of the same as long or longer, at a line start; an
# inline span may run over a line break, not over a blank line
# (a backtick later on the opening line makes it no fence — CommonMark; Codex, 76.5 r12)
# (a fence left open runs to the end, as CommonMark reads it; an escaped backtick opens nothing — Codex, round 3)
CODE_RE = re.compile(r"^[ ]{0,3}(?:>[ ]?)*(?P<f>`{3,})[^`\n]*(?:\n(?:.*?\n)??[ ]{0,3}(?:>[ ]?)*(?P=f)`*[ \t]*\r?$|(?:\n.*)?\Z)"
                     r"|^[ ]{0,3}(?:>[ ]?)*(?P<g>~{3,})[^\n]*(?:\n(?:.*?\n)??[ ]{0,3}(?:>[ ]?)*(?P=g)~*[ \t]*\r?$|.*\Z)"  # a
                     # backtick or a tilde fence, in a blockquote too (Codex, rounds 4–5)
                     r"|(?<![`\\])(?P<t>`+)(?!`)(?:(?!\n[ \t]*\r?\n).)+?(?<!`)(?P=t)(?!`)", re.S | re.M)
_SCHEME_RE = re.compile(r"^[a-z][a-z0-9+.-]*:")  # read here and nowhere else: link_parts is the one owner of the rule
_LINE_TAIL_RE = re.compile(r"^(?P<path>.+?)(?P<tail>:\d+(?:[-:]\d+)?)$")  # file.py:514 · :12-30 · :12:4


@dataclass
class Target:
    """A link target that points at a file: the path as written, the tail that is not part of the file's name — a
    fragment `#x`, a line `:514`, a range `:12-30` — and the CommonMark form `<path>`. `with_path` rebuilds the target
    around another path, the tail and the form kept: a moved file keeps the line its link cites."""
    path: str
    tail: str = ""
    angle: bool = False
    title: str = ""  # ` "caption"` after the path — CommonMark's title, kept as written
    quoted: bool = False  # `Meeting%20Notes.md`: the path is the file's name, the link keeps its percent signs

    def with_path(self, new: str, definition: bool = False, base: Optional[Path] = None,
                  there: Optional[Callable[[Path], bool]] = None) -> str:
        """The target around another path, in the form the one reader reads back: the form is written, read and compared,
        never guessed from a list of bad ones (Codex, acceptance of 76, rounds 6 and 11: each listed form had a neighbour —
        `Meeting (draft)`, then `Report(draft.pdf "Archived"`). As it was written first; else CommonMark's `<…>`. With
        `base`, the folder the link lives in, it is read beside the files that lie there too: `Final.md (Published)` next to
        a file called so names that file, `<Final.md> (Published)` does not (Codex, 76.3 r27)."""
        if new.startswith("#") or _SCHEME_RE.match(new):  # `#42.pdf` reads as an anchor, `a:b.pdf` as an address: `./` before
            new = f"./{new}"  # it says a file (Codex, 76.3 r21: `mv` wrote a link its next call could not read)
        bare = f"{new}{self.tail}"
        plain, angle = f"{bare}{self.title}", f"<{bare}>{self.title}"
        forms = [angle, plain] if self.angle or (self.title and re.search(r"\s", bare)) else [plain, angle]
        forms.append("<" + re.sub(r"([<>\\])", r"\\\1", bare) + f">{self.title}")
        reads = [f for f in forms if _form_reads(f, bare, self.title, definition)]
        if self.quoted:
            coded = re.sub(r"[\s%()<>\"'`\\\[\]#?]", lambda m: urllib.parse.quote(m.group(0), safe=""), new) + self.tail
            form = f"<{coded}>{self.title}" if self.angle else f"{coded}{self.title}"
            reads = ([form] if _form_reads(form, coded, self.title, definition) else []) + reads
        if base is not None:
            for f in reads:
                t = link_parts(f, base, there)
                if t is not None and (t.path, t.tail, t.title) == (new, self.tail, self.title):
                    return f
        return reads[0] if reads else forms[0]


def _form_reads(form: str, bare: str, title: str, definition: bool = False) -> bool:
    """`form` as a link's target, or as a definition's, is one link to every door and names `bare` with this title."""
    m = REFDEF_RE.fullmatch(f"[x]: {form}") if definition else LINK_RE.fullmatch(f"]({form})")
    d = _dest(form) if m and m.group(2) == form else None
    return d is not None and d[0] == bare and d[2] == title


_ANGLE_RE = re.compile(rf"({grammar.LINK_ANGLE})({grammar.LINK_TITLE})?")
_TITLE_END_RE = re.compile(rf"(?P<dest>.*?)(?P<title>{grammar.LINK_TITLE})")
_FILE_LOOK_RE = re.compile(r"/|\.[A-Za-z0-9]{1,8}$")  # a folder in it, or an extension at its end


def _unescaped(path: str) -> str:
    """A destination's path as the file is called: a backslash before punctuation is Markdown's, not the name's."""
    return re.sub(r"\\([!-/:-@\[-`{-~])", r"\1", path)


def _dest(target: str, base: Optional[Path] = None, there: Optional[Callable[[Path], bool]] = None) -> Optional[Tuple[str, bool, str]]:
    """(the path with its tail, whether it was written `<…>`, the title after it) of a destination as grammar.LINK_DEST
    matched it — or None for words: a space outside `<…>` names a file only where the target looks like one, a folder in
    it or an extension (`[note](see below)` is no link in CommonMark and none here; el's own `[a b.md](ev/a b.md)` is).
    A name that only ends like a title (`report (1)`) is the file when it exists whole (`base` given)."""
    there = there or _exists
    m = _ANGLE_RE.fullmatch(target)
    if m:
        return _unescaped(m.group(1)[1:-1]), True, m.group(2) or ""
    m = _TITLE_END_RE.fullmatch(target)
    if m and m.group("dest"):
        dest, title = m.group("dest"), m.group("title")
        if base is not None and "://" not in target:  # the disk knows a name from a caption: `Release Notes (Published)`
            if there(base / _unescaped(target)) or there(base / target):
                return _unescaped(target), False, ""
            if any(n and there(base / x) for n, _ in _hash_cuts(_unescaped(dest)) for x in (n, _no_line(n))):
                return _unescaped(dest), False, title
        # after a spaced name (`Meeting Notes.pdf "Archive"`, el's own form with a title) quotes are a title wherever the name
        # looks like a file; parentheses only after an extension — `docs/My Report (1)` is one name (Codex, 76.3 r22, r24)
        if not re.search(r"\s", dest) or (_looks_like_file(dest) if title.lstrip()[0] in "\"'" else _has_extension(dest)):
            return _unescaped(dest), False, title
    if re.search(r"\s", target) and not _looks_like_file(target.rstrip()):
        return None
    return _unescaped(target), False, ""


_EXTENSION_RE = re.compile(r"\.[A-Za-z0-9]{1,8}$")
_KIND_RE = re.compile(r"\.(?:[A-Za-z]|\d[A-Za-z])[A-Za-z0-9]{0,7}$")  # an extension that says a kind: `.md`, `.7z` — not the `.2` of `#v1.2`


def _hash_cuts(path: str) -> List[Tuple[str, str]]:
    """(name, anchor) for every `#` a target may be cut at, the shortest name first, the target whole last: a `#` is the
    name's own in `Meeting #1.md` and an anchor's in `Meeting #1.md#agenda` (Codex, 76.3, rounds 24–25)."""
    return [(path[:m.start()], path[m.start():]) for m in re.finditer("#", path)] + [(path, "")]


def _no_line(path: str) -> str:
    m = _LINE_TAIL_RE.match(path)
    return m.group("path") if m else path


def _has_extension(path: str) -> bool:
    """Some reading of `path` — cut at an anchor, at a cited line, or whole — ends as a file does."""
    return any(_EXTENSION_RE.search(_no_line(name)) for name, _ in _hash_cuts(path))


def _looks_like_file(path: str) -> bool:
    return bool(_FILE_LOOK_RE.search(path)) or _has_extension(path)


def link_parts(target: str, base: Optional[Path] = None, there: Optional[Callable[[Path], bool]] = None) -> Optional[Target]:
    """What a link target points at — the one reader of link targets for every door that reads or rewrites them (Order's
    broken links, F21, the links between two documents, mv, relink, the rebase of a summary, README's own links). None
    for what is not a file of the case: a URL or a scheme (`https:`, `mailto:`, `tel:123`), an anchor in the same file.

    A line cited after the path — `file.py:514`, the form Claude Code writes, beside `#L514` — is the file plus a tail
    (feedback 2026-11-29: Order called 17 of 17 such links broken while every file existed; on disk 297 live links of
    these forms read broken, and `el mv` left `file.py:12` pointing at nothing). `notes.md:4` is that form too, not a
    scheme: before 2026-11-30 it read as one, and a dead link of it was never named. A name that exists whole as written
    wins over the cut (`base` given) — on disk none of 330 such links named a file whose own name ends in `:N`; the order
    is kept anyway. `<path>` is CommonMark's form of a destination: the brackets are not part of the name; a title after
    the path is not part of it either (`_dest`). What lies on disk decides between the readings; `there` answers for the
    disk where a door asks about another moment — before a move or after it. A path with percent signs that names no file
    as written is read decoded when that one is there: `Meeting%20Notes.md`, the form GitHub and editors write."""
    there = there or _exists
    d = _dest(target, base, there)
    if d is None:
        return None
    t, angle, title = d
    if not t or t.startswith("#"):
        return None
    cuts = _hash_cuts(t)
    if base is not None and "://" not in t:
        found = []
        for name, tail in cuts:
            line = _no_line(name)  # `Final.md#part.md:7` cites a line of that file; a name that exists whole, `a.md:7`, wins
            if name and there(base / name):
                found.append((name, tail))
            elif line != name and there(base / line):
                found.append((line, name[len(line):] + tail))
        if found:  # the longest name that ends as a file does: `Meeting #1.md`, not `Final.md#agenda` beside `Final.md`
            path, tail = next((c for c in reversed(found) if _KIND_RE.search(_no_line(c[0]))), found[-1])
            return Target(path, tail, angle, title)
    path, tail = next((c for c in cuts if _EXTENSION_RE.search(_no_line(c[0]))), cuts[0])  # gone: the first that ends as a file
    line = _LINE_TAIL_RE.match(path)
    if _SCHEME_RE.match(path) and ("://" in path or not (line and re.search(r"[./]", line.group("path")))):
        return None  # a URL (`https://host:8080`) or a scheme; `notes.md:4` and `src/a.py:3` are files with a line
    if line:
        path, tail = line.group("path"), line.group("tail") + tail
    if base is not None and "%" in path:
        name = urllib.parse.unquote(path)
        if name != path and "\0" not in name and not there(base / path) and there(base / name):
            return Target(name, tail, angle, title, quoted=True)
    return Target(path, tail, angle, title) if path else None


# where an entry or an event of the journal begins — `- 2026-12-17 19:55 · p76`, `  DECISION · …`
_JOURNAL_PART_RE = re.compile(r"(?m)^(?=- \d{4}-\d{2}-\d{2} \d{2}:\d{2} · p|  [A-Z]+ · )")


def journal_parts(text: str) -> List[str]:
    """The journal's text cut where each entry and each event begins; the parts join back into the text. Each event is its
    own text, and a door that reads or rewrites its links judges code inside it alone (2026-12-17: one backtick left open
    in an event hid 22 510 chars of later events from `relink`, while Order, reading event by event, named their dead
    links — and printed the door that could not reach them)."""
    cuts = [m.start() for m in _JOURNAL_PART_RE.finditer(text)]
    cuts = [0] + [c for c in cuts if c > 0] + [len(text)]
    return [text[a:b] for a, b in zip(cuts, cuts[1:]) if b > a]


def real(p: Path) -> Path:
    """`p` with its links followed, for comparing. A link that leads to itself is its own place: `Path.resolve` raises on one
    under Python 3.9, and Order fell with it before printing a door (Codex, 76.5 r20–r21)."""
    return Path(os.path.realpath(p))


def _exists(p: Path) -> bool:
    try:
        return p.exists()
    except (OSError, ValueError):
        return False


JOURNAL_CODE_RE = re.compile(CODE_RE.pattern.replace("[ ]{0,3}", "[ ]{0,7}"), CODE_RE.flags)  # el writes an event's body
# four spaces deep: a fence in it stands there too (Codex, 76.5 r15)


def outside_code(text: str, journal: bool = False):
    """(segment, is_code) pieces of a markdown text — a link written inside code is an example
    (`[name](path)` in a rule or a help text) and is neither checked nor rewritten. `journal`: a part of JOURNAL.md."""
    out, at = [], 0
    for m in (JOURNAL_CODE_RE if journal else CODE_RE).finditer(text):
        if m.start() > at:
            out.append((text[at:m.start()], False))
        out.append((m.group(0), True))
        at = m.end()
    if at < len(text):
        out.append((text[at:], False))
    return out


@dataclass
class Doc:
    rel: str            # path relative to the case, e.g. docs/brief.md
    path: Path
    summary: Optional[str]
    bytes: int


@dataclass
class Folder:
    name: str            # path relative to the case: `docs`, nested `docs/notes`
    path: Path
    docs: List[Doc] = field(default_factory=list)          # markdown files directly inside
    subs: List["Folder"] = field(default_factory=list)     # sub-folders, scanned the same way
    other: List[Tuple[str, str]] = field(default_factory=list)   # non-md files as (name, rel)
    md_bytes: int = 0

    def all_docs(self) -> List[Doc]:
        """Every markdown file in the folder and below — what summaries, duplicates and budgets look at."""
        out = list(self.docs)
        for s in self.subs:
            out.extend(s.all_docs())
        return out


# ---- scanning ------------------------------------------------------------------------------------
def read_summary(path: Path) -> Optional[str]:
    """`summary: …` within the first lines of a markdown file (F14); None when absent."""
    try:
        with path.open(encoding="utf-8", errors="ignore") as fh:
            for _ in range(SUMMARY_SCAN_LINES):
                line = fh.readline()
                if not line:
                    break
                m = SUMMARY_RE.match(line.rstrip("\n"))
                if m:
                    return " ".join(m.group(1).split())
    except OSError:
        return None
    return None


def phase_summary(path: Path) -> Optional[str]:
    """A phase file describes itself by `result:` when closed, `goal:` while it runs (F12)."""
    try:
        parsed = grammar.parse_phase_file(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError):  # a file that is no UTF-8 text describes nothing (Codex, round 20: a byte FF
        return None  # in a note under phases/ crashed every write that redraws Links)
    if parsed.errors:
        return None
    return parsed.result or parsed.goal or None


def _is_case_dir(p: Path) -> bool:
    from . import store  # local import: store imports order for the README render
    return store.is_case_dir(p)


_SCAN: Optional[dict] = None  # the folder walks of one stretch (the entry), keyed by the folder's real path


@contextlib.contextmanager
def one_scan():
    """The entry walks the case's folders once: the README's Links and Order read the same walk (a Codex long case,
    2026-11-06: two walks of 80 000 files, 2.5 s of 4.9). Only around a stretch that writes no content file — the
    entry writes README and TODO, which sit in the case root, not in a content folder. Kept per folder (a project case
    reads its folders by two different lists — the second hand, 2026-11-06: a memo per call walked twice); a document
    that is a link — to the README itself, say — is checked again on each read, so a write through it is seen."""
    global _SCAN
    _SCAN = {}
    try:
        yield
    finally:
        _SCAN = None


def content_folders(case: Path, root_mode: bool, listed: Optional[set] = None) -> List[Folder]:
    """Folders of the case that hold content, each with its markdown files and their summaries.

    Normal case: every visible folder except phases/ (rendered separately), scripts/ and nested cases.
    Root mode: only known kinds (L4) and folders the README already lists — the project folder
    holds code too, and code is not case content.
    """
    listed = listed or set()
    out: List[Folder] = []
    if not case.is_dir():
        return out
    for d in sorted(case.iterdir()):
        if not d.is_dir() or d.name.startswith(".") or d.name in SKIP_DIRS or d.name in DEPENDENCY_DIRS or _is_case_dir(d):
            continue
        if root_mode and d.name not in KNOWN_KINDS and d.name not in listed:
            continue
        out.append(Folder(d.name, d) if d.is_symlink() else _scan_once(d, d.name))  # a link to a folder: never walked
    return out


def _signature(p: Path) -> tuple:
    try:
        st = p.stat()
        return st.st_size, st.st_mtime_ns
    except OSError:
        return None, None


def _scan_once(d: Path, rel: str) -> Folder:
    """`_scan_folder`, walked once inside `one_scan()`. A document that is a link is re-checked on every read: what it
    points at may be a file the stretch writes (a README linked from docs/ grew from 4 KB to 46 KB, and the cached size
    hid the 24 KB line — the second hand, 2026-11-06)."""
    if _SCAN is None:
        return _scan_folder(d, rel)
    key = (str(real(d)), rel)
    hit = _SCAN.get(key)
    if hit is not None and all(_signature(p) == sig for p, sig in hit[1]):
        return hit[0]
    folder = _scan_folder(d, rel)
    _SCAN[key] = (folder, [(doc.path, _signature(doc.path)) for doc in folder.all_docs() if doc.path.is_symlink()])
    return folder


def _scan_folder(d: Path, rel: str) -> Folder:
    """A content folder with its markdown files, its sub-folders (the same way, any depth) and its
    other files. Sorting documents into sub-folders by kind is normal housekeeping — the map must
    see into them, or a third of a case goes invisible (feedback 2026-09-03)."""
    folder = Folder(rel, d)
    for child in sorted(d.iterdir()):
        if child.name.startswith("."):
            continue
        if child.is_dir():
            if child.name in SKIP_DIRS:
                continue
            if child.is_symlink() or child.name in DEPENDENCY_DIRS:  # a link to a folder, a dependency tree: one artifact,
                folder.other.append((f"{child.name}/", f"{rel}/{child.name}"))  # never walked (two live reports, 2026-11-01)
            elif not _is_case_dir(child):
                folder.subs.append(_scan_folder(child, f"{rel}/{child.name}"))
        elif child.suffix.lower() == ".md" and not (child.is_symlink() and not child.exists()):
            size = child.stat().st_size
            folder.docs.append(Doc(f"{rel}/{child.name}", child, read_summary(child), size))
            folder.md_bytes += size
        else:
            folder.other.append((child.name, f"{rel}/{child.name}"))
    return folder


def phases_folder(case: Path) -> Optional[Folder]:
    d = case / "phases"
    if not d.is_dir():
        return None
    folder = Folder("phases", d)
    for child in sorted(d.glob("*.md"), key=lambda p: (int(re.match(r"(\d+)", p.name).group(1)) if re.match(r"\d+", p.name) else 0, p.name)):
        if not child.exists():  # a link that leads nowhere is no phase file to read (L21)
            continue
        folder.docs.append(Doc(f"phases/{child.name}", child, phase_summary(child), child.stat().st_size))
        folder.md_bytes += child.stat().st_size
    return folder


# ---- nested cases: the parent's line is rendered from the child's own header (F18) ---------------
CASES_DIR = ".cases"
CASE_STATE_RE = re.compile(r"^- (progress|next|ready|closed|due): (.*)$")
CASE_LINE_RE = re.compile(r"^- (?:closed: )?\[[^\]]+\]\(([^)]+)/README\.md\)")
CASES_SHOWN_CLOSED = 5


def child_cases(case: Path, root_mode: bool) -> List[Path]:
    """Direct nested cases: under `.cases/` for the project case, inside the folder for a normal one."""
    base = case / CASES_DIR if root_mode else case
    if not base.is_dir():
        return []
    return sorted(d for d in base.iterdir() if _is_case_dir(d))


def child_status(child: Path) -> Tuple[str, str, str, str, str]:
    """('open' | 'closed' | 'legacy' | 'broken', progress, next, closed, due) read from the child's own
    README — the child describes itself. A README outside the grammar that el never stamped is a case
    from before el: LEGACY, read after `el migrate` (P13); a stamped README el cannot parse any more is
    BROKEN (a hand edit): both hold the parent open (F18), each is named by its own name and fix
    (feedback 2026-09-15: 28 pre-el folders drew 28 BROKEN lines). `due` is the case deadline."""
    from . import store, stamp  # local: store imports order for the README render
    try:
        text = store.read(child, "README.md")
    except Exception:  # noqa: BLE001 — no README: el's case that lost it is broken; a folder el never stamped is from before el
        # (a live project, 2026-09-25: 27 folders from before el with a journal.md and no README were drawn as 27 «BROKEN» lines)
        stamped = False
        for name in store.FILES:
            p = store.file_path(child, name)
            if p.exists():
                try:
                    stamped = stamped or stamp.verify(p.read_text(encoding="utf-8", errors="replace"))[1] != "missing"
                except OSError:
                    stamped = True
        return ("broken" if stamped else "legacy", "", "", "", "")
    body, _ = stamp.split(text)
    parsed = grammar.parse_readme(body)
    if parsed.errors:
        return ("legacy" if stamp.verify(text)[1] == "missing" else "broken", "", "", "", "")
    state: Dict[str, str] = {}
    for ln in parsed.sections.get("State", []):
        m = CASE_STATE_RE.match(ln)
        if m:
            state[m.group(1)] = m.group(2).strip()
    if state.get("closed"):
        return ("closed", state.get("progress", ""), "", state["closed"], "")
    due = (state.get("due", "").split(" · ", 1)[0] or "").strip()
    nxt = state.get("next", "") or (f"ready {state['ready'].split(' · ', 1)[0]} — awaits the owner's word"
                                    if state.get("ready") else "")  # the agents finished; the owner closes (2026-10-08)
    return ("open", state.get("progress", ""), nxt, "", due if grammar.DATE_RE.fullmatch(due) else "")


def case_desc(status) -> str:
    """The one line a case shows wherever it is seen from outside — at its parent (the cases block of
    Links) and in `el case list` — rendered from its own README, never typed (F18): open →
    `progress · next: … · due YYYY-MM-DD`, closed → the `closed:` line, broken → the fix."""
    kind, progress, nxt, closed, due = status
    if kind == "broken":
        return "BROKEN: README unparsable"
    if kind == "legacy":
        return "legacy (before el): not read until migrated"
    if kind == "closed":
        return closed
    desc = progress + (f" · next: {nxt}" if nxt else "") + (f" · due {due}" if due else "")
    return desc or "(no State yet)"


def _render_cases(case: Path, root_mode: bool) -> List[str]:
    """The cases block of Links: open children one line each (progress · next), closed ones as a
    count plus the latest few — a root with hundreds of closed cases must not drown its README."""
    kids = child_cases(case, root_mode)
    if not kids:
        return []
    prefix = f"{CASES_DIR}/" if root_mode else ""
    rows = [(k, child_status(k)) for k in kids]
    live = [(k, s) for k, s in rows if s[0] != "closed"]
    closed = sorted(((k, s) for k, s in rows if s[0] == "closed"), key=lambda ks: ks[1][3], reverse=True)
    out = [f"- cases: {len(live)} open · {len(closed)} closed — every case: el case list"]
    for k, s in live:
        link = f"[{k.name}]({prefix}{k.name}/README.md)"
        if s[0] == "broken":
            out.append(f"  - {link} — {case_desc(s)}, holds this case open → el --case {k.name} check")
        elif s[0] == "legacy":
            out.append(f"  - {link} — {case_desc(s)}, holds this case open → el --case {k.name} migrate")
        else:
            out.append(f"  - {link} — {case_desc(s)}")
    for k, s in closed[:CASES_SHOWN_CLOSED]:
        out.append(f"  - closed: [{k.name}]({prefix}{k.name}/README.md) — {case_desc(s)}")
    if len(closed) > CASES_SHOWN_CLOSED:
        out.append(f"  - … +{len(closed) - CASES_SHOWN_CLOSED} closed earlier — el case list")
    return out


def _is_cases_line(stripped: str, case: Path, root_mode: bool) -> bool:
    """A line of the rendered cases block — re-rendered every time, never kept as manual."""
    if stripped.startswith("- cases: ") or stripped.startswith("- … +"):
        return True
    m = CASE_LINE_RE.match(stripped)
    return bool(m) and _is_case_dir(case / m.group(1))


# ---- README Links rendering (F3: folder and file lines come from the files themselves) -----------
def _pointer_match(line: str):
    """The first pointer in `line` that names a target (a link, a code span, a bare path) — its match, or None."""
    for m in POINTER_RE.finditer(line):
        if m.group(1) or m.group(2) or m.group(3):
            return m
    return None


def _pointer_target(line: str) -> Optional[str]:
    for m in POINTER_RE.finditer(line):
        target = m.group(1) or m.group(2) or m.group(3)
        if target:
            return target.strip()
    return None


def _classify(line: str, case: Path):
    """('folder', name, description) | ('file', rel, description) | ('manual', line, None)."""
    if not line.startswith("- "):
        return ("manual", line, None)
    folder = folder_line(line)
    if folder and (case / folder[0]).is_dir():
        return ("folder", *folder)
    m = _pointer_match(line[2:])
    if m:
        target = (m.group(1) or m.group(2) or m.group(3)).strip()
        t = target.split("#")[0].rstrip("/")
        p = case / t
        # any kind of file, not only markdown: a pdf/html/png under work is material of the case and
        # the map leads to it the same way (feedback 2026-09-11). The suffix decides where the
        # description comes from (md: `summary:` in the body · other: this line), not whether the
        # file may have a line of its own.
        if t and "/" in t and p.is_file() and not t.startswith("..") and t.split("/")[0] not in (".cases",):
            # description = what follows the pointer: `- [x](y) — desc` / `- `y` — desc` — searched after it, never inside
            # it (Codex, 2026-11-07: `[a — b.md](docs/a — b.md)` el drew for a file without a summary read back as
            # described by «b.md](docs/a — b.md)», and --adopt wrote that into the file)
            rest = line[2:][m.end():]
            masked = POINTER_RE.sub(lambda x: "x" * len(x.group(0)), rest)  # a « — » inside a later link or code span is
            k = masked.find(" — ")                                         # that pointer's name (Codex, round 8)
            return ("file", t, rest[k + 3:].strip() if k >= 0 else "")
    return ("manual", line, None)


def _short(text: str, limit: int) -> str:
    """A one-line pointer on the SCREEN (`unblocked: 4.7 «…»`, an Order line quoting a text) — the whole text lives in the
    file it points at. Never used for a line written into README, TODO or a phase file: those are rendered whole (the
    owner's word, 2026-09-25: «in README nothing is cut — a limit means rephrase, not cut»). It cuts at a space outside
    `[…]`, `(…)` and backticks — never inside a link or a proof slot (feedback 2026-09-25: `… [file:…`)."""
    text = " ".join(text.split())
    if grammar.visible_len(text) <= limit:
        return text
    square = paren = 0
    tick = False
    best = None
    for i, ch in enumerate(text):
        if ch == "`":
            tick = not tick
        elif not tick:
            if ch == "[":
                square += 1
            elif ch == "]":
                square = max(0, square - 1)
            elif ch == "(" and i and text[i - 1] == "]":
                paren += 1
            elif ch == ")" and paren:
                paren -= 1
        if ch == " " and not tick and not square and not paren:
            if grammar.visible_len(text[:i]) > limit - 1:
                break
            best = i
    if best is None:  # one token longer than the limit: the pointer shows it whole rather than break it
        return text
    return text[:best].rstrip(" ,;:·—") + "…"


def render_links(case: Path, root_mode: bool, manual_lines: List[str]) -> Tuple[List[str], Dict[str, str]]:
    """Rebuild the Links section: the agent's lines about the outside world stay in their order,
    then one block per folder — the folder line (agent's description) with the folder's files
    nested under it, each described by its own `summary:` line (F14).

    Returns (lines, fallback) where fallback maps file rel-path → description the agent had written
    in Links for a file that has no summary line yet (kept so nothing is lost; `el order --adopt`
    moves it into the file).
    """
    manual: List[str] = []
    folder_desc: Dict[str, str] = {}
    fallback: Dict[str, str] = {}
    fallback_raw: Dict[str, str] = {}
    for raw in manual_lines:
        stripped = raw.lstrip()
        if _is_cases_line(stripped, case, root_mode):
            continue  # the cases block is rendered from the children's READMEs (F18)
        kind, a, b = _classify(stripped if stripped.startswith("- ") else raw, case)  # nested lines: by content, any depth
        if kind == "folder" and ((a.split("/")[0] in SKIP_DIRS and a != "phases") or a.startswith(".")):
            manual.append(raw)  # a folder Elephant does not render (legacy/, scripts/ …): the agent's line stays as written
        elif kind == "folder":
            # the newest real description wins; a placeholder we rendered earlier counts as none
            if b and not b.startswith(PLACEHOLDER_FOLDER):
                folder_desc[a] = b
            else:
                folder_desc.setdefault(a, "")
        elif kind == "file":
            if b and not b.startswith(PLACEHOLDER_FILE):
                fallback[a] = b
                fallback_raw[a] = raw
        elif stripped.startswith("- other: "):
            continue  # rendered by us
        else:
            if raw != stripped and stripped.startswith("- "):
                gone = folder_line(stripped)  # el's drawing starts at a folder of the case; a line of prose does not
                if gone and "/" in gone[0] and (case / gone[0].split("/")[0]).is_dir() and not (case / gone[0]).exists():
                    continue  # a nested folder line el drew for a folder that is gone — the same as a gone file below
                t = (_pointer_target(stripped[2:]) or "").split("#")[0].rstrip("/")
                if t and "/" in t and t.lower().endswith(".md") and not t.startswith("..") and not (case / t).exists():
                    continue  # a nested line el drew for a file that is gone (moved without el, deleted, a phase
                    #           file removed at re-plan): a dead pointer in the rendered index, not the agent's line —
                    #           kept, it made README violate F16 with no command to drop it (2026-09-09)
            manual.append(raw)
    listed = {n.split("/")[0] for n in folder_desc} | {r.split("/")[0] for r in fallback}
    folders = content_folders(case, root_mode, listed)
    ph = phases_folder(case)
    if ph and ph.docs:
        folders.append(ph)
    rendered: set = set()
    blocks: List[str] = []
    for f in folders:
        desc = folder_desc.get(f.name, "")
        if f.name == "phases" and not desc:
            desc = "по фазам: goal → result"
        if desc:
            blocks.append(f"- {f.name}/ — {desc}")
        else:
            blocks.append(f"- {f.name}/")  # the gap is Order's to name; README is the owner's page, not el's to-do list
        _render_folder(f, 1, folder_desc, fallback, rendered, blocks)
    # a line the agent wrote for a file Elephant does not render here (outside the content folders) is
    # never dropped: it stays among the manual lines — `line added` must stay true (feedback 2026-09-03)
    out = manual + [raw for rel, raw in fallback_raw.items() if rel not in rendered] + blocks + _render_cases(case, root_mode)
    return out, {rel: desc for rel, desc in fallback.items() if rel in rendered}


def summary_from_case(summary: str, rel: str, base: Optional[Path] = None) -> str:
    """A file's `summary:` as README reads it: its links point from the file's folder, README sits at the case root —
    each relative target is re-based by the folder of `rel` (feedback 2026-10-16 and 10-17: `artifacts/report.md`
    linked [baseline](baseline.md), README copied the link as it was, and check refused F16 on a file that exists).
    Drawn, never written back: the file and its version stay as they are."""
    folder = posixpath.dirname(rel)
    if not folder:
        return summary

    def fix(target):
        t = link_parts(target, base)  # `base` — the file's folder: a name that exists whole (`a:1.md`) is a file
        if t is None or t.path.startswith(("/", "~")):
            return target
        return t.with_path(posixpath.normpath(posixpath.join(folder, t.path)))

    return sub_targets(summary, fix)


def summary_into_file(desc: str, rel: str) -> str:
    """A Links description as the file's own `summary:` — the inverse of summary_from_case: README's links point from the
    case root, the file's from its folder, so each relative target is re-based into the file's folder (Codex, 2026-11-07:
    `see [source](docs/source.md)` adopted into docs/x.md as it was named docs/docs/source.md, and check refused F16)."""
    folder = posixpath.dirname(rel)
    if not folder:
        return desc

    def fix(target):
        t = link_parts(target)
        if t is None or t.path.startswith(("/", "~")):
            return target
        return t.with_path(posixpath.relpath(posixpath.normpath(t.path), folder))

    return sub_targets(desc, fix)


def _render_folder(f: Folder, depth: int, folder_desc: Dict[str, str], fallback: Dict[str, str],
                   rendered: set, out: List[str]):
    """Under a folder line: its files by their summaries, then each sub-folder one level deeper
    (full path `- docs/notes/`, so the line re-parses as that folder), then the other files."""
    ind = "  " * depth
    for d in f.docs:
        rendered.add(d.rel)
        summary = summary_from_case(d.summary, d.rel, d.path.parent) if d.summary else fallback.get(d.rel)
        if summary:
            out.append(f"{ind}- [{d.path.name}]({d.rel}) — {summary}")  # whole: a limit asks the source (Order), never cuts the copy
        else:
            out.append(f"{ind}- [{d.path.name}]({d.rel})")  # no summary: the link alone — Order names the gap
    plain = []
    for name, rel in f.other:
        if name.endswith("/") and folder_desc.get(rel):  # a link to a folder the agent described (Codex, 2026-11-05: the
            out.append(f"{ind}- {rel}/ — {folder_desc[rel]}")  # line was «added» and gone) — its line, nothing behind it
            continue
        desc = fallback.get(rel)
        if desc:  # described by the agent in Links: a file under work, not an attachment — it
            rendered.add(rel)  # belongs among the folder's documents, before the sub-folders
            out.append(f"{ind}- [{name}]({rel}) — {desc}")
        else:
            plain.append(name)
    for s in f.subs:
        if s.subs and not _holds_own(s, folder_desc, fallback):  # material: a tree — a stand, an export — with no document
            plain.append(f"{s.path.name}/")  # and nothing described inside; one name in el's `other:` line, not a tree
            continue  # (the live long case, 2026-11-05: 13 557 such folders made 21 000 lines of the map)
        desc = folder_desc.get(s.name, "")
        out.append(f"{ind}- {s.name}/" + (f" — {desc}" if desc else ""))
        _render_folder(s, depth + 1, folder_desc, fallback, rendered, out)
    if plain:
        shown = plain[:6]
        more = f" … +{len(plain) - 6}" if len(plain) > 6 else ""
        out.append(f"{ind}- other: {', '.join(shown)}{more}")


def _holds_own(f: Folder, folder_desc: Dict[str, str], fallback: Dict[str, str]) -> bool:
    """Does the folder hold, at any depth, what the map is for — a document, a folder or a file the agent described?
    Documents are drawn at any depth (feedback 2026-09-03: sorted into sub-folders, a third of a case went invisible);
    a tree with none of these is material, named once in its parent's `other:` line; a flat folder of attachments is
    drawn as before, its `other:` line under it (feedback 2026-09-11)."""
    if f.docs or folder_desc.get(f.name) or any(rel in fallback or (name.endswith("/") and folder_desc.get(rel))
                                                for name, rel in f.other):  # a described link to a folder counts too
        return True  # (the second hand, 2026-11-05: `wrapper/deep/stand/` described, folded into `other: wrapper/`)
    return any(_holds_own(s, folder_desc, fallback) for s in f.subs)


def _shell_arg(text: str) -> str:
    """One shell argument handed back whole: in double quotes when nothing in it is the shell's, else in single quotes with
    a `'` inside kept as typed."""
    return f'"{text}"' if re.fullmatch(r"[\w./ —–,:+@-]+", text) else "'" + text.replace("'", "'\\''") + "'"


def links_door(case: Path, rel: str) -> Optional[str]:
    """The command that describes a file in Links so that Links reads it back as this very file — asked of the reader
    itself (`_classify`), never of a pattern of its own (Codex, 2026-11-07: `evidence/scale "heat".md` printed in double
    quotes came back from the shell as another path, and --adopt then had nothing to adopt). The first form that reads
    back — a bare path, el's own link, a code span; None when none does: no command rather than one that does another
    thing."""
    name = rel.rsplit("/", 1)[-1]
    for form in (rel, f"[{name}]({rel})", f"`{rel}`"):
        line = f"{form} — что это"
        if _classify("- " + as_written(line), case) == ("file", rel, "что это") and _writable(line):
            return "el readme add links " + _shell_arg(line)
    return None


def as_written(text: str) -> str:
    """A README list line as `el readme add` stores it: every run of whitespace one space — the doors el prints are checked
    against this very function (Codex, 2026-11-07: a name holding a TAB got a door whose line came back with a space)."""
    return " ".join(text.split())


def _writable(text: str) -> bool:
    """The write door takes this text: no trace of a shell substitution in it, which it refuses (a double space, `.72` …)."""
    return not any(rx.search(text) for rx, _ in grammar.SHELL_TRACES)


NO_FOLDER_DOOR = ("no Links line el takes can name it (a double space, a sign the Links reader cannot carry) — rename the "
                  "folder to a plain name")


def folder_door(name: str) -> Optional[str]:
    """The command that describes a folder in Links, printed only when its line reads back as this folder."""
    line = f"{name}/ — что здесь"
    ok = folder_line("- " + as_written(line)) == (name, "что здесь") and _writable(line)
    return "el readme add links " + _shell_arg(line) if ok else None


def described_in_links(case: Path, root_mode: bool, links_lines: List[str]) -> set:
    """Files the agent described in README Links (paths from the case) — what `el order --adopt` writes into a file as its
    summary. Read the way render_links reads them: the cases block is not the agent's, a nested line counts by its content,
    a placeholder is no description, a phase file describes itself."""
    out = set()
    for raw in links_lines:
        stripped = raw.lstrip()
        if _is_cases_line(stripped, case, root_mode):
            continue
        kind, a, b = _classify(stripped if stripped.startswith("- ") else raw, case)
        if kind == "file" and b and not b.startswith(PLACEHOLDER_FILE) and not a.startswith("phases/"):
            out.add(a)
    return out


def without_summary(case: Path, root_mode: bool, links_lines: List[str]) -> List[str]:
    """Every markdown file of the case's folders that has no `summary:` line yet (paths from the case)."""
    listed = {fl[0] for ln in links_lines for fl in [folder_line(ln)] if fl}
    return [d.rel for f in content_folders(case, root_mode, listed) for d in f.all_docs() if not d.summary]


def adopt(case: Path, fallback: Dict[str, str]) -> List[str]:
    """Write `summary: <description>` into files that lack one, taking the text the agent had
    written for them in README Links. Returns the files changed."""
    changed = []
    for rel, desc in fallback.items():
        p = case / rel
        if rel.startswith("phases/") or not p.is_file() or p.suffix.lower() != ".md" or read_summary(p):
            continue  # a phase file describes itself by goal:/result: (F12) — never touched
        lines = p.read_text(encoding="utf-8").split("\n")
        head = next((i for i, ln in enumerate(lines[:SUMMARY_SCAN_LINES]) if ln.startswith("# ")), None)
        # under the title, but always where the reader looks — the first SUMMARY_SCAN_LINES lines (Codex, 2026-11-07: a
        # title on line 5 got its summary on line 6, unseen; Order stayed and every --adopt added one more): a title on
        # the last scanned line takes its summary just above it
        at = 0 if head is None else head + 1 if head + 1 < SUMMARY_SCAN_LINES else head
        lines.insert(at, f"summary: {summary_into_file(' '.join(desc.split()), rel)}")  # the owner's words, whole; over the limit → an Order line asks to rephrase
        store.write_file(p, "\n".join(lines))
        changed.append(rel)
    return changed


# ---- duplicates and budgets (F15) ---------------------------------------------------------------
def _shingles(path: Path) -> set:
    """Word 3-grams of a file, lowercased. Shared vocabulary is not shared text; shared phrasing is."""
    try:
        toks = [w.lower() for w in TOKEN_RE.findall(path.read_text(encoding="utf-8", errors="ignore"))]
    except OSError:
        return set()
    return set(tuple(toks[i:i + SHINGLE_WORDS]) for i in range(len(toks) - SHINGLE_WORDS + 1))


def duplicates(folders: List[Folder]) -> List[Tuple[str, str, float]]:
    """(smaller file, other file, share of the smaller file's phrasing found verbatim in the other).
    Exact, without trying every pair (a live long case, 2026-11-05: 2 252 documents, 3.3 million pairs, 36 s of every
    entry): a pair counts when at least t = ⌈DUP_SHARE·|small|⌉ of the smaller file's 3-grams are in the other, so the
    other holds at least one of any |small| − t + 1 of them — the rarest are taken, and only files that share one are
    compared. A file's links are read once, not once per pair."""
    docs = [d for f in folders if f.name != "phases" for d in f.all_docs()]
    shingles = {d.rel: _shingles(d.path) for d in docs}
    docs = [d for d in docs if len(shingles[d.rel]) >= DUP_MIN_SHINGLES]
    index: Dict[tuple, List[int]] = {}
    for i, d in enumerate(docs):
        for sh in shingles[d.rel]:
            index.setdefault(sh, []).append(i)
    targets: Dict[str, set] = {}
    pairs = []
    for i, a in enumerate(docs):
        sa = shingles[a.rel]
        need = math.ceil(DUP_SHARE * len(sa))
        if need > 1 and (need - 1) / len(sa) >= DUP_SHARE:
            need -= 1  # float edge: the smallest overlap that passes `share >= DUP_SHARE`
        common = [sh for sh in sa if len(index[sh]) > 1]
        if len(common) < need:
            continue
        common.sort(key=lambda sh: len(index[sh]))
        cand = set()
        for sh in common[:len(common) - need + 1]:  # the overlap lies in `common`: any of these many hit it
            cand.update(index[sh])
        for j in cand:
            b = docs[j]
            sb = shingles[b.rel]
            if j == i or len(sb) < len(sa) or (len(sb) == len(sa) and j < i):
                continue  # `a` is the smaller; of two the same size, the earlier — each pair once, as before
            share = len(sa & sb) / len(sa)
            if share >= DUP_SHARE and not (_links_to(a, b, targets) or _links_to(b, a, targets)):
                pairs.append((min(i, j), max(i, j), a.rel, b.rel, share))
    return [(x, y, share) for _, _, x, y, share in sorted(pairs, key=lambda p: (-p[4], p[0], p[1]))]


def _links_to(a: Doc, b: Doc, cache: Optional[Dict[str, set]] = None) -> bool:
    """Does a's text link to b? Two files that share text and are linked were related by their author on purpose — the
    second run's report «over [run 1](run-1.md): what differs», a draft and its final; the reader sees the relation and
    the difference in words, and the Order line has its honest close (feedback 2026-10-10: its advice «say the difference
    in each summary» did not close it — only a merge did, and merging two honest reports spoils them)."""
    if cache is None or a.rel not in cache:
        found = set()
        try:
            text = a.path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = ""
        for target in link_targets_as_written(text):
            t = link_parts(target, a.path.parent)
            if t is not None:
                try:
                    found.add(real(a.path.parent / t.path))
                except (OSError, RuntimeError):  # a link loop: Python 3.9 raises (Codex, 2026-11-05); 3.13+ does not
                    continue
        if cache is None:
            return _resolved(b.path) in found
        cache[a.rel] = found
    return _resolved(b.path) in cache[a.rel]


def _resolved(path: Path) -> Optional[Path]:
    try:
        return real(path)
    except (OSError, RuntimeError):
        return None


def budgets(folders: List[Folder]) -> List[str]:
    """A file over its budget is named. A folder total is not (dropped in 0.11): a byte count cannot
    tell deliverables from water — a live case 2026-09-03: a folder over the limit held only working
    documents, nothing stale — and a line that can only be closed by deleting good work teaches to skip Order."""
    out = []
    for f in folders:
        if f.name == "phases":
            continue
        for d in f.all_docs():
            if d.bytes > FILE_WARN_BYTES:
                out.append(f"{d.rel} is {-(-d.bytes // 1024)} KB (limit {FILE_WARN_BYTES // 1024}) → split by summary or trim")
    return out


# ---- State staleness (S5) -----------------------------------------------------------------------
def text_shingles(text: str) -> set:
    """Word 3-grams of a text, lowercased — the duplicate detector of F15 on a string."""
    toks = [w.lower() for w in TOKEN_RE.findall(text)]
    return set(tuple(toks[i:i + SHINGLE_WORDS]) for i in range(len(toks) - SHINGLE_WORDS + 1))


def text_share(a: str, b: str, min_shingles: int = 4) -> float:
    """Share of a's phrasing found verbatim in b; 0 when either text is too short to compare."""
    sa, sb = text_shingles(a), text_shingles(b)
    if len(sa) < min_shingles or len(sb) < min_shingles:
        return 0.0
    return len(sa & sb) / len(sa)


MANUAL_LINK_SKIP_RE = re.compile(r"^- (?:[\w.-]+/\s|cases:|parent:|… \+)")  # folder lines and el's own lines


def manual_links(readme_body: str) -> List[Tuple[int, str]]:
    """(k, text) of the agent's own top-level Links lines — people, systems, who to ask — without the folder
    lines and the lines el renders; k is the number `el readme edit links k` takes."""
    parsed = grammar.parse_readme(readme_body)
    if parsed.errors:
        return []
    out = []
    for k, ln in enumerate(parsed.sections.get("Links", []), start=1):
        if not ln.startswith("- ") or MANUAL_LINK_SKIP_RE.match(ln):
            continue
        out.append((k, ln[2:].strip()))
    return out


def shared_links_lines(case: Path, root: Path, readme_body: str) -> List[str]:
    """L10: the same description in the Links of two cases — a person, a system, a contact written twice and
    going stale in one of them. Named with its one home: a people card for a person, a recipe for a way of
    doing things, then a link from both. Lines already pointing at a card are not counted (the fix is done)."""
    from . import store, stamp  # local
    mine = [(k, t) for k, t in manual_links(readme_body) if "/people/" not in t]
    if not mine:
        return []
    out = []
    for other in store.all_cases(root):
        if other == case:
            continue
        try:
            body, _ = stamp.split(store.read(other, "README.md"))
        except Exception:  # noqa: BLE001 — an unreadable case says nothing here
            continue
        theirs = [t for _, t in manual_links(body) if "/people/" not in t]
        for k, t in mine:
            if any(text_share(t, u) >= DUP_SHARE for u in theirs):
                out.append(f"Links line {k} «{_short(t, 60)}» is also in {other.name} — one home for it: a person → "
                           f".cases/people/<name>.md with summary: (el help people), a way of doing things → .howto/; then link it from both")
    return out


def links_repeating_cards(root: Path, readme_body: str) -> List[Tuple[int, str, str]]:
    """(k, line, card) for a Links line that repeats a people card's summary instead of linking it."""
    from . import store  # local
    cards = [(c, read_summary(c) or "") for c in store.people_cards(root)]
    out = []
    for k, t in manual_links(readme_body):
        if "/people/" in t:
            continue
        for card, summary in cards:
            if summary and text_share(t, summary) >= DUP_SHARE:
                out.append((k, t, f"{store.PEOPLE_DIR}/{card.name}"))
                break
    return out


def people_lines(root: Path) -> List[str]:
    """L10: a people card without its `summary:` line — the one line an agent reads before calling or
    writing to that person. Shown (the lower layer is the agent's), one line per card."""
    from . import store  # local: store imports order for the README render
    out = []
    for card in store.people_cards(root):
        if read_summary(card) is None:
            rel = f"{store.PEOPLE_DIR}/{card.name}"
            out.append(f"people card {rel} has no `summary:` line → add `summary: role · what they own · how to reach` as line 2 (F14, L10)")
    return out


def anchor(readme_body: str):
    """(date, time, phase|None, events|None) from the `as of` line; None when the State has none."""
    m = STATE_ANCHOR_RE.search(readme_body)
    if not m:
        return None
    return (m.group(1), m.group(2), m.group(3), int(m.group(4)) if m.group(4) else None)


def stale(journal: grammar.Journal, key) -> Tuple[int, int, int, int]:
    """(entries touched after the anchor, RESULT events among them, PHASE events among them, el's DECISIONs among them that
    change the state of the work — accepted, sent back, cancelled: grammar.EL_STATE_RE).

    Position, not time: `log` appends to the newest entry when the minute and phase repeat, so the
    anchor names the entry AND how many events it had. Entries above it are newer; events past the
    count inside it are newer too. A legacy anchor without a count falls back to the time key.
    """
    if key is None:
        return 0, 0, 0, 0
    date, time, phase, count = key
    new_events = []
    touched = 0
    idx = next((i for i, e in enumerate(journal.entries)
                if (e.date, e.time) == (date, time) and (phase is None or e.phase == phase)), None)
    if idx is None:
        for e in journal.entries:
            if (e.date, e.time) > (date, time):
                touched += 1
                new_events.extend(e.events)
    else:
        for e in journal.entries[:idx]:
            touched += 1
            new_events.extend(e.events)
        if count is not None and len(journal.entries[idx].events) > count:
            touched += 1
            new_events.extend(journal.entries[idx].events[count:])
    r = sum(1 for ev in new_events if ev.type == "RESULT")
    p = sum(1 for ev in new_events if ev.type == "PHASE")
    s = sum(1 for ev in new_events if ev.type == "DECISION" and grammar.EL_STATE_RE.match(ev.text))
    return touched, r, p, s


def newest_header(journal: grammar.Journal) -> Optional[str]:
    """The anchor text for State: the newest entry's header plus its event count."""
    if not journal.entries:
        return None
    e = journal.entries[0]
    n = len(e.events)
    return f"{e.date} {e.time} · {e.phase} ({n} event{'' if n == 1 else 's'})"


# ---- broken links: a link that points at nothing is a map that lies ---------------------------------
@dataclass
class Link:
    """One link of a text by its places in it: `text[start:end]` is the target as written; `whole` is the link from its `[`
    (or from its `](`, when no name stands before it) to its end — for a definition, from its label to its target's end."""
    start: int
    end: int
    target: str
    whole: Tuple[int, int]
    name: Optional[Tuple[int, int]] = None
    definition: bool = False


_NAME_BEFORE_RE = re.compile(r"\[((?:\\[\[\]`]|[^\[\]\n]|\n(?![ \t]*\r?\n)|\[[^\[\]\n]*\])*)\]\(\Z")  # a name may run over a soft line break
_NAME_LOOK = 4000  # characters back a name is looked for


def links(text: str, journal: bool = False) -> List[Link]:
    """Every link of `text`, inline and definition, in order — the one finder: Order names what it finds, and `mv`,
    `relink`, `rename`, README's drawn summaries and its own door edit exactly these places, so a link one of them sees and
    another does not cannot exist (Codex, acceptance of 76: fifteen rounds, each with one more such link, while the
    readers and the rewriters looked for links each in its way).

    One pass from left to right, as Markdown is read: of a code span or fence, a definition's line and a link's `](…)`, the
    one that begins first takes its text, and nothing inside it begins another. So a link in code is an example; a backtick
    in a title or a path opens no code (round 16: it hid every link up to the next backtick); link-like text in a
    definition's title is the title's. Brackets inside code do not count for a name (``[Use `[` to open](x.md)``)."""
    code = JOURNAL_CODE_RE if journal else CODE_RE
    found, blank, pos = [], [], 0
    ahead = {rx: rx.search(text) for rx in (code, REFDEF_RE, LINK_RE)}
    while True:
        for rx, m in ahead.items():
            if m is not None and m.start() < pos:
                ahead[rx] = rx.search(text, pos)
        first = min((m for m in ahead.values() if m is not None), key=lambda m: m.start(), default=None)
        if first is None:
            return found
        a, b = first.span()
        blank.append(text[pos:a])
        if first.re is code:
            blank.append(" " * (b - a))
        elif first.re is REFDEF_RE:
            label = first.start(1) + len(first.group(1)) - len(first.group(1).lstrip("\ufeff \t"))  # a file may open with a BOM
            found.append(Link(first.start(2), first.end(2), first.group(2), (label, first.end(2)), None, True))
            blank.append(text[a:b])
        else:
            back = "".join(blank)[-_NAME_LOOK:] + "]("
            n = _NAME_BEFORE_RE.search(back)
            at = a + 2 - len(back)  # where `back` begins in the text
            name = (n.start(1) + at, n.end(1) + at) if n else None
            found.append(Link(first.start(2), first.end(2), first.group(2), (name[0] - 1 if name else a, b), name))
            blank.append(text[a:b])
        if len(blank) > 400:
            blank = ["".join(blank)[-_NAME_LOOK:]]
        pos = b if b > a else b + 1


def edited(text: str, edits: List[Tuple[int, int, str]]) -> str:
    """`text` with each (start, end, new) put in its place; the places do not overlap."""
    out, at = [], 0
    for a, b, new in sorted(edits):
        out += [text[at:a], new]
        at = b
    return "".join(out) + text[at:]


def sub_targets(text: str, fix) -> str:
    """`text` with `fix(target)` in place of every inline link's target."""
    return edited(text, [(x.start, x.end, fix(x.target)) for x in links(text) if not x.definition])


def link_targets_as_written(text: str, journal: bool = False) -> List[str]:
    """Every link target of `text` as it is written, the definitions too."""
    return [x.target for x in links(text, journal)]


def broken_links(case: Path, folders: List[Folder], readme_body: str, todo_body: str,
                 journal: Optional[grammar.Journal] = None, since: Optional[float] = None) -> List[Tuple[str, str]]:
    """(file, target) for every relative markdown link whose target does not exist — in README and
    TODO bodies, the journal, the phase files and the content folders. A moved file keeps its links
    alive through `el mv` (feedback 2026-09-03); moved without el, `el relink old new` mends
    them — the journal included, which hands cannot touch (feedback 2026-09-08: 10 dead links there,
    invisible). In the journal only targets that look like files count (`docs/x.md`, not `path`):
    history may cite an example, and an example cannot be relinked."""
    out: List[Tuple[str, str]] = []

    def scan(rel: str, text: str, base: Path, files_only: bool = False):
        for target in link_targets_as_written(text, journal=files_only):
            t = link_parts(target, base)
            if t is None:
                continue
            path = t.path
            if files_only and not _looks_like_file(path):  # `Report.pdf` at the case root is a file too (Codex, 76.5 r19)
                continue
            if path and not _exists(base / path) and not _exists(Path(os.path.normpath(base / path))):  # `gone/../x.md`
                out.append((rel, path))  # opens x.md where the owner clicks, the folder it climbs out of gone or not

    # `- last:` is drawn from the newest RESULT: its links are the journal's and are checked there
    # (a tool must not violate its own rule with its own output)
    scan("README.md", re.sub(r"^- last: .*$", "", readme_body, flags=re.M), case)
    scan("TODO.md", todo_body, case)
    if journal is not None:  # each event its own text: a backtick one leaves open is not code over the next ones
        for e in journal.entries:  # the headline with its type before it, as the file holds it: a headline is no
            for ev in e.events:  # definition line (Codex, 76.5 r10: Order named one that relink could not find)
                scan("JOURNAL.md", "\n".join([f"  {ev.type} · {ev.text}"] + [f"    {ln}" for ln in ev.body]), case, True)
    ph = phases_folder(case)
    docs = [d for f in folders for d in f.all_docs()] + [d for d in (ph.docs if ph else [])
                                                          if since is None or _touched(d.path, since)]  # a closed phase's file is history
    for d in docs:
        try:
            scan(d.rel, store.read_doc(d.path), d.path.parent)
        except OSError:
            continue
    return out


# ---- unreferenced: nothing in the work points at it (F21) -----------------------------------------
UNREF_SKIP = PARKED_DIRS  # one list: the walk never enters them now; kept for readers of the name


BARE_MD_RE = re.compile(r"(?<![\w/(])((?:[\w.-]+/)+[\w.-]+\.md)\b")


def _link_targets(text: str, base: Path, case: Optional[Path] = None) -> List[Path]:
    """Resolved targets `text` points at: markdown links (relative to the file), plus bare paths to
    `.md` files (`research/survey.md`, also in backticks) — that is how agents cite files in prose
    (and how phase lines did before 0.18), and a citation is a reference. Fenced code blocks are
    examples, not references."""
    out = []
    text = "".join(seg if not (code and seg.startswith("```")) else " " * len(seg) for seg, code in outside_code(text))
    for m in LINK_RE.finditer(text):
        t = link_parts(m.group(2), base)
        if t is not None:
            out.append(real(base / t.path))
    # a name with a space (`[a b.md](evidence/a b.md)`, el's own proof line) is read by LINK_RE itself now — grammar.LINK_DEST
    # (F21 named proofs of done items «nothing points at», 2026-11-07); a reference definition is a reference too (L23)
    for m in REFDEF_RE.finditer(text):
        t = link_parts(m.group(2), base)
        if t is not None:
            out.append(real(base / t.path))
    for m in BARE_MD_RE.finditer(text):
        out.append(real(base / m.group(1)))
        if case is not None:
            out.append(real(case / m.group(1)))  # bare paths are case-relative by convention
    return out


def unreferenced(case: Path, folders: List[Folder], readme_body: str, todo_body: str,
                 journal: Optional[grammar.Journal]) -> List[str]:
    """Documents nothing in the work points at (F21). Roots: the hand-written README lines (the
    rendered Links lines are the index, not a reference), the TODO, the phase files, and the
    RESULT/DECISION events of the journal (evidence keeps its material alive — a Codex finding).
    Live = reachable from the roots through links, transitively through documents. `archive/` and
    `legacy/` are never named: parking is the agent's honest answer to "nothing uses this"."""
    docs = {}
    for f in folders:
        if f.name.split("/")[0] in UNREF_SKIP:
            continue
        for d in f.all_docs():
            if d.rel.split("/")[0] in UNREF_SKIP or "/archive/" in f"/{d.rel}":
                continue
            docs[real(d.path)] = d
    if not docs:
        return []
    roots: List[Tuple[str, Path]] = []
    manual_readme = "\n".join(ln for ln in readme_body.split("\n") if not ln.startswith("  ") and not ln.startswith("- cases: "))
    roots.append((manual_readme, case))
    roots.append((todo_body, case))
    ph = phases_folder(case)
    if ph:
        for d in ph.docs:
            try:
                roots.append((d.path.read_text(encoding="utf-8", errors="ignore"), d.path.parent))
            except OSError:
                continue
    if journal is not None:
        evidence = "\n".join(ev.text + "\n" + "\n".join(ev.body) for e in journal.entries for ev in e.events
                             if ev.type in ("RESULT", "DECISION"))
        roots.append((evidence, case))
    live: set = set()
    frontier: List[Path] = []
    for text, base in roots:
        for t in _link_targets(text, base, case):
            if t in docs and t not in live:
                live.add(t)
                frontier.append(t)
    while frontier:  # a document that is alive keeps alive what it links to
        p = frontier.pop()
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for t in _link_targets(text, p.parent, case):
            if t in docs and t not in live:
                live.add(t)
                frontier.append(t)
    return [d.rel for p, d in sorted(docs.items(), key=lambda kv: kv[1].rel) if p not in live]


# ---- the report shown on every entry (P12) ------------------------------------------------------
def _touched(path: Path, since: float) -> bool:
    """Arrived or changed since: the content (mtime) or the place (ctime — a file moved in keeps its old mtime); for a
    link, the link itself as well as what it points at (a link made today to an old file arrived today)."""
    times = []
    for look in (path.lstat, path.stat):
        try:
            st = look()
        except OSError:
            return True
        times += [st.st_mtime, st.st_ctime]
    return max(times) >= since


def touched_since(folders: List[Folder], since: float) -> List[Folder]:
    """The folders as the work in flight sees them: the documents that arrived or changed since it began, and the folders
    they sit in or that took a file since (a folder's own ctime moves when a file enters it)."""
    out = []
    for f in folders:
        subs = touched_since(f.subs, since)
        docs = [d for d in f.docs if _touched(d.path, since)]
        if docs or subs or _touched(f.path, since):
            out.append(Folder(f.name, f.path, docs, subs, f.other, f.md_bytes))
    return out


def report(case: Path, root_mode: bool, readme_body: str, journal: Optional[grammar.Journal],
           links_lines: List[str], link_violations: Optional[list] = None, frozen: Optional[set] = None,
           full: bool = False, since: Optional[float] = None, held_back: Optional[list] = None,
           history: Optional[set] = None) -> List[str]:
    """Lines for the `## Order` block: each one names what is out of order and the command that
    puts it back. Empty list = everything in place. With `link_violations` (a list), broken links
    in README/TODO are collected there for `check` to report as violations (F16) instead. `frozen`: resolved paths of
    case files that are versioned proofs of done items — their line 2 is not asked to change (it would change the version
    an acceptance stands on); `done` says it while the edit is still cheap. `history`: those of them that are proofs of closed
phases — a file without a summary among them is left out on purpose, as `--adopt` leaves it (el carries a version only in
running phases). `full` (an `el order` asked for): every file of
    a counted line is named — the entry keeps the count and names the door (the polygon, 2026-11-06: «8 summary lines …
    +4» named four, nothing named the rest, and the agent rewrote every file by a script — two frozen proofs with them).
    `since` (the entry, `el readme`, the recitation): the files are checked as far as the work in flight touched them —
    the documents from before it are history, not reproached (the law has no retroactive force, P15); their number goes
    to `held_back`, and `el order` and `el check` still look at every file (a Codex long case, 2026-11-06: 17 s of 21 at
    every entry compared 2 400 archived documents, and 1 617 «add a summary» lines asked to rewrite accepted proofs)."""
    out: List[str] = []

    def names(items: List[str], shown: int = 4) -> str:
        if full or len(items) <= shown:
            return ", ".join(items)
        return ", ".join(items[:shown]) + f" … +{len(items) - shown} (each named: el order)"
    described: Dict[str, str] = {}
    for ln in links_lines:
        folder = folder_line(ln)
        if folder:
            described[folder[0]] = folder[1]
    listed = set(described)
    folders = content_folders(case, root_mode, listed)
    work = folders if since is None else touched_since(folders, since)
    if since is not None and held_back is not None:
        held_back.append(sum(len(f.all_docs()) for f in folders) - sum(len(f.all_docs()) for f in work))
    closed = grammar.is_closed(readme_body)
    if journal is not None and not closed:  # a closed case has no "now" to keep current
        key = anchor(readme_body)
        if key is None:
            if any(ev.type in ("RESULT", "PHASE") for e in journal.entries for ev in e.events):
                out.append("State has no `as of` anchor → rewrite it once: el readme set next \"…\" (sets the anchor)")
        else:
            n, r, p, s = stale(journal, key)
            if r or p or s:
                states = f", {s} accepted, sent back or cancelled" if s else ""
                out.append(f"State is behind: {n} journal entr{'y' if n == 1 else 'ies'} touched since as of {key[0]} {key[1]} "
                           f"({r} RESULT, {p} PHASE{states}) → el readme set next \"…\" · still true as it stands: el readme touch "
                           f"· or el readme --file {shlex.quote(os.path.relpath(case / 'README.md', os.getcwd()))}")  # from where el runs (r15)
    over = [d for f in work for d in f.all_docs() if d.summary and grammar.visible_len(d.summary) > SUMMARY_CHARS]
    long_ = [(d.rel, grammar.visible_len(d.summary)) for d in over if real(d.path) not in (frozen or set())]
    if long_:  # the limit asks the source to be rephrased; Links shows the summary whole (feedback 2026-09-25)
        held = len(over) - len(long_)
        out.append(f"{len(long_)} `summary:` line(s) over {SUMMARY_CHARS} chars — {names([f'{rel} ({n})' for rel, n in long_])} "
                   f"→ rephrase line 2 of each file, one by one: the one line a reader scans in Links (shown whole there, never "
                   f"cut)" + (f"; {held} more {'is a proof' if held == 1 else 'are proofs'} of done items with their version, "
                              f"left out on purpose — leave {'it' if held == 1 else 'them'}: an edit changes the version an "
                              f"acceptance stands on" if held else ""))
    missing = [d for f in work for d in f.all_docs() if not d.summary]
    kept = [d.rel for d in missing if real(d.path) in (history or set())]
    missing = [d for d in missing if real(d.path) not in (history or set())]
    links_has = described_in_links(case, root_mode, links_lines) if missing else set()
    held = {d.rel: links_door(case, d.rel) for d in missing
            if d.rel not in links_has and real(d.path) in (frozen or set())}
    unnamed = [rel for rel, door in held.items() if door is None]  # a running proof no Links line can name: its own
    missing = [d for d in missing if d.rel not in unnamed]          # aside, like history — no door that breaks the record
    if missing:  # each file gets the door that fixes it (feedback 2026-11-07: --adopt was offered for a file Links never
        #          described — «nothing to adopt», and the line stayed; a proof with its version was asked to edit line 2)
        adopt_ = [d.rel for d in missing if d.rel in links_has]
        named = [rel for rel, door in held.items() if door]
        plain = [d.rel for d in missing if d.rel not in links_has and d.rel not in held]
        doors = []
        if plain:
            doors.append(f"{names(plain)} → add `summary: one line` as line 2")
        if adopt_:
            doors.append(f"{names(adopt_)} → el order --adopt (writes the description Links has for "
                         f"{'it' if len(adopt_) == 1 else 'each'} as line 2)")
        if named:
            one = len(named) == 1
            doors.append(f"{names(named)} — {'a proof of a done item with its' if one else 'proofs of done items with their'} "
                         f"version, an edit by hand changes the version an acceptance stands on → describe "
                         f"{'it' if one else 'each'} in Links, then el order --adopt writes line 2 and keeps the version: "
                         f"{held[named[0]]}")
        if unnamed:  # Codex, 2026-11-07, round 4: the door «el mv it to a plain name» lost the proof — el's own links to such
            #          names are not read by every door yet; nothing is better than a door that breaks the record
            one = len(unnamed) == 1
            doors.append(f"{len(unnamed)} more {'is a proof' if one else 'are proofs'} of done items whose name no Links "
                         f"line el takes can carry ({names(unnamed)}), left as {'it is' if one else 'they are'} — a summary "
                         f"written by hand changes the version an acceptance stands on")
        if kept:  # history: the same aside the summary-length line has — said only beside a line that has a door
            doors.append(f"{len(kept)} more {'is a proof of a closed phase' if len(kept) == 1 else 'are proofs of closed phases'} with "
                         f"{'its' if len(kept) == 1 else 'their'} version, left out on purpose — leave "
                         f"{'it' if len(kept) == 1 else 'them'}: a summary written now changes the bytes an acceptance stood on")
        out.append(f"{len(missing)} file(s) without `summary:` — " + "; ".join(doors))
    bare = [f.name for f in work if not described.get(f.name, "") or described[f.name].startswith(PLACEHOLDER_FOLDER)]
    if len(bare) > COUNTED_AFTER:  # many of one kind: one line with the count (the live long case, 2026-11-05)
        door = next((d for d in map(folder_door, bare) if d), None)
        out.append(f"{len(bare)} folder(s) without a description — {names([n + '/' for n in bare])} → "
                   + (f"{door}, one per folder" if door else NO_FOLDER_DOOR))
    else:
        out += [f"folder {n}/ has no description → " + (folder_door(n) or NO_FOLDER_DOOR) for n in bare]
    for k in child_cases(case, root_mode):
        kind = child_status(k)[0]
        if kind == "broken":
            out.append(f"nested case {k.name}: README unparsable — it holds this case open (F18) → el --case {k.name} check")
        elif kind == "legacy":  # a case from before el: its own name and its own fix, never "broken" (2026-09-15)
            out.append(f"nested case {k.name}: from before el (never stamped, outside the grammar) — it holds this case open (F18) → el --case {k.name} migrate")
    pairs = duplicates(work)
    if len(pairs) > COUNTED_AFTER:  # 23 038 lines of pairs on a live long case (2026-11-05): a count, the strongest first
        if full:  # every file in a pair named once, with its strongest pair — every file, not every one of 23 038 pairs
            seen, cover = set(), []
            for a, b, x in pairs:
                if a not in seen or b not in seen:
                    cover.append((a, b, x))
                    seen.update((a, b))
            shown = ", ".join(f"{a} ≈ {b} ({int(x * 100)} %)" for a, b, x in cover)
            rest = f" — every file named with its strongest pair ({len(seen)} files)"
        else:
            shown = ", ".join(f"{a} ≈ {b} ({int(x * 100)} %)" for a, b, x in pairs[:3]) + f" … +{len(pairs) - 3} (each file named: el order)"
            rest = ""
        out.append(f"{len(pairs)} pair(s) of files share text verbatim{rest} — {shown} → relate each pair: link "
                   f"one from the other, saying in words how it differs · or merge them")
    else:
        for small, other, share in pairs:
            out.append(f"{small} ≈ {other}: {int(share * 100)} % of {small.rsplit('/', 1)[-1]}'s text is verbatim in "
                       f"{other.rsplit('/', 1)[-1]} → relate them: link one from the other, saying in words how it differs "
                       f"(«second run over [run 1](run-1.md): …») · or merge them")
    big = budgets(work)
    out.extend(big if len(big) <= COUNTED_AFTER or full else
               [f"{len(big)} file(s) over {FILE_WARN_BYTES // 1024} KB — {'; '.join(b.split(' → ')[0] for b in big[:3])} … "
                f"+{len(big) - 3} (each named: el order) → split each by summary or trim"])
    try:
        from . import store, stamp  # local: store imports order for the README render
        todo_body = stamp.split(store.read(case, "TODO.md"))[0]
    except Exception:  # noqa: BLE001 — no TODO, no links to check there
        todo_body = ""
    dead = unreferenced(case, folders, readme_body, todo_body, journal)  # alive through any document, old or new
    if since is not None:
        fresh = {d.rel for f in work for d in f.all_docs()}
        dead = [rel for rel in dead if rel in fresh]
    if dead:
        out.append(f"{len(dead)} file(s) nothing in the work points at — {names(dead)} → link it from an item, a phase file or a "
                   f"decision · park it: el mv <file> archive/ · or delete it (F21)")
    broken = broken_links(case, work, readme_body, todo_body, journal, since=since)
    if link_violations is not None:
        link_violations.extend(dict.fromkeys((f, t) for f, t in broken if f in ("README.md", "TODO.md")))
        broken = [(f, t) for f, t in broken if f not in ("README.md", "TODO.md")]
    if broken:
        pairs = list(dict.fromkeys(broken))  # five journal links to one gone file are one thing to fix
        gone = pairs[0][1]  # the doors carry a path of the list and run as printed (Codex, 76.5 r16: `el relink old none`)
        from . import commands  # local: commands imports order; the one owner of a word of a printed door (`=x` to zsh — r17)
        word = commands._dash(gone) + commands._door_word(gone)
        out.append(f"{len(broken)} broken link(s): {names([f'{f} → {commands._shown_rel(t)}' for f, t in pairs])} → fix the link, or move files with `el mv old new` (links follow); "
                   f"already moved without el: el relink {word} <where it is now> · gone for good or an example: el relink {word} none"
                   + (" — each path of the list the same way" if len(pairs) > 1 else ""))
    return out
