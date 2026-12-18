"""Grammars of the case files — rules F0–F13 of .cases/RULES.md as parsers.

Each parser returns a Result: a structured model plus `errors` (rule violations → the write
is refused, exit code 3) and `warnings` (thresholds crossed → the write passes with a notice).
Every finding names the rule it comes from, so `el` can print "F7 · line 14 · ..." and the
agent can look the rule up. Nothing here touches the filesystem.
"""
import re
from dataclasses import dataclass, field
from typing import Dict, Tuple, List, Optional

from . import stamp as stamp_mod

# ---- limits (F2, F4, F7, F13; owner decisions 2026-08-30) --------------------------------------
README_WARN_LINES, README_WARN_BYTES = 200, 8 * 1024
README_MAX_LINES, README_MAX_BYTES = 300, 12 * 1024
README_POINTER_CHARS = 150
# 200 since 0.20 (feedback 2026-09-09): a rollout through five environments × 17 steps plus 26 phase
# lines is 113 lines of structure, not water — at 100 the agent cancelled live phases to fit.
TODO_MAX_LINES = 300
# 100 since 0.21 (feedback 2026-09-09): a rollout step reads `<Env>: [<Block>] <Action> -> expect <Result>`
# — the expected result IS the checkable outcome F13 asks for, and 80 squeezed it to `ENABLED=1`;
# 100 plus the `  - [ ] NN.MM ` prefix still fits one terminal line of 120 columns.
# The owner's word 2026-09-15: 100 stays; an item over it is rephrased, not counted differently.
TODO_ITEM_CHARS = 100
# F22 — an item's pockets: `why:` (one), `note:` (several), each a pointer-sized line; the number is
# README's pointer-line limit — a note points at context, the context itself lives in a file.
POCKET_CHARS = README_POINTER_CHARS
EVENT_CHARS = 200
EVENT_WARN_CHARS = 180
EVENT_BODY_LINES = 5
BODY_WRAP = 160  # where el wraps an event's body; a link is never cut (1.68.0)

README_SECTIONS = ["Context", "State", "Decisions", "Problems", "Links"]
# The path (H11, the owner's word 2026-10-29 «README must become the map»): an optional section right after Context — what
# the case went through, in big strokes, each a line of the agent's words; el draws onto each line how many closed phases
# stand on it and links to them, and two lines of its own. README_ORDER is the order every README is read and written in.
README_OPTIONAL = {"Path": "Context"}  # an optional section → the one it stands right after
README_ORDER = ["Context", "Path", "State", "Decisions", "Problems", "Links"]
PATH_LINE_RE = re.compile(r"^- \*\*(.+?)\*\* — (.+)$")  # the agent's line: `- **Name** — what became true`
PATH_TAIL_RE = re.compile(r" · \d+ ✓(?: · \d+ ✗)?(?: · (?:\[[^\]]+\]\([^)\s]+\)|…))*$")  # el's tail on it (any target: mv rewrites it)
PATH_DRAWN = ("- ▶ now: ", "- on the path: ")  # el's own lines of the section
PATH_LINE_CHARS = 200  # the agent's words of a path line: past this a warning — a stroke is one claim, the story is a file
CLOSED_TALLY_RE = re.compile(r"(?: · acceptance: \d+ of \d+ done accepted.*| · closed by the owner: «.*»)$")  # el's tail on `closed:` (F23), not counted
STATE_OWNED = ("opened", "progress", "last", "as of", "ready", "closed", "waits for the owner")
DECISIONS_DRAWN_HEAD = "- from the journal, newest first — history, not the case's rules:"  # el's line in Decisions  # State lines el writes (F3): whole, not the agent's to shorten
JOURNAL_TYPES = {"PHASE", "DECISION", "PROBLEM", "RESULT"}
# The DECISIONs el writes itself that change the state of the work — an item accepted, sent back, cancelled, a phase's rest
# moved, a case cancelled. They make a State written before them stale like a RESULT does (the live run of 2026-10-29: eight
# acceptances left «next: a fresh session accepts 1.1–1.4…» in README, and Order said nothing — it counted RESULT and PHASE).
EL_STATE_RE = re.compile(r"^принято [\d., L]+: |^снято \d|^дело снято →|^остаток фазы \d+ → "
                         r"|^[\d.,L ]+ \S+ в работу — ")
# F20 (2026-09-14, the owner's word): a done item carries the KIND of its evidence — a closed list, on
# purpose. file = a thing in the case anyone can open · ref = a trace outside the case a person can
# check · run = a command and what came out, a machine can repeat · owner = the owner's word, the
# only word that counts (the agent writes the record, so its own word is not evidence — it leaves
# a file). A kind that is missing arrives through `el feedback`, not through a fifth spelling.
EVIDENCE_KINDS = ("file", "ref", "run", "owner")

TITLE_RE = re.compile(r"^# \S.*$")
ENTRY_RE = re.compile(r"^- (\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}) · (p\d+(?:\.\d+)?)$")
EVENT_RE = re.compile(r"^  (PHASE|DECISION|PROBLEM|RESULT|[A-Z]+) · (.+)$")
BODY_RE = re.compile(r"^    (.+)$")
PHASE_LINE_RE = re.compile(r"^- \[( |x|~)\] (\d+) (.+?)(?: — (.+))?$")  # `~` = paused for a detour (F26)
# F26 (the owner's word, 2026-10-06: «add a phase that goes before this one, and put the next on hold until we finish»): a
# phase in flight paused for another phase opened with --why — `[~] N Name — <goal> · [file] — hold: phase K Name — <why>`;
# the hold is el's line, it goes when K closes or is cancelled
PHASE_HOLD_SUFFIX = " — hold: "
PHASE_HOLD_FOR_RE = re.compile(r"^phase (\d+)\b")
PHASE_NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9-]*(?: [A-Za-z0-9-]+){0,2}$")  # F13: English, 1–3 words
ITEM_RE = re.compile(r"^  - \[( |x|~|/)\] (\d+)\.(\d+) (.+)$")  # `~` = on hold · `/` = done, awaiting acceptance (F23)
# F23 (a live report and the owner's word, 2026-09-25): in a case that asks two hands the mark is rendered from the item —
# `[/]` done by one hand and owed its acceptance (half of an x), `[x]` finished; the legend under the title says so
LEGEND = "> marks: [ ] open · [/] done, awaiting acceptance — el todo brief N.M · [x] finished · [~] on hold"
# F24 — the general list (the owner's word, 2026-09-25: «what is not for this phase goes to the general list; the next
# phase is formed from it»): a `## Later` section after the phases, one open line per thought with its own number for
# life and the date it was put there — the boundary counter reads it
LATER_HEAD = "## Later"
LATER_RE = re.compile(r"^  - \[ \] L(\d+) (.+)$")
SINCE_SUFFIX = " — since: "
# F25 (feedback and the owner's word, 2026-10-06): an item may hold sub-items N.M.K one level down — the probes of a
# question, the steps of a long item; deeper is a nested case. One pattern for every reference to an item.
ITEM_REF = r"\d+\.\d+(?:\.\d+)?"
AFTER_REF_RE = re.compile(ITEM_REF + r"|[A-Za-z0-9][\w-]*")  # F19: an item N.M, a sub-item N.M.K or a nested case name
# one grammar of a link for every counter and cutter: a name may hold one level of brackets (`[trace [prod]](…)`), a target
# one level of balanced parentheses and a title (`(docs/(prod).md "source, details")`) — CommonMark (Codex, 2026-10-05)
LINK_PATTERN = r"\[((?:[^\[\]]|\[[^\[\]]*\])*)\]\((?:[^()]|\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\))*\)"
LINK_RE = re.compile(LINK_PATTERN)
# a link's target as a path — no spaces, one level of balanced parentheses: the patterns that read or rewrite a target
# share it (feedback 2026-10-18: `app/(pages)/(private)/…/page.tsx`, a route folder, was cut at its first `)` in the
# brief and in check — a dozen patterns read `[^)]+` while LINK_PATTERN above knew the parentheses)
_ESC = r"\\(?:[()]|(?![()]))"  # a backslash takes the parenthesis after it: `Report\(draft\).pdf` (CommonMark; Codex, 76.3 r19)


def _balanced(char: str, deep: int = 3) -> str:
    """One piece of a target: a character, or parentheses that pair, three deep (`Report(May(draft)).pdf`; Codex, 76.3 r20)."""
    piece = char
    for _ in range(deep):
        piece = rf"{char}|\((?:{piece})*\)"
    return rf"(?:{piece})"


LINK_TARGET = _balanced(rf"[^()\s\\]|{_ESC}") + "+"
LINK_TARGET_SPACED = _balanced(rf"[^()\n\\]|{_ESC}") + "+"  # the same, where el reads its own links back: a file name may hold a space
# A link's destination as every door reads it — the counters, Order, mv, relink, rename, the rebase of a moved text
# (2026-12-17, L15 and L23: `done` wrote `[a b.md](ev/a b.md)`, Order read it back, and `el mv` said «no links pointed
# at it» — the rewriting doors read LINK_TARGET, which has no space). CommonMark's `<path>`, which may hold a space; a
# plain path with one level of balanced parentheses; either with a title after it (`"…"`, `'…'`, `(…)`); and el's own
# form of a name with a space, which every el since its first version writes and reads back — so el keeps writing it
# (a writer writes only what every el reads: an older el on another machine reads no `<…>` on a proof line).
# Which of these is a file is `order.link_parts`'s word: a space outside `<…>` names a file only where it looks like one.
# A link's name as every door reads it: one level of brackets inside (`[trace [prod]](…)`, `[approved [signed].txt](…)`,
# Next.js's `[id].tsx`) — the name el writes for a file is the file's name (2026-12-17, Codex, acceptance of 76: seven
# patterns read a name with no bracket, and a proof named `Report [signed].md` was dead to the closed phase's carry).
LINK_NAME = r"(?:[^\[\]\n]|\[[^\[\]\n]*\])*"
LINK_TITLE = r"""[ \t]+(?:"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*'|\((?:[^()\\\n]|\\.)*\))"""  # a backslash escapes (Codex, 76.3 r4)
LINK_QUOTED = r"""[ \t]+(?:"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*')"""  # a quoted title after el's spaced form: a lone `(` in it is
# the title's (`(Meeting Notes.pdf "Approved (draft")`; Codex, 76.3 r23)
LINK_ANGLE = r"<(?:[^<>\n\\]|\\(?:[<>]|(?![<>])))*>"  # `<path>`: a `>` in the name escaped, as CommonMark writes it (Codex, 76.3 r18)
LINK_DEST = rf"(?:{LINK_ANGLE}(?:{LINK_TITLE})?|{LINK_TARGET}(?:{LINK_TITLE})?|{LINK_TARGET_SPACED}{LINK_QUOTED}|{LINK_TARGET_SPACED})"  # one group: safe inside any pattern
# What a shell substitution leaves in a text argument — a write with one is refused (main.shell_trace), and a door el prints
# is printed only when its text has none (order.links_door, 2026-11-07: a folder `two  spaces/` got a door that was refused).
SHELL_TRACES = (
    (re.compile(r"\S  +\S"), "a double space"),
    # what a swallowed `$150.72` or `$12.345` leaves; a measure written `.0878` (WER, a ratio) is not money (the live
    # map, 2026-10-08: a digest line «WER .0878» was refused)
    (re.compile(r"(?:^|\s)\.\d{1,3}(?!\d)"), "an orphan decimal like `.72`"),  # `$12.345` leaves `.345` (Codex)
    # what a swallowed `$2–2,5` or `$2,5` leaves (a report, 2026-11-03: «дали $2–2,5 тыс.» landed as «дали –2,5 тыс.» in a
    # journal line no one can edit). Measured on 235 012 lines of live cases, 2026-11-05: a space, then `,` or `–` right
    # before a digit — 0 times; a hyphen there — 342 (`tail -4`, `-1px`), so a hyphen stays out: a trace el cannot tell
    (re.compile(r"(?:^|\s)[,–]\d"), "a dash or comma glued to a number like `–2,5`"),
    (re.compile(r"^\s"), "a leading space"),  # a trailing one is too often innocent (`"x " * n`) to refuse
)
EVIDENCE_RE = re.compile(r"^(.*) — (file|ref|run|owner)(?:: (.+))?$")  # the evidence suffix of a done item
# the 1.5.0–1.9.0 order: evidence after the date or dependency suffix → (line up to the suffix, the evidence tail)
OLD_TAIL_RE = re.compile(r"^(.* — (?:due: \d{4}-\d{2}-\d{2}|after: [^—]+?))( — (?:file|ref|run|owner)(?:: .+)?)$")


def split_evidence(text: str):
    """`text — file: [x](evidence/x.jpg)` → (text, "file", "[x](evidence/x.jpg)"); `text — owner` → (text, "owner", "");
    no suffix → (text, "", ""). The suffix is written by `el todo done` and read here — never typed."""
    m = EVIDENCE_RE.match(text)
    if not m:
        return text, "", ""
    return m.group(1).rstrip(), m.group(2), (m.group(3) or "").strip()


def state_section(readme: str) -> str:
    """The text of README's `## State` section — the only place el's own lines (`closed:`, `next:`, `as of:`) live."""
    m = re.search(r"^## State[ \t]*\n(.*?)(?=^## |\Z)", readme, re.M | re.S)
    return m.group(1) if m else ""


def is_closed(readme: str) -> bool:
    """A case is closed when its State says so — a Context or Decisions line that reads «closed: …» is the agent's text
    (Codex, 2026-10-05: one such bullet made an open case closed for the hand, the list and Order)."""
    return re.search(r"^- closed: ", state_section(readme), re.M) is not None


def visible_len(text: str) -> int:
    """Length as the reader sees it: markdown links `[name](path)` count as `name` (feedback 2026-09-01).
    Nothing else is exempt (the owner's word, 2026-09-15: a 103-char item with an endpoint path is
    rephrased — verb first, the path stays, the filler goes — not counted differently)."""
    return len(LINK_RE.sub(r"\1", text))
TOO_DEEP_RE = re.compile(r"^\s*- \[.\] \d+\.\d+\.\d+\.\d+")  # F25: a fourth level is a nested case
DEEP_ITEM_RE = re.compile(r"^\s*- \[.\] \d+\.\d+\.\d+ ")         # F25: N.M.K anywhere but under its item
# F25: a sub-item sits under its item four spaces in; `[-]` = cancelled and kept in sight with its reason — the paths a
# question closed are part of how it was answered (the owner's mockup, 2026-10-06)
SUB_ITEM_RE = re.compile(r"^    - \[( |x|~|/|-)\] (\d+)\.(\d+)\.(\d+) (.+)$")
CANCELLED_SUFFIX = " — cancelled: "
# F25: the tally of an item's sub-items, drawn by el at the end of the item line from the sub-items themselves
SUB_STATES = ("done", "cancelled", "on hold", "open")
TALLY_SUFFIX = " — sub-items: "
TALLY_RE = re.compile(r" — sub-items: \d+ (?:done|cancelled|on hold|open)(?: · \d+ (?:done|cancelled|on hold|open))*$")
# F6: `waits:` names a nested case by a link to its README (feedback 2026-09-30: a bare folder name did not click in the
# editor); the bare name el wrote before 1.31.0 is read as well and drawn as a link on the next write
WAITS_RE = re.compile(r"^  - waits: (?:\[[^\]\s]+\]\((?:\.cases/)?([^)\s/]+)/README\.md\)|([^\s\[]\S*))$")
# the State line el draws at a parent for every case its phases wait for (F6) — from `waits:`, never typed
DRAWN_WAIT_RE = re.compile(r"^- ждёт: \[([^\]\s]+)\]\((?:\.cases/)?\1/README\.md\)$")
PHASE_NOTE_RE = re.compile(r"^  - note: (.+)$")                      # F22: a note under a phase line
POCKET_RE = re.compile(r"^    - (why|note|expect|result|fact|done|accepted):(?: (.+))?$")  # F22: an item's pockets; F23: done · accepted
EVIDENCE_LINE_RE = re.compile(r"^(?:    |      )- (file|ref|run|owner)(?:: (.+))?$")  # F20: one line per proof
# L8 (feedback and the owner's word, 2026-10-02): a file proof of the case carries the version it was done against —
# `- file: [note.txt](docs/note.txt) · #1a2b3c4d`, the first 8 hex of the sha256 of its content, written by `done` only
FINGERPRINT_RE = re.compile(r"^(.*\S) · #([0-9a-f]{8})$")


def split_fingerprint(proof: str):
    """`[x](docs/x.txt) · #1a2b3c4d` → ("[x](docs/x.txt)", "1a2b3c4d"); a proof without one → (proof, "")."""
    m = FINGERPRINT_RE.match(proof)
    return (m.group(1), m.group(2)) if m else (proof, "")
# L8: `done:` exactly as el writes it — one regex for the door and for reading, so they cannot disagree on the session
# (Codex, 2026-10-05); no part holds `·` (store.clean_part), a repair's carrier is the only tail
_SIGN = r"[^·]+? · [^·]+? · session [^\s·]+"
SIGN_LINE_RE = re.compile(rf"^(?P<who>[^·]+?) · (?P<model>[^·]+?) · session (?P<sid>[^\s·]+) · \d{{4}}-\d{{2}}-\d{{2}}"
                          rf"(?: · carried after a cut-off close by {_SIGN})?$")
POCKET_KINDS = ("why", "note", "expect", "result", "fact")  # the agent's pockets; `accepted:` is el's (F23)
# F22 `expect:` — what done will look like, written BEFORE the work; the proofs it names stand in brackets,
# `[file: docs/x.md] [run: k6 → p95] [owner]`, so `done` can hold the record to its own promise.
EXPECT_SLOT_RE = re.compile(r"\[(file|ref|run|owner)(?::\s*([^\]]*))?\]")
# The door of an `expect:` line stays as strict as every el before 1.89.0 reads it (F22 there refuses any lowercase
# `[word]` that is no kind): a TODO with `[id]` in an expect line is unparsable to an older el on another machine, and
# its writes are refused or rebuilt (Codex, 2026-11-30: the Cyrillic phase name went into .recover.md the same way).
# A goal and a Context line take brackets as text (`unknown_slot`) — older el never reads slots there.
EXPECT_DOOR_SLOT_RE = re.compile(r"\[([a-z][a-z-]*)(?::[^\]]*)?\]")
CODE_SPAN_RE = re.compile(r"(?<![`\\])(`+)(?!`).*?(?<!`)\1(?!`)")  # CommonMark: a whole, unescaped run opens; as long a run closes
REF_LINK_RE = re.compile(r"\[[^\]]*\]\[[^\]]*\]")  # `[owner][signer]` — a reference link names its target elsewhere
PROMISE_WORD_RE = re.compile(r"\[([A-Za-z][\w-]*):[^\]]*\]")  # `[word: …]` — the shape of a promise of a kind


def promise_slots(line: str, pattern) -> List["re.Match"]:
    """The bracketed slots of a line that are promises: not inside a code span (`` `[run: x]` `` quotes syntax) and not a
    link's name (`[owner](https://…)`) — while a code span INSIDE a slot (``[run: `make test` → OK]``) is part of it
    (Codex, 2026-10-05)."""
    quoted = [(m.start(), m.end()) for rx in (CODE_SPAN_RE, LINK_RE, REF_LINK_RE) for m in rx.finditer(line)]
    return [m for m in pattern.finditer(line) if not any(a <= m.start() < b and m.end() <= b for a, b in quoted)]


def unknown_slot(text: str) -> Optional[str]:
    """The first `[word: …]` of a goal, an `expect:` or a Context line whose word is no kind of proof — one reader for
    every door that holds a promise (a wall report, 2026-11-30: the goal `Wire studies/[id]/page.tsx [run: jest]` was
    refused for `[id…]`, a Next.js route folder; the Context door had stopped reading `[docs]` as a slot on 2026-10-05,
    the goal and expect doors had not — a fix at one door). A bracketed word without a colon is text unless it is a kind
    itself (`[owner]`, `[run]`); a kind is lowercase, and `[Run: …]` is named so the agent writes `[run: …]`."""
    for m in promise_slots(text, PROMISE_WORD_RE):
        if m.group(1) not in EVIDENCE_KINDS:
            return m.group(1)
    return None


def expected_kinds(expect: str):
    """The proof placeholders of an `expect:` line: [(kind, what), …]."""
    return [(m.group(1), (m.group(2) or "").strip()) for m in EXPECT_SLOT_RE.finditer(expect)]


FORK_GAP_RE = re.compile(r"\s*\|\s*")


def fork_groups(text: str, matches) -> List[List[int]]:
    """Slot matches grouped into promises: slots joined by `|` and nothing else are one fork — `[file: photo] | [ref: claim]`
    is kept by either side (the owner's word, 2026-10-09: «A or B always has a point where it is decided — hold that
    point»); every other slot is a promise of its own."""
    groups: List[List[int]] = []
    for i, m in enumerate(matches):
        if i and FORK_GAP_RE.fullmatch(text[matches[i - 1].end():m.start()]):
            groups[-1].append(i)
        else:
            groups.append([i])
    return groups


def promise_groups(text: str) -> List[List[Tuple[str, str]]]:
    """The promises of a goal as written: [[(kind, what)], [(kind, what), (kind, what)], …] — a fork has two sides or more."""
    ms = list(EXPECT_SLOT_RE.finditer(text))
    return [[(ms[i].group(1), (ms[i].group(2) or "").strip()) for i in g] for g in fork_groups(text, ms)]
SECTION_RE = re.compile(r"^## (.+)$")
PHASE_TITLE_RE = re.compile(r"^# Phase (\d+) — (.+)$")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
CHECKBOX_RE = re.compile(r"^\s*- \[( |x)\] ")


@dataclass
class Finding:
    rule: str
    line: int  # 1-based; 0 = whole file
    message: str

    def __str__(self):
        where = f"line {self.line}" if self.line else "file"
        return f"{self.rule} · {where} · {self.message}"


@dataclass
class Result:
    title: Optional[str] = None
    stamp: Optional[str] = None
    stamp_state: str = "missing"  # ok | missing | not-last | mismatch
    errors: List[Finding] = field(default_factory=list)
    warnings: List[Finding] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    def error(self, rule, line, message):
        self.errors.append(Finding(rule, line, message))

    def warn(self, rule, line, message):
        self.warnings.append(Finding(rule, line, message))


# ---- common: title + stamp (F0, S1) ------------------------------------------------------------
def _frame(text: str, result: Result):
    """Check first line (title) and last line (stamp); return body lines without the stamp."""
    body, found = stamp_mod.split(text)
    ok, state = stamp_mod.verify(text)
    result.stamp, result.stamp_state = found, state
    lines = body.split("\n")
    if lines and lines[-1] == "":
        lines = lines[:-1]
    if not lines or not TITLE_RE.match(lines[0]):
        result.error("F0", 1, "first line must be a title: `# <Title>`")
    else:
        result.title = lines[0][2:].strip()
    return lines


# ---- JOURNAL (F7, F8, F9, P5) ------------------------------------------------------------------
@dataclass
class Event:
    type: str
    text: str
    line: int
    body: List[str] = field(default_factory=list)


@dataclass
class Entry:
    date: str
    time: str
    phase: str
    line: int
    events: List[Event] = field(default_factory=list)


@dataclass
class Journal(Result):
    entries: List[Entry] = field(default_factory=list)

    def phases_with_result(self):
        return {e.phase for e in self.entries for ev in e.events if ev.type == "RESULT"}

    def last(self, n: int):
        return self.entries[:n]

    def newest_first(self):
        """Every event, newest first: entries run newest first and events inside an entry are appended in write order
        (feedback 2026-10-05: three readers took the first event of an entry for its newest)."""
        for e in self.entries:
            yield from reversed(e.events)


CUT_TARGET_RE = re.compile(r"\]\([^)\s]*$")  # ends inside a link's target


def cut_by_el(piece: str, joined: str) -> bool:
    """A body line el cut inside a link before 1.68.0 (feedback 2026-10-15: `done` with an 85-char file name — the journal
    wrapped `(evidence/…_zoom` and `.pdf)` onto two lines, the link died, and mv, relink and Order could no longer see it):
    exactly BODY_WRAP chars, no space — a hard cut — and the text so far ends inside a link's target. Its tail is the next
    body line, sewn back without a space: el reads what it once wrote (2026-09-22), and the next write redraws it whole."""
    return len(piece) == BODY_WRAP and " " not in piece and CUT_TARGET_RE.search(joined) is not None


def mend_cuts(text: str) -> str:
    """The journal's text with every link el once cut (`cut_by_el`) sewn back onto one body line."""
    lines, out, sew = text.split("\n"), [], False
    for ln in lines:
        m = BODY_RE.match(ln)
        if m and sew and out:
            out[-1] += m.group(1)
            sew = cut_by_el(m.group(1), out[-1][4:])
            continue
        out.append(ln)
        sew = bool(m) and cut_by_el(m.group(1), m.group(1))
    return "\n".join(out)


def parse_journal(text: str) -> Journal:
    r = Journal()
    lines = _frame(text, r)
    entry, event, prev_key = None, None, None
    sew = False  # the body line above is a link el cut before 1.68.0: this one is its tail
    for i, raw in enumerate(lines[1:], start=2):
        if raw.strip() == "":
            continue
        m = ENTRY_RE.match(raw)
        if m:
            date, time, phase = m.groups()
            key = (date, time)
            if prev_key is not None and key > prev_key:
                r.error("F7", i, f"entries must be newest first: {date} {time} comes after an older entry")
            prev_key = key
            if entry is not None and not entry.events:
                r.error("F7", entry.line, "entry has no event lines under it")
            entry = Entry(date, time, phase, i)
            r.entries.append(entry)
            event, sew = None, False
            continue
        m = EVENT_RE.match(raw)
        if m:
            if entry is None:
                r.error("F7", i, "event line before any entry header")
                continue
            typ, txt = m.groups()
            if typ not in JOURNAL_TYPES:
                r.error("F8", i, f"unknown event type `{typ}`; allowed: PHASE · DECISION · PROBLEM · RESULT")
            n = len(raw.strip())
            if n > EVENT_CHARS:
                r.error("F7", i, f"event line is {n} chars, limit {EVENT_CHARS}: move details into a body line")
            # «close to the limit» (soft, EVENT_WARN_CHARS) is said once, by `el log`, for the line just written —
            # not by the parser on history: 46 of 66 check warnings were old lines nobody would touch (2026-09-17)
            event, sew = Event(typ, txt, i), False
            entry.events.append(event)
            continue
        m = BODY_RE.match(raw)
        if m:
            if event is None:
                r.error("F7", i, "body line without an event above it")
                continue
            piece = m.group(1)
            if sew:
                event.body[-1] += piece
            else:
                event.body.append(piece)
                if len(event.body) > EVENT_BODY_LINES:
                    r.error("F7", i, f"event body longer than {EVENT_BODY_LINES} lines")
            sew = cut_by_el(piece, event.body[-1])
            continue
        r.error("F7", i, "unparsable line: expected `- YYYY-MM-DD HH:MM · pN`, `  TYPE · text` or `    body`")
    if entry is not None and not entry.events:
        r.error("F7", entry.line, "entry has no event lines under it")
    return r


# ---- TODO (F4, F5, F6, F13) ---------------------------------------------------------------------
@dataclass
class Item:
    n: int
    m: int
    done: bool
    text: str
    line: int
    held: bool = False
    hold_reason: str = ""
    due: str = ""        # YYYY-MM-DD from the `— due: …` suffix; the tool counts dates it can parse
    after: List[str] = field(default_factory=list)  # F19: `— after: N.M, case` — what must end first
    # F22 — the pockets under the item, one line each, rendered in this order: why · note… · result
    why: str = ""                       # what the item is for — the owner's words, one line
    notes: List[str] = field(default_factory=list)   # constraints, who to call, what to bring, a link to a document
    expect: str = ""                    # what done will look like, with proof placeholders `[kind: what]` — before the work
    result: str = ""                    # what came out — written by `done` only
    fact: str = ""                      # what is now KNOWN (the owner's word, 2026-09-17): expected while the item is open,
                                        # established once it is done; the fact chain is made of these lines only
    # F20 — the evidence of a done item: (kind, proof) per line, kinds file · ref · run · owner; several allowed.
    # An item ticked before 1.5.0 has none ("untyped"); an item done before 1.10.0 carried one as a tail.
    evidence: List[Tuple[str, str]] = field(default_factory=list)
    # F23 — who accepted the done item and from which session: `codex · another session · 2026-09-25` — written by
    # `el todo accept` only (the owner's word, 2026-09-25: done by one hand, accepted by another); `reopen` clears it
    accepted: str = ""
    since: str = ""  # F24: a Later line only — the date it was put into the general list (written by el)
    # L4 (a live wall, 2026-09-30): the command that tells whether the wait is over — `— check: …` after the hold reason;
    # el never runs it (the owner's word, 2026-09-22), the entry names it; it lives and goes with the hold. Last field:
    # items are built positionally
    hold_check: str = ""
    # L8 (the owner's word, 2026-10-05: «provider, model and number»): who did it — `Anthropic Claude Code · Opus 5.5 ·
    # session 70cc2077 · 2026-10-05`, written by `done` on the item itself, so who did it is read, not guessed from the journal
    done_by: str = ""
    # F25 (feedback and the owner's word, 2026-10-06): sub-items N.M.K, one level down. A sub-item is an Item with
    # `k` set (its n and m are its parent's); `subs` holds them in the order TODO shows. A cancelled sub-item stays in
    # sight with its reason — the paths the item closed are part of how it ended — while a cancelled item leaves TODO.
    k: int = 0
    subs: List["Item"] = field(default_factory=list)
    cancelled: bool = False
    cancel_reason: str = ""
    # the owner's word, 2026-12-18: an accepted item of a running phase keeps its line, result and fact in TODO — its why,
    # notes and expect stand in the phase file under `## Accepted items`; read from there, they come with this mark
    folded: bool = False
    kept: bool = False  # accepted by an el before 1.96.0, its pockets still in TODO: they stay until `el todo fold` (P15)

    @property
    def ref(self) -> str:
        """`N.M` — or `N.M.K` for a sub-item; the one spelling of an item's number everywhere el prints it."""
        return f"{self.n}.{self.m}.{self.k}" if self.k else f"{self.n}.{self.m}"

    @property
    def ended(self) -> bool:
        """Done or cancelled — one of the two ends of a branch; an item held or open has not ended."""
        return self.done or self.cancelled

    def open_subs(self) -> List["Item"]:
        return [s for s in self.subs if not s.ended]

    @property
    def kind(self) -> str:
        """The first kind — for counts and old call sites; the full list is `evidence`."""
        return self.evidence[0][0] if self.evidence else ""

    @property
    def proof(self) -> str:
        return self.evidence[0][1] if self.evidence else ""


@dataclass
class Phase:
    n: int
    name: str
    done: bool
    line: int
    summary: Optional[str] = None
    items: List[Item] = field(default_factory=list)
    waits: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)  # F22: notes parked under a planned or open phase
    held: bool = False      # F26: paused for a detour — opened, not in flight
    hold_reason: str = ""   # `phase K Name — why`, as el writes it

    def held_for(self) -> Optional[int]:
        """The phase this one is paused for — read from el's own hold line; None when not held or written otherwise."""
        m = PHASE_HOLD_FOR_RE.match(self.hold_reason) if self.held else None
        return int(m.group(1)) if m else None


def flat(items: List[Item], cancelled: bool = False) -> List[Item]:
    """Items with their sub-items right after each (F25) — every node a gate or a count must see. A cancelled sub-item
    is left out unless asked for: like a cancelled item it is gone from the work, it only stays in sight."""
    return [x for it in items for x in [it] + [s for s in it.subs if cancelled or not s.cancelled]]


@dataclass
class Todo(Result):
    phases: List[Phase] = field(default_factory=list)
    later: List[Item] = field(default_factory=list)  # F24: the general list — items with no phase yet, n = 0, `Lm`
    unfolded: Optional[Dict[int, List[str]]] = None  # phase → the items whose pockets were read from its file; None — not read
    making_room: bool = False  # `el todo fold`: the lines it frees are for the write that asked, not for pockets that wait

    def phase(self, n: int):
        return next((p for p in self.phases if p.n == n), None)

    def closed(self):
        return {p.n for p in self.phases if p.done}

    def current(self):
        return next((p for p in self.phases if not p.done), None)


RENDERED_LINE_RE = re.compile(r"^(?: {4}| {6}| {8})- (?:(?:result|done|accepted):|(?:file|ref|run|owner)\b)")
CLOSED_PHASE_LINE_RE = re.compile(r"^- \[x\] \d+ ")  # el's line: written by `phase close` / `cancel`, no door shortens it


def todo_lines(text_lines: List[str]) -> Tuple[int, int, List[Tuple[str, int]]]:
    """F4's count of TODO: (lines of the agent's text, lines el renders, [(block, its lines of the agent's text)]). The agent
    writes phase and item lines, notes, why, waits. el renders what `done` and `close` write — `result:` and the proofs under
    it, the signatures, the line of a closed phase (its result, acceptance, date and link, one line, no items under it) —
    named, not counted: the agent cannot shorten them (two live reports, 2026-10-27 and 10-28: 194 closed phases took the
    200 lines, and a done of the open phase was refused over history)."""
    own, rendered, blocks, key = 0, 0, {}, ""
    for ln in text_lines:
        if RENDERED_LINE_RE.match(ln) or ln == LEGEND or CLOSED_PHASE_LINE_RE.match(ln):
            rendered += 1
            continue
        own += 1
        m = PHASE_LINE_RE.match(ln)
        if m:
            key = f"phase {m.group(2)} {m.group(3).strip()}"
        elif ln.strip() == LATER_HEAD:
            key = "Later"
        if key and ln.strip():
            blocks[key] = blocks.get(key, 0) + 1
    return own, rendered, sorted(blocks.items(), key=lambda kv: -kv[1])


OWN_POCKET_RE = re.compile(r"^ {4}(?: {2})?- (?:why|note|expect): ")  # the pockets `el todo fold` carries to the phase file

ROOM_SEP = " — make room where they are: "  # F4's doors follow it; a refused write names them from the file as saved


RULE_TWO_HANDS_RE = re.compile(r"^\s*- rule:\s*two\s+hands\b", re.M | re.I)  # the name as commands._rule_key reads it


def two_hands(readme_body: str) -> bool:
    """The case rule «two hands» — a Context line `- rule: two hands …`: a done item is finished once another hand accepts it."""
    return RULE_TWO_HANDS_RE.search(readme_body) is not None


def foldable(text_lines: List[str], hands: bool = False) -> Tuple[int, int]:
    """What `el todo fold` takes from TODO as it stands: (items, lines) — the why, notes and expect of a finished item, or a
    cancelled sub-item, of a phase that has its file. Finished: done, and accepted where the case asks two hands — by its own
    `accepted:` line, not by its mark: the rule may have come after the mark was drawn (Codex, 77.3 r3)."""
    items, item, running = [], None, False
    for ln in text_lines:
        m, p = ITEM_RE.match(ln) or SUB_ITEM_RE.match(ln), PHASE_LINE_RE.match(ln)
        if p or ln.strip() == LATER_HEAD:
            own_file = p and re.search(rf"\[phases/{p.group(2)}-[^\]]*\.md\]\(phases/{p.group(2)}-", ln)  # a plan has none, whatever
            running, item = bool(own_file) and p.group(1) != "x", None  # its goal links to (Codex, 77.3 r2)
        elif m:
            item = [m.group(1), 0, False]
            items += [item] if running else []
        elif item and OWN_POCKET_RE.match(ln):
            item[1] += 1
        elif item and re.match(r" {4}(?: {2})?- accepted: ", ln):
            item[2] = True
    held = [n for mark, n, accepted in items if n and (mark == "-" or mark == "x" and (accepted or not hands))]
    return len(held), sum(held)


def make_room(text_lines: List[str], need: int = 0, hands: bool = False) -> str:
    """The doors that free lines of TODO, each one that does (the radio, Codex #238, 2026-11-12: the F4 refusal said «a
    pocket that holds a story points at a file instead» — a note rewritten as a link is still one line, so the door freed
    none, and the open phase could not close yet). Notes free lines only folded: the node that holds the most notes —
    item, sub-item, Later line or phase — is named with the one note kept as the link and note 2 dropped until one is left.
    Read from TODO as saved, never from the write refused: a door names only what is on disk (the acceptor's rounds,
    2026-11-18: «holds 7 notes» and `--drop 7` over six saved; an item added with three notes and refused was named as
    the node to fold) — store.write puts these doors from the saved file into a refused write's F4. A phase that holds
    the lines folds them when it closes — said in words: el cannot know
    that it has ended, and an item nobody needs is the agent's call, so neither is printed as a command."""
    counts, ref, pocket = {}, "", ""
    ended, held = foldable(text_lines, hands)
    for ln in text_lines:
        m = ITEM_RE.match(ln) or SUB_ITEM_RE.match(ln)
        if m:
            ref = ".".join(g for g in m.groups()[1:-1])
            pocket = "    - note: " if ITEM_RE.match(ln) else "      - note: "
        elif LATER_RE.match(ln):
            ref, pocket = f"L{LATER_RE.match(ln).group(1)}", "    - note: "
        elif PHASE_LINE_RE.match(ln):
            ref, pocket = f"phase {PHASE_LINE_RE.match(ln).group(2)}", "  - note: "
        elif ln.strip() == LATER_HEAD:
            ref = ""
        elif ref and ln.startswith(pocket):
            counts[ref] = counts.get(ref, 0) + 1
    heavy, n = max(counts.items(), key=lambda kv: kv[1], default=("", 0))
    doors = []
    if held:
        short = f" — it frees {held} of the {need} lines this write is over by" if need > held else ""
        doors.append(f"{ended} finished item(s) hold {held} lines of why, notes and expect — el todo fold: they go to the phase "
                     f"file, TODO keeps each item's line, result and fact{short}")
    if need > held:  # the write itself may ask for less (Codex, 77.3: an item with why and expect over one free line)
        doors.append("each why, note and expect of a new item is a line of its own: the item alone takes one")
    if n >= 2:
        cmd = f"el phase note {heavy.split()[1]}" if heavy.startswith("phase ") else f"el todo note {heavy}"
        doors.append(f"{heavy} holds the most notes — put their text in one file of the case, keep note 1 as its link: "
                     f"{cmd} --edit 1 \"[name](docs/x.md)\" — then drop note 2 until one is left: {cmd} --drop 2 (once per "
                     f"other note; the notes after it move up) — each note dropped frees a line, a note rewritten as a link "
                     f"frees none")
    _, _, blocks = todo_lines(text_lines)
    phase = next(((k, v) for k, v in blocks if k.startswith("phase ")), None)
    if phase:
        doors.append(f"{phase[0]} holds {phase[1]} of them: when it closes, its items fold into its file")
    doors.append("an item nobody needs ends with its reason (el help cancel)")
    return " · ".join(doors)


def parse_todo(text: str) -> Todo:
    r = Todo()
    lines = _frame(text, r)
    own, rendered, blocks = todo_lines(lines)
    if own > TODO_MAX_LINES:
        aside = f" (plus {rendered} lines el renders — results, proofs, signatures, closed phases — not counted)" if rendered else ""
        held = " · ".join(f"{k}: {v}" for k, v in blocks[:4])
        r.error("F4", 0, f"TODO is {own} lines of your text, limit {TODO_MAX_LINES}{aside} — it counts lines, not characters: "
                         f"shorter words free none" + (f"; they are {held}" if held else "")
                + ROOM_SEP + make_room(lines, own - TODO_MAX_LINES))
    phase, item, seen = None, None, set()
    sub: Optional[Item] = None  # F25: the sub-item whose lines are being read — they sit two spaces deeper than an item's
    in_result = False  # after `    - result:` the evidence nests one level deeper
    in_later, later_seen = False, set()  # F24: after `## Later` only Later lines and their pockets

    def finish(it: Optional[Item]):
        """The item's lines are all read. A done item with no proof line under it may carry the tail form
        of 1.5.0–1.9.0 (`text — kind: proof`): split it now — not at the item line, where a text that merely
        ends in «— file» (found in the tool's own case, 2026-09-15) would be mistaken for evidence once
        its proofs had moved to their own lines. The tail is outside the F13 count, the text is not."""
        if it is None:
            return
        if it.done and not it.evidence:
            txt, kind, proof = split_evidence(it.text)
            if kind:
                it.text = txt
                it.evidence.append((kind, proof))
        if visible_len(it.text) > TODO_ITEM_CHARS:
            r.error("F13", it.line, f"item {it.ref} text is {visible_len(it.text)} visible chars, limit {TODO_ITEM_CHARS}")
        if it.done and it.open_subs():  # F25: a parent is assembled from its children — never done over an open one
            r.error("F25", it.line, f"item {it.ref} is done over open sub-item(s) {', '.join(x.ref for x in it.open_subs())} — "
                                    f"end each (done · cancel) or reopen {it.ref}")

    def suffixes(txt: str, mark: str, ref: str, i: int):
        """The suffixes el keeps outside the F13 count, read off the end of an item or sub-item line:
        `— after: …` · `— due: …` · `— hold: … — check: …` → (text, hold reason, check, due, after)."""
        reason, check, due = "", "", ""
        if mark == "~" and " — hold: " in txt:
            txt, reason = txt.rsplit(" — hold: ", 1)
            if " — check:" in reason:  # without the trailing space: a line cut at the end still shows its empty check
                reason, check = (x.strip() for x in reason.rsplit(" — check:", 1))
                if not check:
                    r.error("F4", i, f"item {ref}: `check:` is empty — the command that tells the wait is over, or no `— check:` at all")
        # 1.5.0–1.9.0 appended the evidence tail AFTER the date or dependency (`… — due: D — file: [x](p)`):
        # a line el wrote is a line el reads (feedback 2026-09-22: one such line made the whole TODO
        # unwritable). The tail goes back onto the text, and finish() splits it as evidence.
        tail = ""
        if mark in ("x", "/"):
            mt = OLD_TAIL_RE.match(txt)
            if mt:
                txt, tail = mt.group(1), mt.group(2)
        if " — due: " in txt:
            txt, due = txt.rsplit(" — due: ", 1)
            due = due.strip()
            if not DATE_RE.fullmatch(due):
                r.error("F4", i, f"item {ref}: `due:` must be YYYY-MM-DD, got `{due}`")
        after: List[str] = []
        if " — after: " in txt:
            txt, refs = txt.rsplit(" — after: ", 1)
            after = [x.strip() for x in refs.split(",") if x.strip()]
            for a in after:
                if not AFTER_REF_RE.fullmatch(a):
                    r.error("F19", i, f"item {ref}: `after:` expects N.M, N.M.K or a case name, got `{a}`")
        return txt + tail, reason, check, due, after

    def attach(raw: str, node: Optional[Item], i: int) -> bool:
        """A pocket or a proof line under `node` (F20 · F22 · F23), written as under an item: a sub-item's lines are
        handed over two spaces shallower. False when the line is neither."""
        nonlocal in_result
        m = EVIDENCE_LINE_RE.match(raw)
        if m and node is not None and (in_result or raw.startswith("    - ")):
            # F20: a proof line — `- file: [x](path)` · `- ref: …` · `- run: cmd → out` · `- owner`; only under a done item
            kind, proof = m.group(1), (m.group(2) or "").strip()
            if not node.done:
                r.error("F20", i, f"item {node.ref} is open and carries evidence `{kind}` — evidence comes with `done`, or the tick is missing")
            elif kind == "owner" and proof:
                r.error("F20", i, f"item {node.ref}: `owner` carries no value — the outcome is the owner's word")
            elif kind != "owner" and not proof:
                r.error("F20", i, f"item {node.ref}: `{kind}:` needs its proof")
            node.evidence.append((kind, proof))
            return True
        m = POCKET_RE.match(raw)
        if not m:
            return False
        if node is None:
            r.error("F22", i, f"`{m.group(1)}:` under no item — a pocket line belongs under `  - [ ] N.M …`")
            return True
        pocket, val = m.group(1), (m.group(2) or "").strip()
        if pocket == "done":  # L8: el's line, the doer's signature, written by `el todo done` only
            if not SIGN_LINE_RE.match(val):
                r.error("F23", i, f"item {node.ref}: `done:` is not the line el writes — `<provider tool> · <model> · session <id> · "
                                  f"<date>`; el writes it at done, nobody types it")
            if not node.done:
                r.error("F23", i, f"item {node.ref} is open and carries `done:` — the signature comes with `done`, or the tick is missing")
            if node.done_by:
                r.error("F23", i, f"item {node.ref} has two `done:` lines — one doer per tick, the journal keeps the rest")
            node.done_by, in_result = val, False
            return True
        if pocket == "accepted":  # F23: el's line, written by `el todo accept` over a done item only
            if not node.done:
                r.error("F23", i, f"item {node.ref} is open and carries `accepted:` — only a done item is accepted, "
                                  f"or the tick is missing")
            if node.accepted:
                r.error("F23", i, f"item {node.ref} has two `accepted:` lines — one acceptance per item, the journal keeps the rest")
            node.accepted, in_result = val, False
            return True
        if pocket == "result":
            if not node.done:
                r.error("F20", i, f"item {node.ref} is open and carries `result:` — the result comes with `done`, or the tick is missing")
            if node.result:
                r.error("F22", i, f"item {node.ref} has two `result:` lines — one result per item, several proofs under it")
            node.result, in_result = val, True
            return True
        in_result = False
        if not val:
            r.error("F22", i, f"item {node.ref}: `{pocket}:` is empty")
        elif visible_len(val) > POCKET_CHARS:
            r.error("F22", i, f"item {node.ref}: `{pocket}:` is {visible_len(val)} visible chars, limit {POCKET_CHARS} — "
                              f"a pocket points at context; the context itself goes to a file, linked")
        if pocket == "why":
            if node.why:
                r.error("F22", i, f"item {node.ref} has two `why:` lines — one why per item; the rest are notes")
            node.why = val
        elif pocket == "fact":
            if node.fact:
                r.error("F22", i, f"item {node.ref} has two `fact:` lines — one fact per item")
            node.fact = val
        elif pocket == "expect":
            if node.expect:
                r.error("F22", i, f"item {node.ref} has two `expect:` lines — one expectation per item, several proofs inside it")
            bad = unknown_slot(val)
            if bad is not None:
                r.error("F22", i, f"item {node.ref}: `[{bad}: …]` is not a kind of proof — "
                                  f"placeholders are [file: …] [ref: …] [run: …] [owner]")
            node.expect = val
        else:
            node.notes.append(val)
        return True

    for i, raw in enumerate(lines[1:], start=2):
        if raw.strip() == "":
            continue
        if TOO_DEEP_RE.match(raw):
            r.error("F25", i, "no items deeper than N.M.K — a fourth level is a nested case: el spawn \"name\" --goal \"…\"")
            continue
        if raw == LEGEND and phase is None and not in_later:  # el's legend of the marks (F23): rendered, not the agent's
            continue
        if raw == LATER_HEAD:
            if in_later:
                r.error("F24", i, "`## Later` appears twice")
            finish(item)
            in_later, phase, item, sub, in_result = True, None, None, None, False
            continue
        m = LATER_RE.match(raw)
        if m and in_later:
            finish(item)
            k, txt = int(m.group(1)), m.group(2).strip()
            since = ""
            if SINCE_SUFFIX in txt:
                txt, since = txt.rsplit(SINCE_SUFFIX, 1)
                since = since.strip()
                if not DATE_RE.fullmatch(since):
                    r.error("F24", i, f"L{k}: `since:` must be YYYY-MM-DD, got `{since}`")
            if k in later_seen:
                r.error("F24", i, f"L{k} appears twice")
            later_seen.add(k)
            item, sub, in_result = Item(0, k, False, txt.strip(), i), None, False
            item.since = since
            r.later.append(item)
            continue
        m = SUB_ITEM_RE.match(raw)
        if m:
            mark, n, mm, k, txt = m.group(1), int(m.group(2)), int(m.group(3)), int(m.group(4)), m.group(5).strip()
            ref = f"{n}.{mm}.{k}"
            if in_later:
                r.error("F25", i, f"sub-item {ref} in `## Later` — the general list holds single thoughts; sub-items live under an item of a phase")
                continue
            if item is None:
                r.error("F25", i, f"sub-item {ref} under no item — it sits under `  - [ ] {n}.{mm} …`, four spaces in")
                continue
            if (n, mm) != (item.n, item.m):
                r.error("F25", i, f"sub-item {ref} listed under item {item.ref}")
            if any(x.k == k for x in item.subs):
                r.error("F25", i, f"sub-item {ref} appears twice")
            reason = ""
            if mark == "-":
                if CANCELLED_SUFFIX in txt:
                    txt, reason = txt.rsplit(CANCELLED_SUFFIX, 1)
                    reason = reason.strip()
                if not reason:
                    r.error("F25", i, f"sub-item {ref} is cancelled with no reason — `[-] {ref} text — cancelled: why`")
            txt, hold, check, due, after = suffixes(txt, mark, ref, i)
            sub = Item(n, mm, mark in ("x", "/"), txt.strip(), i, mark == "~", hold, due, after)
            sub.k, sub.hold_check, sub.cancelled, sub.cancel_reason = k, check, mark == "-", reason
            if visible_len(sub.text) > TODO_ITEM_CHARS:
                r.error("F13", i, f"item {ref} text is {visible_len(sub.text)} visible chars, limit {TODO_ITEM_CHARS}")
            item.subs.append(sub)
            in_result = False
            continue
        if DEEP_ITEM_RE.match(raw):
            r.error("F25", i, "a sub-item N.M.K sits under its item, four spaces in: `    - [ ] N.M.K text`")
            continue
        if in_later and (PHASE_LINE_RE.match(raw) or ITEM_RE.match(raw)):
            r.error("F24", i, "phases and their items come before `## Later` — the general list is the last section of TODO")
            continue
        m = PHASE_LINE_RE.match(raw)
        if m:
            done, n, name, summary = m.group(1) == "x", int(m.group(2)), m.group(3).strip(), m.group(4)
            held, hold = m.group(1) == "~", ""
            if summary and PHASE_HOLD_SUFFIX in f" — {summary}":
                head, hold = f" — {summary}".rsplit(PHASE_HOLD_SUFFIX, 1)
                summary, hold = (head[3:] or None), hold.strip()
                if not held:
                    r.error("F26", i, f"phase {n} carries `hold:` and its mark is not `[~]` — the hold is el's line: el phase resume {n}")
            if held and not hold:
                r.error("F26", i, f"phase {n} is on hold with no reason — `[~] {n} Name — … — hold: phase K Name — why`")
            if n in seen:
                r.error("F4", i, f"phase {n} appears twice")
            seen.add(n)
            if not PHASE_NAME_RE.match(name):
                r.error("F13", i, f"phase name `{name}` must be English, 1–3 words, letters/digits/hyphen")
            if done:
                if not summary:
                    r.error("F5", i, f"closed phase {n} needs a summary: `— result · date · … · [phases/{n}-name.md](phases/{n}-name.md)`")
                else:
                    if not DATE_RE.search(summary):
                        r.error("F5", i, f"closed phase {n}: summary has no date")
                    if not re.search(rf"phases/{n}-[a-z0-9-]+\.md", summary):
                        r.error("F5", i, f"closed phase {n}: summary must end with a link to its file: `[phases/{n}-name.md](phases/{n}-name.md)`")
            # An open phase may carry `— <one-line intent>` (rolling wave); only closed phases need a summary.
            finish(item)
            phase, item, sub, in_result = Phase(n, name, done, i, summary), None, None, False
            phase.held, phase.hold_reason = held, hold
            r.phases.append(phase)
            continue
        m = ITEM_RE.match(raw)
        if m:
            if phase is None:
                r.error("F4", i, "item before any phase")
                continue
            finish(item)
            mark, n, k, txt = m.group(1), int(m.group(2)), int(m.group(3)), m.group(4).strip()
            mt = TALLY_RE.search(txt)  # F25: the tally of its sub-items is el's drawing — read from them, not from here
            if mt:
                txt = txt[:mt.start()]
            txt, reason, check, due, after = suffixes(txt, mark, f"{n}.{k}", i)
            if n != phase.n:
                r.error("F4", i, f"item {n}.{k} listed under phase {phase.n}")
            if phase.done:
                r.error("F5", i, f"closed phase {phase.n} still lists items — they belong in the phase file")
            item, sub, in_result = Item(n, k, mark in ("x", "/"), txt, i, mark == "~", reason, due, after), None, False  # F13 in finish()
            item.hold_check = check
            phase.items.append(item)
            continue
        if sub is not None and raw.startswith("      "):  # F25: a sub-item's pockets and proofs, one level deeper
            if attach(raw[2:], sub, i):
                continue
        elif attach(raw, item, i):
            sub = None  # an item's own pocket after its sub-items: read as the item's, written back above them
            continue
        m = PHASE_NOTE_RE.match(raw)
        if m:
            if phase is None:
                r.error("F22", i, "`note:` before any phase")
            elif phase.done:
                r.error("F5", i, f"closed phase {phase.n} still carries a note — it belongs in the phase file")
            else:
                val = m.group(1).strip()
                if visible_len(val) > POCKET_CHARS:
                    r.error("F22", i, f"phase {phase.n}: `note:` is {visible_len(val)} visible chars, limit {POCKET_CHARS}")
                phase.notes.append(val)
            finish(item)
            item, sub, in_result = None, None, False
            continue
        m = WAITS_RE.match(raw)
        if m:
            if phase is None:
                r.error("F6", i, "`waits:` before any phase")
            else:
                phase.waits.append(m.group(1) or m.group(2))
            finish(item)
            item, sub, in_result = None, None, False
            continue
        r.error("F4", i, "unparsable line: expected `- [ ] N Name`, `  - [ ] N.M text`, `    - [ ] N.M.K text` (sub-item, F25), "
                         "`  - note: …` (phase), `    - why: | note: | expect: | result: | accepted: | fact: …` (item, F22, F23; "
                         "two spaces deeper under a sub-item), `      - <kind>: <proof>` (evidence, F20), `  - waits: [<case>](<case>/README.md)`, "
                         "or after `## Later`: `  - [ ] Lk text — since: YYYY-MM-DD` (F24)")
    finish(item)
    return r


# ---- README (F1, F2, F3) ------------------------------------------------------------------------
@dataclass
class Readme(Result):
    sections: dict = field(default_factory=dict)  # name -> list of lines (without the heading)
    lines: int = 0
    bytes: int = 0
    rendered_lines: int = 0   # Links lines el renders from the files — not counted by F2
    rendered_bytes: int = 0


def parse_readme(text: str) -> Readme:
    r = Readme()
    lines = _frame(text, r)
    r.lines, r.bytes = len(lines), len("\n".join(lines).encode("utf-8"))
    order, current = [], None
    path_names: set = set()
    for i, raw in enumerate(lines[1:], start=2):
        m = SECTION_RE.match(raw)
        if m:
            current = m.group(1).strip()
            if current in r.sections:
                r.error("F1", i, f"section `{current}` appears twice")
            r.sections[current] = []
            order.append(current)
            continue
        if raw.strip() == "":
            continue
        if current is None:
            r.error("F1", i, "text before the first section")
            continue
        r.sections[current].append(raw)
        owned = current == "State" and raw.startswith(tuple(f"- {p}:" for p in STATE_OWNED))
        if current in ("Links", "State") and raw.startswith("- ") and not owned and visible_len(raw.strip()) > README_POINTER_CHARS:
            # a POINTER line — Links and State, where the owner clicks and scans (F2); Decisions, Problems and Context
            # are text, bounded by the README byte limit (2026-09-17: 19 Decisions lines warned for weeks, nobody acted).
            # Lines el derives (`progress:` over 21 phases) are not the agent's to shorten (feedback 2026-09-04)
            r.warn("F2", i, f"pointer line is {visible_len(raw.strip())} visible chars, over {README_POINTER_CHARS}")
        if current == "Path" and raw.startswith("- ") and not raw.startswith(PATH_DRAWN):
            words = PATH_TAIL_RE.sub("", raw)[2:]
            named = PATH_LINE_RE.match(f"- {words}")
            key = " ".join(named.group(1).split()).lower() if named else None
            if key and key in path_names:  # phases stand on a name: two lines of one name would both claim them
                r.error("F1", i, f"path line «{named.group(1)}» appears twice — a name holds its phases once")
            path_names.add(key)
            if visible_len(words) > PATH_LINE_CHARS:  # a stroke of the path is one claim; the drawn tail is el's
                r.warn("F2", i, f"path line is {visible_len(words)} visible chars of your words, over {PATH_LINE_CHARS}")
    # F2 counts the text people write. The nested Links lines (files, sub-folders, `other:`) are
    # rendered by el from the files and cannot be shortened in README — they are reported, not
    # counted (feedback 2026-09-03: a growing file index squeezed the owner's own five lines out).
    rendered = [ln for ln in r.sections.get("Links", []) if ln.startswith("  ")]
    rendered += [ln for ln in r.sections.get("Path", []) if ln.startswith(PATH_DRAWN)]  # el's lines of the path (H11)
    decisions = r.sections.get("Decisions", [])  # the decisions el draws from the journal (2026-10-08) are el's too
    head = next((i for i, ln in enumerate(decisions) if ln == DECISIONS_DRAWN_HEAD), None)
    if head is not None:
        rendered += [decisions[head]] + [ln for ln in decisions[head + 1:] if ln.startswith("  - ")]
    r.rendered_lines, r.rendered_bytes = len(rendered), sum(len(ln.encode("utf-8")) + 1 for ln in rendered)
    # the acceptance tally el draws on the `closed:` line is el's too (the Codex review, 2026-09-29: a README near its
    # limit could not be closed because of it) — a part of a line, so bytes only
    drawn_tail = sum(len(m.group(0).encode("utf-8")) for ln in r.sections.get("State", [])
                     if ln.startswith(("- closed: ", "- ready: ")) for m in [CLOSED_TALLY_RE.search(ln)] if m)  # ready too (Codex)
    # so is the `ждёт:` line el draws for a nested case the phase waits for (F6) — the agent cannot shorten it
    drawn_wait = [ln for ln in r.sections.get("State", []) if DRAWN_WAIT_RE.match(ln)]
    drawn_tail += sum(len(ln.encode("utf-8")) + 1 for ln in drawn_wait)
    # and the `opened:` line el draws first in State from the journal (2026-10-08; Codex: a README at its limit refused
    # the next write once el added it)
    drawn_open = [ln for ln in r.sections.get("State", []) if ln.startswith(("- opened: ", "- waits for the owner: "))]
    drawn_tail += sum(len(ln.encode("utf-8")) + 1 for ln in drawn_open)
    drawn_tail += sum(len(m.group(0).encode("utf-8")) for ln in r.sections.get("Path", [])  # the count and links el draws on
                      for m in [PATH_TAIL_RE.search(ln)] if m and not ln.startswith(PATH_DRAWN))  # an agent's path line
    own_lines = r.lines - r.rendered_lines - len(drawn_wait) - len(drawn_open)
    own_bytes = r.bytes - r.rendered_bytes - drawn_tail
    aside = (f" (Links rendered by el: {r.rendered_lines} lines / {r.rendered_bytes} bytes more, not counted)"
             if rendered else "")
    if own_lines > README_MAX_LINES or own_bytes > README_MAX_BYTES:
        r.error("F2", 0, f"README is {own_lines} lines / {own_bytes} bytes of your text, limit {README_MAX_LINES} / {README_MAX_BYTES}{aside}")
    elif own_lines > README_WARN_LINES or own_bytes > README_WARN_BYTES:
        r.warn("F2", 0, f"README is {own_lines} lines / {own_bytes} bytes of your text, over {README_WARN_LINES} / {README_WARN_BYTES}: "
                        f"move a section into a file{aside}")
    required = [s for s in order if s not in README_OPTIONAL]
    misplaced = [s for s in order if s in README_OPTIONAL and (README_OPTIONAL[s] not in order
                                                               or order.index(s) != order.index(README_OPTIONAL[s]) + 1)]
    if required != README_SECTIONS or misplaced:
        r.error("F1", 0, f"sections must be exactly {' · '.join(README_SECTIONS)} (and Path, when there is one, right after "
                         f"Context), got {' · '.join(order) or 'none'}")
    state = r.sections.get("State", [])
    if not any(ln.lstrip("- ").startswith("progress:") for ln in state):
        r.warn("F3", 0, "State has no `progress:` line")
    return r


# ---- phase file (F12) ---------------------------------------------------------------------------
@dataclass
class PhaseFile(Result):
    n: Optional[int] = None
    name: Optional[str] = None
    goal: str = ""
    result: str = ""
    body: List[str] = field(default_factory=list)


def parse_phase_file(text: str) -> PhaseFile:
    r = PhaseFile()
    lines = text.rstrip("\n").split("\n")
    m = PHASE_TITLE_RE.match(lines[0]) if lines else None
    if not m:
        r.error("F12", 1, "first line must be `# Phase N — Name`")
    else:
        r.title, r.n, r.name = lines[0][2:], int(m.group(1)), m.group(2).strip()
        if not PHASE_NAME_RE.match(r.name):
            r.error("F13", 1, f"phase name `{r.name}` must be English, 1–3 words")
    if len(lines) < 2 or not lines[1].startswith("goal:") or not lines[1][5:].strip():
        r.error("F12", 2, "second line must be `goal: <one line>`")
    else:
        r.goal = lines[1][5:].strip()
    if len(lines) < 3 or not lines[2].startswith("result:"):
        r.error("F12", 3, "third line must be `result:` (empty while the phase is open)")
    else:
        r.result = lines[2][7:].strip()
    r.body = lines[3:]
    for i, raw in enumerate(r.body, start=4):
        if CHECKBOX_RE.match(raw):
            r.error("F12", i, "no checklist in the phase file — that duplicates TODO")
            break
    return r
