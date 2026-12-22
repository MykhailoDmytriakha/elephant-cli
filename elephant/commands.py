"""The ten commands of `el` — every write to the three files goes through here (P3).

Each function takes the case folder (already resolved by main), does its preconditions (exit 4),
validates through the grammar (exit 3) and writes with a fresh stamp. Functions return the lines
to print on success; warnings are collected in `Outcome.warnings` and printed to stderr by main.
"""
import contextlib
import copy
import datetime as dt
import hashlib
import errno
import os
import posixpath
import random
import unicodedata
import re
import secrets
import shlex
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from . import grammar, hints, migrate, onboarding, order, stamp, store
from .store import StoreError

ENTRY_BODY_MARK = "— the case on disk: README · TODO · journal headlines —"
MAX_SCREEN = 24_000  # chars: Claude Code truncates tool output around 30K (owner's measurement 2026-08-22)
ENTRY_LIMIT = 10  # P1: last 10 journal entries on entry
# measured on the tool's own case (2026-09-17): 10 entries carried 46 event headlines — 8.6K chars, the heaviest
# part of a 20.6K-char entry; entries had grown to 5–8 events each. The entry shows the last 10 entries but at most
# this many event headlines; the rest of those entries is named, not printed (the cold entry is the case's measure)
ENTRY_EVENTS = 24


@dataclass
class Outcome:
    lines: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def say(self, *ls):
        self.lines.extend(ls)

    def warn(self, *ws):
        self.warnings.extend(ws)

    def absorb(self, report: store.WriteReport):
        for f in report.warnings:
            self.warnings.append(f"{report.path.name}: {f}")
        if report.recovered:
            self.warnings.append(
                f"{report.path.name}: written bypassing Elephant — rebuilt by grammar, {report.recovered_lines} line(s) moved to "
                f"{report.recovered.name}: re-enter them with el, then run: rm '{report.recovered}' (S4)")
        elif report.rebuilt is not None:
            self.warnings.append(f"{report.path.name}: written bypassing Elephant — not rebuilt here, the system lets nothing "
                                 f"be written; read as el would rebuild it (S4)")
        elif report.bypassed:
            self.warnings.append(f"{report.path.name}: written bypassing Elephant — content was valid, stamp renewed (S4)")
        if report.bypassed and HAND_EDIT_REPORT not in self.warnings:  # once per command, however many files it wrote
            self.warnings.append(HAND_EDIT_REPORT)


class Stored(str):
    """A line of the case printed as it is stored — README, TODO, an item, a journal headline. The `--case` carry (1.61.0)
    rewrites the commands el composes, never these: an item stored as «el todo …» was printed as «el --case x todo …»,
    words the agent never wrote (the maintainer's report, 2026-10-12)."""


def _stored(*ls) -> List[str]:
    return [Stored(ln) for ln in ls]


# The one moment el sees a workaround (the owner's word, 2026-10-06): a hand edit past the stamp is often a command el
# lacks or one the agent could not find — both are reports (depth 1 and 2), and only the agent knows which it was.
HAND_EDIT_REPORT = ("edited by hand because el had no command for it, or you could not find one? "
                    "el feedback \"…\" — unasked, then go on (el help feedback)")


def _now():
    t = dt.datetime.now()
    return t.strftime("%Y-%m-%d"), t.strftime("%H:%M")


def _phase_of(todo: grammar.Todo, case: Optional[Path] = None) -> str:
    """The phase an event belongs to by default: the one in flight (its file exists), else the first not closed.
    Since a planned phase may run before an earlier planned one (F24, 2026-09-25), «first not closed» is not «in flight»."""
    flying = _flying(case, todo) if case is not None else None
    cur = flying or todo.current()
    return f"p{cur.n}" if cur else "p0"


def _flying(case: Path, todo: grammar.Todo) -> Optional[grammar.Phase]:
    """The phase in flight: not closed, not paused for a detour (F26), and opened (its phase file exists) — one at a time (P8)."""
    return next((p for p in sorted(todo.phases, key=lambda x: x.n)
                 if not p.done and not p.held and _phase_file(case, p.n, p.name).exists()), None)


def _resume_after(todo: grammar.Todo, n: int, case: Optional[Path] = None) -> List[grammar.Phase]:
    """F26: the detour N ended (closed or cancelled) — the phase it paused is in flight again, by itself: the return
    address the owner asked for (2026-10-06). Detours inside detours unwind one at a time, each to the one it paused.
    Another phase in flight (N had stepped aside to wait for its second hand): the paused one waits for that phase now —
    one phase in flight (P8; the second hand, 2026-11-06: closing a waiting phase put two in flight)."""
    back = sorted((p for p in todo.phases if not p.done and p.held_for() == n), key=lambda p: p.n)
    flying = None if case is None else next((q for q in todo.phases if not q.done and not q.held and q.n != n
                                             and _phase_file(case, q.n, q.name).exists()), None)
    two = case is not None and _case_two_hands(case)
    for p in back:
        if _hand_due(p, two):  # its work is over: it waits for its second hand, not for flight
            p.hold_reason = AWAITS_HAND
            continue
        if flying is not None:  # one phase in flight: the others wait for it (two waited for one detour — the second hand)
            why = p.hold_reason.split(" — ", 1)[1] if " — " in p.hold_reason else p.hold_reason
            p.hold_reason = f"phase {flying.n} {flying.name} — {why}"
        else:
            p.held, p.hold_reason = False, ""
            flying = p
    return back


def _say_resumed(case: Path, todo: grammar.Todo, back: List[grammar.Phase], n: int, out: Outcome) -> None:
    for p in back:
        if _awaits_hand(p):
            due = [it for it in grammar.flat(p.items) if it.done and not it.accepted]
            out.say(Stored(f"phase {p.n} {p.name}: the detour {n} is over, and its every item is done — it waits for its second "
                           f"hand, not for flight" + (f": el todo brief {due[0].ref}" if due else "")))
            continue
        if p.held:  # another phase is in flight: it waits for that one now
            k = p.held_for()
            out.say(Stored(f"phase {p.n} {p.name} stays paused — the detour {n} is over, phase {k} is in flight; it resumes when "
                           f"{k} ends"))
            continue
        nxt = next((it for it in p.items if not it.done and not it.held), None)
        out.say(Stored(f"phase {p.n} {p.name} resumed — the detour {n} is over" + (f"; next: {nxt.ref} {nxt.text}" if nxt else "")))
        line = _inspector_line(case, todo, p)
        if line:  # back in flight with nothing to do: the next pause would be the same wait again
            out.say(Stored(line))


# ---- TODO rendering (machine-owned text) ---------------------------------------------------------
BARE_PHASE_PATH_RE = re.compile(r"(?<![\w/(\[`])(phases/\d+-[a-z0-9-]+\.md)(?![\w)`])")
BARE_WAITS_RE = re.compile(r"^  - waits: [^\[]", re.M)  # the bare case name el wrote before 1.31.0 (F6)


def _phase_link(file_name: str) -> str:
    """The phase file cited from TODO — a markdown link, so the editor opens it (feedback 2026-09-08:
    a bare `phases/2-calls.md` is text to the reader, `[…](…)` next to it is a link)."""
    return f"[phases/{file_name}](phases/{file_name})"


def _link_phase_paths(summary: str) -> str:
    """A phase line written before 0.18 cites its file as a bare path; every write renders it as a link. A proof slot of
    the goal (`[file: phases/5-x.md]`) is a promise of a file that may not exist yet, not a link — left as written (found
    2026-09-25 when the whole goal reached TODO: the promise became a dead link and `check` a violation)."""
    link = lambda text: BARE_PHASE_PATH_RE.sub(lambda m: f"[{m.group(1)}]({m.group(1)})", text)
    out, last = [], 0
    for m in grammar.EXPECT_SLOT_RE.finditer(summary):
        out += [link(summary[last:m.start()]), m.group(0)]
        last = m.end()
    return "".join(out) + link(summary[last:])


def _sub_tally(it: grammar.Item) -> str:
    """F25: what the item's sub-items came to — `2 done · 1 cancelled · 1 on hold · 1 open`, drawn at the end of the
    item line from the sub-items themselves (the owner's mockup, 2026-10-06), never typed, outside the F13 count."""
    if not it.subs:
        return ""
    n = {"done": sum(s.done for s in it.subs), "cancelled": sum(s.cancelled for s in it.subs),
         "on hold": sum(1 for s in it.subs if s.held and not s.ended), "open": sum(1 for s in it.subs if not s.ended and not s.held)}
    return grammar.TALLY_SUFFIX + " · ".join(f"{v} {k}" for k, v in n.items() if v)


def _item_block(it: grammar.Item, two_hands: bool = False, depth: int = 0, brief_subs: bool = False,
                in_todo: bool = False) -> List[str]:
    """The item as TODO renders it (F4 · F20 · F22): its line with the suffixes el keeps outside the F13
    count (after · due · hold), then the pockets in one fixed order — `why:` · `note:`… · `result:` with
    one proof line under it per kind (file · ref · run · owner). A done item without result words (ticked
    before 1.10.0, or a child case at its parent) lists its proof lines directly under the item. Written
    by el, read by the owner: the tick, the words and the proof are three lines, not one (the owner's
    word, 2026-09-15 — «результат в одну строку неудобно»). `in_todo`: a folded item's why, notes and expect stand in
    the phase file (`_write_folds`), so TODO does not repeat them."""
    folded = in_todo and it.folded
    # F23: in a case that asks two hands a done item owes its acceptance — `[/]` until a second hand accepts it, then `[x]`
    mark = (("/" if two_hands and not it.accepted else "x") if it.done else "-" if it.cancelled
            else ("~" if it.held else " "))
    suffix = ((f" — after: {', '.join(it.after)}" if it.after else "") + (f" — due: {it.due}" if it.due else "")
              + (f" — hold: {it.hold_reason}" if it.held and it.hold_reason else "")
              + (f" — check: {it.hold_check}" if it.held and it.hold_reason and it.hold_check else "")
              + (f"{grammar.CANCELLED_SUFFIX}{it.cancel_reason}" if it.cancelled else "") + _sub_tally(it))
    pad = "  " * depth  # F25: a sub-item and its pockets sit one level deeper than an item's
    lines = [f"{pad}  - [{mark}] {it.ref} {it.text}{suffix}"]
    if it.why and not folded:
        lines.append(f"{pad}    - why: {it.why}")
    lines += [f"{pad}    - note: {n}" for n in it.notes] if not folded else []
    if it.expect and not folded:
        lines.append(f"{pad}    - expect: {it.expect}")
    if it.done and (it.result or it.evidence):
        deeper = "      " if it.result else "    "
        if it.result:
            lines.append(f"{pad}    - result: {it.result}")
        lines += [f"{pad}{deeper}- {k}: {pr}" if pr else f"{pad}{deeper}- {k}" for k, pr in it.evidence]
    if it.fact:  # expected while open, established once done — the line the fact chain is made of
        lines.append(f"{pad}    - fact: {it.fact}")
    # the story of the step first (why · expected · result · fact), then the hands: who did it, who accepted it
    if it.done and it.done_by:  # L8: provider · tool · model · session — el's line, written by done
        lines.append(f"{pad}    - done: {it.done_by}")
    if it.done and it.accepted:  # F23: who accepted the result, from which session, with what mind — el's line
        lines.append(f"{pad}    - accepted: {it.accepted}")
    # F25: the answer first, then how it was reached — the sub-items in the order they were taken, ended ones kept
    for s in it.subs:
        if brief_subs and s.ended:  # the entry: an ended sub-item is its line and what it established
            lines.append(_item_block(s, two_hands, depth + 1, in_todo=in_todo)[0])
            if s.fact:
                lines.append(f"{pad}      - fact: {s.fact}")
        else:
            lines += _item_block(s, two_hands, depth + 1, in_todo=in_todo)
    return lines


def _owes_acceptance(todo: grammar.Todo, two_hands: bool) -> bool:
    return two_hands and any(it.done and not it.accepted for p in todo.phases if not p.done for it in grammar.flat(p.items))


def render_todo(todo: grammar.Todo, two_hands: bool = False, root_mode: bool = False) -> str:
    out = [f"# {todo.title}", ""] + ([grammar.LEGEND, ""] if _owes_acceptance(todo, two_hands) else [])
    for p in sorted(todo.phases, key=lambda x: x.n):
        out.append(_phase_head(p))
        out += [f"  - note: {n}" for n in p.notes]  # F22: what the phase has to know, parked until it runs
        # every item in its place, a held one too: a hold is a state, not a move — `[~]` marks it where it stands (the
        # owner's word, 2026-10-12, on a live report: held items were drawn last, the file kept the drawn order, and a
        # resumed 5.1 stayed after 5.3 for good)
        for it in p.items:
            out += _item_block(it, two_hands and not p.done, in_todo=True)  # a closed phase is history: the rule has no force there
        for w in p.waits:
            out.append(f"  - waits: {_case_link(w, root_mode)}")
    out += _later_section(todo)
    return "\n".join(out) + "\n"


def _phase_head(p: grammar.Phase) -> str:
    """The phase line: `[x]` closed · `[~]` paused for a detour, its hold last (F26) · `[ ]` open or planned."""
    mark = "x" if p.done else ("~" if p.held else " ")
    head = f"- [{mark}] {p.n} {p.name}"
    if p.summary:
        head += f" — {_link_phase_paths(p.summary)}"
    if p.held and not p.done:
        head += f"{grammar.PHASE_HOLD_SUFFIX}{p.hold_reason}"
    return head


def _later_block(it: grammar.Item) -> List[str]:
    """A line of the general list (F24): `  - [ ] Lk text — since: YYYY-MM-DD` and the item's pockets under it."""
    block = _item_block(it)
    return [f"  - [ ] L{it.m} {it.text}" + (f"{grammar.SINCE_SUFFIX}{it.since}" if it.since else "")] + block[1:]


def _later_section(todo: grammar.Todo) -> List[str]:
    if not todo.later:
        return []
    return ["", grammar.LATER_HEAD] + [ln for it in todo.later for ln in _later_block(it)]


def render_todo_entry(todo: grammar.Todo, two_hands: bool = False, root_mode: bool = False,
                      closed_shown: Optional[int] = None, todo_path: str = "TODO.md",
                      phases_path: str = "phases/") -> Tuple[str, int]:
    """TODO as the ENTRY shows it: open items with their pockets (what to do, why, what is expected), done items
    collapsed to their line and their `fact:` — the result and the proofs are history the file keeps (TODO.md), not
    what the next agent needs to continue. Found on the tool's own case (2026-09-17): 25 done items with pockets
    pushed the entry past 24 000 chars and the Order block off the screen — the cold entry is the case's own
    measure (≤ 3K tokens). Returns (text, number of collapsed items)."""
    out = [f"# {todo.title}", ""] + ([grammar.LEGEND, ""] if _owes_acceptance(todo, two_hands) else [])
    collapsed = 0
    phases = sorted(todo.phases, key=lambda x: x.n)
    hidden: set = set()
    if closed_shown is not None:  # a dosed entry: the newest closed phases by name, the rest by count
        done = [p.n for p in phases if p.done]
        hidden = set(done[:max(len(done) - closed_shown, 0)])
    for p in phases:
        if p.n in hidden:
            if p.n == min(hidden):
                out.append(f"- ({len(hidden)} closed phase(s) — {min(hidden)}…{max(hidden)} — not shown here: {todo_path} "
                           f"lists each, one in full: its file in {phases_path})")
            continue
        out.append(_phase_head(p))
        out += [f"  - note: {n}" for n in p.notes]
        for it in p.items:  # in its place, a held one too (the owner's word, 2026-10-12)
            if it.done:
                out.append(f"  - [{'/' if two_hands and not p.done and not it.accepted else 'x'}] {it.ref} {it.text}{_sub_tally(it)}")
                if it.fact:
                    out.append(f"    - fact: {it.fact}")
                if it.result or it.evidence or it.why or it.notes or it.expect or it.subs:
                    collapsed += 1
            else:
                out += _item_block(it, two_hands and not p.done, brief_subs=True)
        for w in p.waits:
            out.append(f"  - waits: {_case_link(w, root_mode)}")
    out += _later_section(todo)
    return "\n".join(out) + "\n", collapsed


def _derive_todo(case: Path, todo: grammar.Todo) -> bool:
    """F18: the line of an open phase carries its `goal:` and the path to its file — rendered from
    the file, never typed; a planned phase (no file yet) keeps its intent. Returns True on change."""
    changed = False
    for p in todo.phases:
        if p.done:
            continue
        pf = _phase_file(case, p.n, p.name)
        if not pf.exists():
            continue
        try:
            parsed = grammar.parse_phase_file(pf.read_text(encoding="utf-8"))
        except OSError:
            continue
        if parsed.errors or not parsed.goal:
            continue
        goal = order.summary_from_case(" ".join(parsed.goal.split()), f"phases/{pf.name}", pf.parent)  # links from phases/
        tail = f"{goal} · {_phase_link(pf.name)}"  # whole: never cut inside a proof slot (2026-09-25) — re-based (Codex, r5)
        if p.summary != tail:
            p.summary, changed = tail, True
    return changed


def _write_todo(case: Path, todo: grammar.Todo):
    """The one door for TODO writes: derived lines first (F18), a waiting phase that got work again settled, then the
    stamp door."""
    _derive_todo(case, todo)
    settled = _settle_waits(case, todo)
    _write_folds(case, todo)
    report = store.write(case, "TODO.md", render_todo(todo, _case_two_hands(case), _is_project(case)))
    report.warnings.extend(settled)
    return report


FOLDED_HEAD = "## Accepted items"
FOLDED_ITEM_RE = re.compile(r"- (\d+\.\d+(?:\.\d+)?) [✓✗] .*")
FOLDED_POCKET_RE = re.compile(r"  - (why|note|expect): (.+)")


def _in_code(lines: List[str]) -> set:
    """The lines a fenced block holds: a heading there is the agent's example, not a heading (Codex, 77.2 r3: a fenced
    `## Accepted items` in Notes was taken for el's, and the close dropped its words)."""
    text, at, held = "\n".join(lines), 0, set()
    spans = [(m.start(), m.end()) for m in order.CODE_RE.finditer(text) if "\n" in m.group(0)]
    for i, ln in enumerate(lines):
        if any(a <= at < b for a, b in spans):
            held.add(i)
        at += len(ln) + 1
    return held


def _folds_of(lines: List[str]) -> Tuple[int, int, Dict[str, List[str]], List[str]]:
    """The `## Accepted items` of a phase file: (its first line, the line after its last, {item: its line and its pocket
    lines}, the lines in it that are not el's). (-1, -1, {}, []) when the file has none."""
    if not any(ln.rstrip() == FOLDED_HEAD for ln in lines):
        return -1, -1, {}, []
    code = _in_code(lines)
    a = next((i for i, ln in enumerate(lines) if ln.rstrip() == FOLDED_HEAD and i not in code), -1)
    if a < 0:
        return -1, -1, {}, []
    b = next((i for i in range(a + 1, len(lines)) if lines[i].startswith("## ") and i not in code), len(lines))
    items: Dict[str, List[str]] = {}
    other, ref = [], None
    for i in range(a + 1, b):
        ln = lines[i]
        m = FOLDED_ITEM_RE.fullmatch(ln) if i not in code else None
        if m:
            ref = m.group(1)
            items.setdefault(ref, [ln])
        elif ref and i not in code and FOLDED_POCKET_RE.fullmatch(ln):
            items[ref].append(ln)
        elif ln.strip() or other:
            other.append(ln)
            ref = None
    while other and not other[-1].strip():
        other.pop()
    return a, b, items, other


def _put_folds(lines: List[str], block: List[str], known) -> List[str]:
    """The phase file's lines with `block` as its `## Accepted items` — in the old one's place, or before the first section,
    so that what the agent appends at the end stays its own. `known`: the items el read from it, which `block` now holds or
    another place does; an entry of any other item, and every line that is not el's, stays as written."""
    a, b, items, other = _folds_of(lines)
    if a < 0:
        if not block:
            return lines
        code = _in_code(lines)
        a = b = next((i for i, ln in enumerate(lines) if i > 2 and ln.startswith("## ") and i not in code), len(lines))
    stay = [ln for ref, entry in items.items() if ref not in known for ln in entry]
    put = ([FOLDED_HEAD, *stay, *block, ""] if block or stay else []) + ([*other, ""] if other else [])
    head = lines[:a]
    if put and head and head[-1].strip():
        head = head + [""]
    return head + put + lines[b:]


def _read_folds(case: Path, p: grammar.Phase) -> Dict[str, List[str]]:
    pf = _phase_file(case, p.n, p.name)
    try:
        return _folds_of(_split_ends(store.read_doc(pf))[0])[2] if not p.done and pf.is_file() else {}
    except OSError:
        return {}


def _unfold(case: Path, todo: grammar.Todo) -> grammar.Todo:
    """The why, notes and expect of the folded items, read back from the files of the running phases: every command sees an
    item whole, wherever its pockets stand. A pocket TODO holds itself is kept beside them."""
    todo.unfolded = {}
    for p in todo.phases:
        kept = _read_folds(case, p)
        for it in grammar.flat(p.items):
            it.kept = bool(it.accepted) and it.ref not in kept and bool(it.why or it.notes or it.expect)
        nodes = {it.ref: it for it in grammar.flat(p.items, cancelled=True)} if kept else {}
        todo.unfolded[p.n] = [ref for ref in kept if ref in nodes]
        pf = _phase_file(case, p.n, p.name)
        for ref in todo.unfolded[p.n]:
            it, notes = nodes[ref], []
            for ln in kept[ref][1:]:
                kind, val = FOLDED_POCKET_RE.fullmatch(ln).groups()
                val = _out_of_phase_file(case, pf, val)
                if kind == "note":
                    notes.append(val)
                elif not getattr(it, kind):
                    setattr(it, kind, val)
            it.notes = notes + [n for n in it.notes if n not in notes]
            it.folded = True
    return todo


def _edit_targets(text: str, change) -> str:
    """`text` with the links whose target `change` gives another form."""
    return order.edited(text, [(x.start, x.end, new) for x in order.links(text) for new in [change(x.target)] if new != x.target])


HERE_IN_TODO = "./../TODO.md"  # a section of TODO as a phase file names it; `./` says the pocket wrote it as `#section`


def _sections_by_name(text: str) -> str:
    """`[Later](#later)`, a section of TODO, by TODO's name — the phase file has no such section (Codex, 77.2 r2)."""
    return _edit_targets(text, lambda t: re.sub(r"^(<?)(?=#)", rf"\g<1>{HERE_IN_TODO}", t))


def _relative(target: str, base: Path) -> bool:
    t = order.link_parts(target, base)
    return t is not None and not os.path.isabs(t.path)


def _into_phase_file(case: Path, pf: Path, text: str) -> str:
    """A pocket's words as they stand in phases/: one `../` before each relative link and nothing else, so that they come back
    letter for letter — `./docs/x.md` stays `./docs/x.md` (Codex, 77.2 r3: rebuilt from the path, it came back without `./`)."""
    return _sections_by_name(_edit_targets(text, lambda t: re.sub(r"^<?", lambda m: m.group(0) + "../", t, count=1) if _relative(t, case) else t))


def _out_of_phase_file(case: Path, pf: Path, text: str) -> str:
    def back(t: str) -> str:
        b, rest = ("<", t[1:]) if t.startswith("<") else ("", t)
        if rest.startswith(HERE_IN_TODO + "#"):
            return b + rest[len(HERE_IN_TODO):]
        if not _relative(t, pf.parent):
            return t
        return b + (rest[3:] if rest.startswith("../") else f"{pf.parent.name}/{rest}")  # `el mv` may have written it from here
    return _edit_targets(text, back)


def _pockets(it: grammar.Item) -> List[Tuple[str, str]]:
    """An item's own words beside its line, as (pocket, words) — what a fold carries to the phase file."""
    return [("why", it.why)] * bool(it.why) + [("note", n) for n in it.notes] + [("expect", it.expect)] * bool(it.expect)


def _settle_folds(case: Path, todo: grammar.Todo) -> None:
    """Which items stand folded in this write. An accepted one of a running phase does, whoever accepted it and whenever its
    pocket was added — but for one an older el left in TODO (`kept`); a cancelled sub-item goes with its item. One that is
    open again takes its pockets back as soon as TODO has room for them: a return is never refused over a limit (Codex, 77.2)."""
    two, back = _case_two_hands(case), []
    for p in todo.phases:
        filed = not p.done and _phase_file(case, p.n, p.name).is_file()
        for it in grammar.flat(p.items, cancelled=True):
            it.folded = filed and (it.folded or bool(it.done and it.accepted and not it.kept))
            if it.folded and not (it.cancelled or it.done and (it.accepted or not two)):
                back.append(it)
        for it in p.items:
            for s in it.subs:
                s.folded = s.folded or bool(it.folded and it not in back and s.cancelled)
    if back and not todo.making_room:
        room = grammar.TODO_MAX_LINES - grammar.todo_lines(render_todo(todo, two, _is_project(case)).rstrip("\n").split("\n"))[0]
        for it in back:
            n = len(_pockets(it))
            if n <= room:
                it.folded, room = False, room - n


def _write_folds(case: Path, todo: grammar.Todo) -> None:
    """The pockets of the folded items into their phases' files, before TODO is written without them. A TODO read without
    them (`unfolded` None) writes nothing here: what it did not read it does not know."""
    if todo.unfolded is None:
        return
    _settle_folds(case, todo)
    for p in todo.phases:
        pf = _phase_file(case, p.n, p.name)
        nodes = grammar.flat(p.items, cancelled=True)
        read = todo.unfolded.get(p.n, [])
        if p.done or not pf.is_file() or not (read or any(it.folded for it in nodes)):
            continue
        lines, ends = _split_ends(store.read_doc(pf))
        block: List[str] = []
        said = lambda v: _into_phase_file(case, pf, v)
        for it in nodes:
            if it.folded and _pockets(it):
                block += [f"- {it.ref} {'✓' if it.done else '✗'} {said(it.text)}", *(f"  - {k}: {said(v)}" for k, v in _pockets(it))]
        new = _put_folds(lines, block, read)
        if new == lines:
            continue
        a = next((i for i, (x, y) in enumerate(zip(lines, new)) if x != y), min(len(lines), len(new)))  # the lines before and
        b = next((i for i, (x, y) in enumerate(zip(lines[a:][::-1], new[a:][::-1])) if x != y), min(len(lines), len(new)) - a)
        nl = next((e for e in ends if e), "\n")  # after the change keep the end each had
        kept_ends = ends[:a] + [nl] * (len(new) - a - b) + ends[len(ends) - b:]
        store.write_file(pf, "".join(ln + (e or nl if i < len(new) - 1 else "") for i, (ln, e) in enumerate(zip(new, kept_ends))))


def _home_of(case: Path, phase: grammar.Phase, items: List[grammar.Item]) -> str:
    """Where a pocket just written stands — TODO, or the phase file of a folded item — as a receipt names it."""
    at = f"phases/{_phase_file(case, phase.n, phase.name).name} ({FOLDED_HEAD[3:]})"
    return " · ".join(dict.fromkeys(at if it.folded else "TODO.md" for it in items))


def _say_folded(case: Path, phase: grammar.Phase, items: List[grammar.Item], out: Outcome) -> None:
    gone = [it for it in items if it.folded and _pockets(it)]
    if gone:
        out.say(f"  why, notes and expect of {_refs(phase, gone)} → {_home_of(case, phase, gone)}: TODO keeps the line, the result "
                f"and the fact · whole: el todo show {gone[0].ref}")


def todo_fold(case: Path, ref: Optional[str] = None) -> Outcome:
    """`el todo fold [N | N.M]` — the finished items of the running phases give their why, notes and expect to the phase file;
    TODO keeps the line, the result, the fact and the signatures. An item accepted from 1.96.0 on folds by itself; this is
    the door for the ones accepted before — an old record is not rewritten unasked (P15). Feedback 2026-12-17: 202 lines of a
    live TODO, 57 of them pockets of accepted items, and a new item refused 20 times in one session."""
    out = Outcome()
    todo = _todo(case, out)
    two = _case_two_hands(case)
    if ref is None:
        picked = [(p, grammar.flat(p.items, cancelled=True)) for p in todo.phases]
    elif re.fullmatch(r"[Pp]?\d+", ref.strip()):
        n = int(ref.strip().lstrip("Pp"))
        if todo.phase(n) is None:
            raise StoreError(f"no phase {n} in TODO.md", 4)
        picked = [(todo.phase(n), grammar.flat(todo.phase(n).items, cancelled=True))]
    else:
        phase, items = _select_items(todo, ref, case)
        open_ = [it for it in items if not it.ended or (two and it.done and not it.accepted)]
        if open_:
            raise StoreError(f"{_refs(phase, open_)} not finished — an item folds once it is done"
                             f"{' and accepted' if two else ''}; its why and notes are what the work reads", 4)
        picked = [(phase, items + [s for it in items for s in it.subs if s.cancelled])]
    n = lines = 0
    files = []
    for p, items in picked:
        if p.done or not _phase_file(case, p.n, p.name).is_file():
            continue
        new = [it for it in items if (it.cancelled or it.done and (it.accepted or not two)) and not it.folded and _pockets(it)]
        for it in new:
            it.folded, it.kept = True, False
        n, lines = n + len(new), lines + sum(len(_pockets(it)) for it in new)
        files += [f"phases/{_phase_file(case, p.n, p.name).name}"] if new else []
    if not n:
        out.say("nothing to fold: no finished item of a running phase holds a why, a note or an expect in TODO")
        return out
    todo.making_room = True
    out.absorb(_write_todo(case, todo))
    own = grammar.todo_lines(_todo_text_lines(case))[0]
    out.say(f"folded: {n} item(s) — their why, notes and expect → {', '.join(files)} ({FOLDED_HEAD[3:]}) · TODO freed of {lines} line(s): "
            f"{own} of {grammar.TODO_MAX_LINES} · one item whole: el todo show N.M · reopened, it takes them back")
    return out


def _case_two_hands(case: Path) -> bool:
    """Does the case ask two hands (its Context line)? Read without the stamp door — a read, never a write."""
    try:
        return _two_hands(stamp.split(store.read(case, "README.md"))[0])
    except StoreError:
        return False


def _unparsable(case: Path, name: str) -> StoreError:
    """The precise blocker: a legacy file (never stamped, outside the grammar) names `el migrate`;
    a file el wrote that broke since names `el check` (S4 rebuilds it on the next write)."""
    why = migrate.legacy_reason(case, name)
    if why:
        return StoreError(f"{name} is outside Elephant's grammar and was never stamped by Elephant ({why}) — a legacy case; "
                          f"nothing is written until it is migrated", 3, recovery=store.MIGRATE_HINT)
    return StoreError(f"{name} is not parsable — see the violations: el check", 3, recovery="el check")


def _todo(case: Path, out: Optional[Outcome] = None) -> grammar.Todo:
    if migrate.legacy_reason(case, "TODO.md"):
        raise _unparsable(case, "TODO.md")  # before store.load: a legacy file is never rebuilt
    body, report = store.load(case, "TODO.md")
    if out is not None:
        out.absorb(report)
    todo = grammar.parse_todo(body)
    if todo.errors:
        raise _unparsable(case, "TODO.md")
    return _unfold(case, todo)


# ---- README helpers -----------------------------------------------------------------------------
def _readme_text(case: Path, out: Optional[Outcome] = None) -> str:
    body, report = store.load(case, "README.md")
    if out is not None:
        out.absorb(report)
    return body


def _set_state_line(readme: str, prefix: str, value: Optional[str]) -> str:
    """Replace (or add / remove when value is None) the `- <prefix>` line inside `## State`.
    A new line goes at the end of the section's text, before the blank line that precedes the
    next heading."""
    lines = readme.rstrip("\n").split("\n")
    out, in_state, done = [], False, False

    def add_line():
        k = len(out)
        while k > 0 and out[k - 1] == "":
            k -= 1
        out.insert(k, f"- {prefix}{value}")

    for ln in lines:
        if ln.startswith("## "):
            if in_state and not done and value is not None:
                add_line()
                done = True
            in_state = ln == "## State"
        if in_state and ln.startswith(f"- {prefix}") and not grammar.DRAWN_WAIT_RE.match(ln):  # el's line (F6), not set here
            if value is not None and not done:
                out.append(f"- {prefix}{value}")
            done = True  # replaced or removed
            continue
        out.append(ln)
    if in_state and not done and value is not None:
        add_line()
    return "\n".join(out) + "\n"


PROGRESS_NAMES_MAX = 12  # past this many phases the ended ones are counted, not named


def progress_line(todo: grammar.Todo, case: Optional[Path] = None) -> str:
    """`✓` closed · `▶` opened (its phase file exists) · `⏸` paused for a detour (F26) · no mark = planned (F3).
    Past PROGRESS_NAMES_MAX phases the ended ones are a count and only the living ones keep their names (the polygon,
    2026-10-29: a line of 215 names filled the owner's first screen before he reached what waits for him — counted,
    the first-screen readers answered better; their names stay in TODO and in phases/)."""
    phases = sorted(todo.phases, key=lambda x: x.n)
    if not phases:
        return "(no phases yet)"
    parts = []
    if len(phases) > PROGRESS_NAMES_MAX:
        closed = sum(1 for p in phases if p.done and not _cancelled(p))
        cancelled = sum(1 for p in phases if p.done and _cancelled(p))
        parts.append(f"{closed} closed ✓")
        if cancelled:
            parts.append(f"{cancelled} cancelled ✗")
    for p in phases:
        if p.done and len(phases) > PROGRESS_NAMES_MAX:
            continue
        opened = case is not None and _phase_file(case, p.n, p.name).exists()
        cancelled = _cancelled(p)
        mark = (" ✗" if cancelled else " ✓") if p.done else (" ⏸" if p.held else " ▶" if opened else "")
        parts.append(f"{p.n} {p.name}{mark}")
    return " · ".join(parts)


def _is_project(case: Path) -> bool:
    """Root mode: the case folder is the project folder itself (it holds `.cases/`)."""
    return (case / store.CASES_DIR).is_dir()


def _replace_section(body: str, name: str, new_lines: List[str]) -> str:
    """Replace the lines of `## <name>` in place, leaving every other byte of the README as it is."""
    lines = body.rstrip("\n").split("\n")
    start = next((i for i, ln in enumerate(lines) if ln == f"## {name}"), None)
    if start is None:
        return body
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    return "\n".join(lines[: start + 1] + new_lines + ([""] if end < len(lines) else []) + lines[end:]) + "\n"


def _links_drawn(case: Path, body: str) -> str:
    """README with its Links section drawn again from the folder — the step of `_derive_readme` that owns which Links
    lines are el's: one that points at a file no longer there is not drawn. Unparsable input is returned as is."""
    parsed = grammar.parse_readme(body)
    if parsed.errors:
        return body
    links, _ = order.render_links(case, _is_project(case), [_parent_line(case, ln) for ln in parsed.sections.get("Links", [])])
    return _replace_section(body, "Links", links)


def _derive_readme(case: Path, body: str) -> str:
    """Refresh what el owns inside README: `progress:` (from TODO), `last:` (newest RESULT in the
    journal), and the folder/file lines of Links (from the files' own `summary:` lines, F14).
    What the agent wrote stays; only the derived parts move. Unparsable input is returned as is."""
    parsed = grammar.parse_readme(body)
    if parsed.errors:
        return body
    links, _ = order.render_links(case, _is_project(case), [_parent_line(case, ln) for ln in parsed.sections.get("Links", [])])
    text = _replace_section(body, "Links", links)
    try:
        todo = grammar.parse_todo(store.read(case, "TODO.md"))
        if not todo.errors:
            text = _set_state_line(text, "progress: ", progress_line(todo, case))
            if _default_next_in_state(text) and any(_phase_file(case, p.n, p.name).exists() for p in todo.phases):
                text = _set_state_line(text, "next: ", None)  # el's own pointer, done once a phase opened (L2) — never the agent's
            text = _draw_waits(case, text, [w for p in todo.phases for w in p.waits])
            text = _draw_path(case, text, todo)
            if _ready_value(text) and (not _two_hands(text) or any(not p.done for p in todo.phases) or any(
                    order.child_status(k)[0] != "closed" for k in order.child_cases(case, _is_project(case)))):
                text = _set_state_line(text, READY_PREFIX, None)  # el's own word, untrue once work resumed
    except StoreError:
        pass
    try:
        journal = grammar.parse_journal(store.read(case, "JOURNAL.md"))
        # entries run newest first, events inside an entry are appended — the newest RESULT is the LAST one of its entry
        # (feedback 2026-10-05: two RESULTs in one minute showed the older one as `last:`)
        if not journal.errors:  # the decisions of the case, drawn from its journal (the owner's «yes», 2026-10-08)
            readme_path = store.file_path(case, "README.md")
            hand = (str(readme_path.resolve()) in store.HAND_EDITED  # written past el: a drawn line that differs is a hand
                    or stamp.verify(store.read(case, "README.md"))[1] == "mismatch")  # edit; otherwise the journal moved (relink)
            text = _draw_decisions(text, journal, hand=hand)
        opened = _opened_line(journal, parsed) if not journal.errors else None
        if opened:  # where the case started, first in State (the owner, 2026-10-08: «I opened the README and could not find
            text = _set_first_state_line(text, "opened: ", opened)  # what I started with»)
        last = next((ev for ev in journal.newest_first() if ev.type == "RESULT"), None)
        if last:  # the whole RESULT — headline and body — never cut (the owner's word, 2026-09-25)
            text = _set_state_line(text, "last: ", _event_words(last))
    except StoreError:
        pass
    return _blank_before_headings(_owner_on_top(_draw_owner_waits(case, text)))


# ---- the path: README as the map of the case (H11, the owner's word 2026-10-29) ------------------------------------------
# «README must become the map: where we set out from, how we went» — and the polygon the same evening (H11–H11d, six live
# cases, cold readers of the README alone, blind scoring against an examiner's key): read whole, every form answered alike;
# on the first screen the path in big strokes with links to its phases, the owner's line and a counted progress gave
# +0.60 of 5 (interval +0.50…+0.70) — a brief in prose, a list of facts and a folded Links did not. A stroke is the agent's
# words; which phases stand on it is each phase's own header line (`path:`, line 4 of its file, beside goal: and result:
# — F18: a node's line at the parent is drawn from the node's header); the count and the links are el's.
PATH_REF = "path: "
PATH_LINKS_MAX = 4  # links el draws on a stroke: the first range, «…», the last two — a stroke of 100 phases is one line


def _phase_path_title(pf: Path) -> Optional[str]:
    """The line of the path a phase stands on — the `path:` line 4 of its file, or None."""
    try:
        with pf.open(encoding="utf-8") as fh:
            head = [next(fh, "") for _ in range(4)]
    except OSError:
        return None
    ln = head[3].rstrip("\n")
    return (" ".join(ln[len(PATH_REF):].split()) or None) if ln.startswith(PATH_REF) else None


def _set_phase_path(pf: Path, title: str) -> Optional[str]:
    """Put the phase on the stroke `title`; returns the stroke it stood on before."""
    lines = pf.read_text(encoding="utf-8").split("\n")
    was = None
    if len(lines) > 3 and lines[3].startswith(PATH_REF):
        was = " ".join(lines.pop(3)[len(PATH_REF):].split()) or None
    while len(lines) < 3:
        lines.append("")
    lines.insert(3, f"{PATH_REF}{title}")
    store.write_file(pf, "\n".join(lines))
    return was


def _path_strokes(readme_body: str) -> List[str]:
    """The names of the agent's lines of the path, in order — what `--path K` and `edit path K` count."""
    parsed = grammar.parse_readme(readme_body)
    names = []
    for ln in parsed.sections.get("Path", []):
        if ln.startswith(grammar.PATH_DRAWN):
            continue
        m = grammar.PATH_LINE_RE.match(grammar.PATH_TAIL_RE.sub("", ln))
        if m:
            names.append(" ".join(m.group(1).split()))
    return names


def _path_line(text: str) -> str:
    """`Name — what became true` → `**Name** — what became true`; refused when there is no name to hold phases by, and
    when the words end the way el's drawn tail does (Codex, 2026-10-29: «suite passed · 7 ✓» was read back as el's count
    and the agent's words were gone with exit 0) — the end of a path line is el's, the agent rephrases its own end."""
    text = " ".join(text.split())
    m = grammar.PATH_LINE_RE.match(f"- {text}")
    name, claim = (m.group(1), m.group(2)) if m else text.partition(" — ")[::2]
    name = name.strip().strip("*").strip()
    if (" — " not in text or not re.search(r"\w", name) or not claim.strip() or len(name.split()) > 6
            or "**" in name):
        raise StoreError("a line of the path is a name and what became true: el readme add path \"Name — what became "
                         "true\" (the name, up to six words, is what phases stand on: --phases 3,4,6-9) — el help readme", 2)
    if grammar.PATH_TAIL_RE.search(f" {claim.strip()}" if not claim.startswith(" ") else claim):
        raise StoreError(f"«{order._short(claim.strip(), 60)}» ends the way el's count does («· N ✓ …») — el draws that "
                         f"end on every write and would take your words for it: end the claim in other words", 2)
    return f"**{name}** — {claim.strip()}"


def _path_title(case: Path, ref: str, door: str) -> str:
    """The stroke a `--path` names: its position (1 = the first line of the path) or its name."""
    names = _path_strokes(_readme_text(case))
    ref = " ".join(str(ref).split())
    if not names:
        raise StoreError(f"the README has no path yet — write its first line: el readme add path \"Name — what became "
                         f"true\", then {door} — el help readme", 4)
    if _digits(ref) and 1 <= int(ref) <= len(names):
        return names[int(ref) - 1]
    hit = [s for s in names if s.lower() == ref.lower()]
    if hit:
        return hit[0]
    listed = " · ".join(f"{k} {s}" for k, s in enumerate(names, 1))
    raise StoreError(f"no line «{ref}» on the path — it has {listed}; a stroke of its own: el readme add path \"Name — "
                     f"what became true\"", 4)


def _phase_numbers(spec: str) -> List[int]:
    nums: List[int] = []
    for part in re.split(r"[,\s]+", spec.strip()):
        if not part:
            continue
        m = re.fullmatch(r"(\d+)(?:[-–](\d+))?", part)
        if not m or (m.group(2) and int(m.group(2)) < int(m.group(1))):
            raise StoreError(f"--phases takes phase numbers and ranges: --phases 3,4,6-9 (not «{part}»)", 2)
        a, b = int(m.group(1)), int(m.group(2) or m.group(1))
        nums.extend(range(a, b + 1))
    return list(dict.fromkeys(nums))


def _place_on_path(case: Path, todo: grammar.Todo, nums: List[int], title: str, out: Outcome) -> None:
    """Each phase's own header line names the stroke; the README draws the rest on its next write."""
    files = []
    for n in nums:
        p = todo.phase(n)
        if p is None:
            raise StoreError(f"no phase {n} in TODO.md", 4)
        pf = _phase_file(case, n, p.name)
        if not pf.exists() and p.done:  # el reads a phase from its own place (Codex, 2026-10-29: `el mv` of a phase file)
            raise StoreError(f"phase {n} {p.name} is closed and its file is not at phases/{pf.name} — el reads a phase "
                             f"from there: el mv <where it is> phases/{pf.name}", 4)
        if not pf.exists():
            raise StoreError(f"phase {n} {p.name} is planned — it takes its place on the path when it closes: "
                             f"el phase close {n} \"…\" --path K", 4)
        files.append((n, pf))
    moved = []
    for n, pf in files:
        was = _set_phase_path(pf, title)
        if was and was != title:
            moved.append(f"{n} (was «{was}»)")
    out.say(f"on the path «{title}»: phase(s) {', '.join(str(n) for n, _ in files)}"
            + (f" — moved: {', '.join(moved)}" if moved else ""))


def _rename_on_path(case: Path, todo: grammar.Todo, old: str, new: str) -> List[int]:
    """A stroke renamed through el takes its phases along — their header lines follow the name."""
    hit = []
    for p in todo.phases:
        pf = _phase_file(case, p.n, p.name)
        if pf.exists() and _phase_path_title(pf) == old:
            _set_phase_path(pf, new)
            hit.append(p.n)
    return hit


def _compact_links(members: List[Tuple[int, str]]) -> str:
    """Runs of consecutive phases as ranges, each a link to its first phase file; past PATH_LINKS_MAX the first, «…», the
    last two (the polygon, 2026-10-29: every range of a 215-phase case on its strokes took the first screen — N 1.80
    against A 2.25; four links a stroke, +0.94 there)."""
    runs: List[List[Tuple[int, str]]] = []
    for n, f in sorted(members):
        if runs and n == runs[-1][-1][0] + 1:
            runs[-1].append((n, f))
        else:
            runs.append([(n, f)])
    parts = [f"[{r[0][0]}{'–' + str(r[-1][0]) if len(r) > 1 else ''}](phases/{r[0][1]})" for r in runs]
    if len(parts) > PATH_LINKS_MAX:
        parts = [parts[0], "…"] + parts[-(PATH_LINKS_MAX - 2):]
    return " · ".join(parts)


def _draw_path(case: Path, readme: str, todo: grammar.Todo) -> str:
    """The section as el draws it on every write: the agent's lines with the count and links of their phases, the phase
    in flight, and how many closed phases the path holds. No section — nothing drawn: the path starts with its first line."""
    parsed = grammar.parse_readme(readme)
    if parsed.errors or "Path" not in parsed.sections:
        return readme
    members: Dict[str, List[Tuple[int, str, bool]]] = {}
    flying = []
    for p in todo.phases:
        pf = _phase_file(case, p.n, p.name)
        if not pf.exists():
            continue
        title = _phase_path_title(pf)
        if p.done and title:
            members.setdefault(title, []).append((p.n, pf.name, _cancelled(p)))
        elif not p.done and not p.held:
            flying.append((p, pf, title))
    lines, names = [], set()
    for ln in parsed.sections["Path"]:
        if ln.startswith(grammar.PATH_DRAWN) or not ln.strip():
            continue
        base = grammar.PATH_TAIL_RE.sub("", ln)
        m = grammar.PATH_LINE_RE.match(base)
        if not m:
            lines.append(base)  # the agent's prose stays as written; only a named line holds phases
            continue
        name = " ".join(m.group(1).split())
        names.add(name)
        ms = members.get(name, [])
        done = [(n, f) for n, f, c in ms if not c]
        gone = [(n, f) for n, f, c in ms if c]
        links = _compact_links([(n, f) for n, f, _ in ms])
        lines.append(f"{base} · {len(done)} ✓" + (f" · {len(gone)} ✗" if gone else "") + (f" · {links}" if links else ""))
    if not lines:  # every line of the agent dropped: the section goes with them — el does not keep a path of its own
        return _drop_section(readme, "Path")
    for p, pf, title in flying:
        lines.append(f"- ▶ now: [{p.n} {p.name}](phases/{pf.name})" + (f" — on «{title}»" if title in names else ""))
    if names:
        closed = [p for p in todo.phases if p.done and not _cancelled(p)]
        on = sum(1 for p in closed for f in [_phase_file(case, p.n, p.name)] if f.exists() and _phase_path_title(f) in names)
        lines.append(f"- on the path: {on} of {len(closed)} closed phases")
    return _replace_section(readme, "Path", lines)


def _drop_section(body: str, name: str) -> str:
    lines = body.rstrip("\n").split("\n")
    start = next((i for i, ln in enumerate(lines) if ln == f"## {name}"), None)
    if start is None:
        return body
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    return "\n".join(lines[:start] + lines[end:]) + "\n"


def _off_path(case: Path, todo: grammar.Todo, readme_body: str) -> List[int]:
    names = set(_path_strokes(readme_body))
    if not names:
        return []
    return [p.n for p in todo.phases if p.done and not _cancelled(p)  # a file not at its place stands on no line
            for f in [_phase_file(case, p.n, p.name)] if not f.exists() or _phase_path_title(f) not in names]


def _numbers(nums: List[int]) -> str:
    """3,4,5,7 → 3-5,7 — the form --phases takes."""
    out, i = [], 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        out.append(str(nums[i]) if i == j else f"{nums[i]}-{nums[j]}")
        i = j + 1
    return ",".join(out)


def _off_path_lines(case: Path, todo: grammar.Todo, readme_body: str) -> List[str]:
    """Once the path has a line, a closed phase that stands on none is named — the map does not go stale in silence."""
    if grammar.is_closed(readme_body):
        return []
    off = _off_path(case, todo, readme_body)
    if not off:
        return []
    return [f"{len(off)} closed phase(s) on no line of the path — {_numbers(off)} → el readme edit path K --phases "
            f"{_numbers(off)} (K — the line they belong to) · a stroke of their own: el readme add path \"Name — what "
            f"became true\" --phases {_numbers(off)}"]


def _ask_path(case: Path, todo: grammar.Todo, n: int, out: Outcome) -> None:
    """At a close — when the closer knows best what the phase was — the path is asked for once, never required."""
    body = _readme_text(case)
    names = _path_strokes(body)
    if names:
        out.say(f"on the path? el readme edit path K --phases {n} — {' · '.join(f'{k} {s}' for k, s in enumerate(names, 1))}"
                f" · a stroke of its own: el readme add path \"Name — what became true\" --phases {n}")
        return
    closed = [p.n for p in todo.phases if p.done and not _cancelled(p)]
    if len(closed) >= 3:
        out.say(f"{len(closed)} phases closed and the README has no path — what they amount to, in a few big strokes, is "
                f"what the owner and the next agent read first: el readme add path \"Name — what became true\" --phases "
                f"{_numbers(closed)} — el help readme")


# ---- decisions drawn from the journal (the cold reader and the owner's «yes», 2026-10-08) -----------------------------
# Agents decide in the journal (`el log DECISION`) and leave README Decisions empty: six of eight big live cases. A cold
# reader given the README alone answered «which decisions were taken» with «not in the README» 8 times of 16; with the
# five newest agent decisions drawn under the agent's own lines, 0 of 16. They are history, not the case's rules: dated,
# under a line that says so — an old decision beside a newer State is read as old. el's own bookkeeping (acceptance,
# reopen, reflect, align, howto, scope, cancel, pause) is not a decision of the work and is left out.
DECISIONS_DRAWN_HEAD = grammar.DECISIONS_DRAWN_HEAD
DECISIONS_DRAWN = 5
EL_DECISION_RE = re.compile(  # the formats el itself writes — an agent's «фаза 2 uses …» is a decision (Codex, 2026-10-08)
    r"^(?:howto|reflect|align): |" + grammar.EL_STATE_RE.pattern + r"|^объём фазы \d+ утверждён владельцем: «"
    r"|^фаза \d+ (?:[\w-]+ ){0,3}(?:возвращена в план|на паузе)|^фаза \d+ раньше запланированных"
    r"|^todo (?:\d+\.\d+|add|done|edit|move|drop)\b")  # `todo …`: v0.7–0.8 logged each TODO edit


DRAWN_EDITED: List[tuple] = []  # (words, --corrects words) of drawn lines found edited by hand — said by the write


def _corrects_words(journal: grammar.Journal, edited: str) -> Optional[str]:
    """The words that name, alone, the journal decision a hand-edited drawn line most likely came from — the most words
    in common — so the printed door runs as printed (the second hand, 2026-11-07: «--corrects "words of the old one"» was
    refused as no match). None when no one decision stands out."""
    mine = set(edited.lower().split())
    agents = [ev for e in journal.entries for ev in e.events if ev.type == "DECISION" and not EL_DECISION_RE.match(ev.text)]
    scored = sorted(((len(mine & set(_event_words(ev).lower().split())), i) for i, ev in enumerate(agents)), reverse=True)
    if not scored or scored[0][0] == 0 or (len(scored) > 1 and scored[1][0] == scored[0][0]):
        return None
    words = " ".join(_event_words(agents[scored[0][1]]).split()).split(" ")
    for n in range(1, len(words) + 1):  # the shortest opening only it holds — one word may do (the second hand: a two-word
        want = " ".join(words[:n]).lower()  # decision got the placeholder door, refused when run)
        if sum(want in " ".join(_event_words(ev).split()).lower() for ev in agents) == 1:
            return " ".join(words[:n])
    return None


def _sans_files(text: str) -> str:
    """Words without the ones that name a file (a path, a name with an extension): a relink renames those, a hand edit of a
    decision changes the others (the second hand, 2026-11-07: a State edit and a relink called the untouched decision
    «edited by hand»)."""
    return " ".join(w for w in text.split() if "/" not in w and not re.fullmatch(r"\S+\.[a-z0-9]{1,5}[),.;:]*", w))


def _draw_decisions(readme: str, journal: grammar.Journal, hand: bool = False) -> str:
    lines = readme.rstrip("\n").split("\n")
    start = next((i for i, ln in enumerate(lines) if ln == "## Decisions"), None)
    if start is None:
        return readme
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    known = {" ".join(re.sub(rf"\[({grammar.LINK_NAME})\]\({grammar.LINK_DEST}\)", r"\1", _event_words(ev)).split()).lower()
             for e in journal.entries for ev in e.events if ev.type == "DECISION"}
    known_sans = {_sans_files(k) for k in known}  # the same decision with a file moved (relink renames its link)
    body, drawn_on, edited = [], False, []
    for ln in lines[start + 1:end]:  # what el drew before goes; the agent's own lines stay as written
        if ln == DECISIONS_DRAWN_HEAD:
            drawn_on = True
            continue
        if drawn_on and ln.startswith("  - "):
            words = re.sub(r"^  - \d{4}-\d{2}-\d{2} · ", "", ln)
            plain = re.sub(rf"\[({grammar.LINK_NAME})\]\({grammar.LINK_DEST}\)", r"\1", words)  # the form el draws, links as names
            flat = " ".join(plain.split()).lower()
            if hand and flat not in known and _sans_files(flat) not in known_sans:  # a drawn line edited by hand: its words are no decision of the
                edited.append(words)  # journal — kept as the agent's own line, not dropped (polygon pm-haiku-15: the edit
            continue  # vanished at the next write, with no word from el)
        drawn_on = False
        body.append(ln)
    if edited:
        while body and body[-1] == "":
            body.pop()
        body += [f"- {w}" for w in edited]
        DRAWN_EDITED.extend((w, _corrects_words(journal, w)) for w in edited)
    own = " ".join(" ".join(ln.split()) for ln in body).lower()
    picked, corrected = [], []
    for e in journal.entries:  # newest entry first; inside an entry the newest event is the last
        for ev in reversed(e.events):
            if ev.type != "DECISION" or EL_DECISION_RE.match(ev.text):
                continue
            m = CORRECTION_RE.match(" ".join(_event_words(ev).split()))
            if m:  # what it corrects counts even when a newer correction hides this one (the second hand: cards → coins
                corrected.append((m.group(2), m.group(3), m.group(4), int(m.group(5))))  # → cash showed cards again)
            k = next(i for i, x in enumerate(e.events, 1) if x is ev)
            if (e.date, e.time, e.phase, k) in corrected:
                continue  # a newer decision corrects it: the journal keeps it, README shows the correction (the owner, «а»)
            # history, not pointers: a link of the journal becomes its name — README holds its links to F16, the journal
            # does not, and an old decision must not bring a dead link into the owner's page
            words = re.sub(rf"\[({grammar.LINK_NAME})\]\({grammar.LINK_DEST}\)", r"\1", _event_words(ev))
            if " ".join(words.split()).lower() in own:  # the whole decision: a shared opening is not the same choice
                continue  # the agent wrote it into Decisions already
            picked.append(f"  - {e.date} · {words}")
            if len(picked) == DECISIONS_DRAWN:
                break
        if len(picked) == DECISIONS_DRAWN:
            break
    while body and body[-1] == "":
        body.pop()
    block = [DECISIONS_DRAWN_HEAD, *picked] if picked else []
    return "\n".join(lines[:start + 1] + body + block + ([""] if end < len(lines) else []) + lines[end:]) + "\n"


def _opened_line(journal: grammar.Journal, parsed) -> Optional[str]:
    """`opened: <date> — with the goal above`, or `— the goal then: «…»` once the Context goal is no longer the one the case
    opened with — drawn from the journal's first entry, never typed. The cold reader (2026-10-08): given a finished case's
    README alone, eleven of sixteen readers answered «not in the README» to «what did you ask for, and when»; with this
    line, two. The goal at opening is the journal's `дело открыто:` event, kept whole."""
    if not journal.entries:
        return None
    first = journal.entries[-1]  # entries run newest first
    ev = first.events[0] if first.events else None
    words = _event_words(ev) if ev is not None else ""
    opening = next((o for o in ("дело открыто: ", "проект открыт: ") if words.startswith(o)), "")  # case new · root mode
    then = words[len(opening):].strip() if opening else ""
    if not then:
        return first.date
    norm = lambda s: " ".join(s.split()).rstrip(".…")  # noqa: E731
    context = " ".join(ln.strip() for ln in parsed.sections.get("Context", []) if ln.strip() and not ln.startswith("- "))
    if norm(context).startswith(norm(then)):  # the whole goal: a cut would hide a rewrite past it (Codex, 2026-10-08)
        return f"{first.date} — with the goal above"
    return f"{first.date} — the goal then: «{then}»"


OWNER_PREFIX = "owner: "  # what waits for the owner — the agent's line, kept on top of State by el
OWNER_WAITS = "waits for the owner: "  # el's line beside it: what the work waits for from the owner, drawn from the structure


def _owner_waits(case: Path, todo: grammar.Todo, readme_body: str, journal: Optional[grammar.Journal]) -> List[str]:
    """What the work waits for from the owner, as far as the structure says — the same facts Order tells the agent, said to
    the owner where he looks first (the live run of 2026-10-29: Order showed the agent «phase 1 runs without the owner's
    agreed scope», the agent told the owner in chat, README said nothing). Only what needs the owner, or is his to give:
    the scope of a running phase under «two hands» (only his words agree it) · the word that closes a ready case (only his)
    · done items awaiting a second hand (his word is one of the two doors). What the agent alone knows — a question, a
    decision — is its own `owner:` line."""
    if grammar.is_closed(readme_body):
        return []
    parts = []
    two = _two_hands(readme_body)
    if two and journal is not None:
        unagreed = [p for p in _running_phases(case, todo) if not _scope_agreed(journal, p.n)]
        if unagreed:  # no lock: said as such, or a session reads it as one and stops (the polygon, 2026-11-06)
            parts.append(f"your scope for phase{'s' if len(unagreed) > 1 else ''} "
                         + ", ".join(f"{p.n} {p.name}" for p in unagreed)
                         + " (the work does not stop for it; a close without it is marked)")
    if _ready_value(readme_body):  # el writes ready: only where the owner's word closes the case
        unscoped = [p.n for p in todo.phases if p.done and not _cancelled(p)
                    and (tl := _drawn_tally(case, p)) is not None and _scope_mark_at(p.summary or "", tl) is not None]
        parts.append("your word that closes the case — it is ready"
                     + (f"; phase{'s' if len(unscoped) > 1 else ''} {_numbers(unscoped)} closed without your scope"
                        if unscoped else ""))
    if two:
        waiting = [it for p in todo.phases if not p.done  # planned ones too: work done out of turn waits all the same
                   for it in grammar.flat(p.items) if it.done and not it.accepted]  # (the replay of 2026-10-30: 4.4)
        if waiting:
            parts.append(f"{len(waiting)} done item{'s' if len(waiting) > 1 else ''} for a second hand — a fresh session "
                         f"or your word")
    return parts


def _draw_owner_waits(case: Path, readme: str) -> str:
    try:
        todo = grammar.parse_todo(store.read(case, "TODO.md"))
        journal = grammar.parse_journal(store.read(case, "JOURNAL.md"))
    except StoreError:
        return readme
    if todo.errors:
        return readme
    parts = _owner_waits(case, todo, readme, None if journal.errors else journal)
    return _set_state_line(readme, OWNER_WAITS, " · ".join(parts) if parts else None)


def sync_owner_waits(case: Path, out: Outcome) -> None:
    """After a write that did not draw README (an acceptance, an agreed scope, a done): the one line about the owner made
    true at the moment the work changed — not at the next entry, which the agent who wrote may never make (the live run of
    2026-10-29 ended in chat). One State line, not the whole render: on a case of 215 phases README costs 4–9 s, this ~0.
    A README el cannot vouch for (its stamp does not match — a hand edit) is left to its own next write: a side line never
    rebuilds a file and moves the hand's text to recovery behind a command that succeeded (Codex, 2026-10-30)."""
    try:
        raw = store.read(case, "README.md")
    except StoreError:
        return
    if not stamp.verify(raw)[0]:
        return
    body = stamp.split(raw)[0]
    new = _owner_on_top(_draw_owner_waits(case, body))
    if new != body:
        try:
            out.absorb(store.write(case, "README.md", new))
        except StoreError as e:
            if getattr(e, "denied", False):  # the system denied it: the command is refused whole, never «done» beside it
                raise
            out.warn(f"README `waits for the owner:` not refreshed — {e}")  # the command is done; the line waits for the next write


def _owner_on_top(readme: str) -> str:
    """The agent's `- owner:` line right under `opened:` (or first in State), wherever it was written. The polygon,
    2026-10-29 (H11–H11d, six live cases): «what waits for you» was found by 0.46–0.79 of cold readers without the line
    and 0.83–0.92 with it — the fact lived in prose further down, or nowhere; on the first screen it is what the owner
    came for. Its words are the agent's: el moves the line, never writes it."""
    lines = readme.rstrip("\n").split("\n")
    start = next((i for i, ln in enumerate(lines) if ln == "## State"), None)
    if start is None:
        return readme
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    picked = []
    for prefix in (OWNER_WAITS, OWNER_PREFIX):  # el's observation first, the agent's words under it
        at = next((i for i in range(start + 1, end) if lines[i].startswith(f"- {prefix}")), None)
        if at is not None:
            picked.append(lines.pop(at))
            end -= 1
    if not picked:
        return readme
    opened = next((i for i in range(start + 1, end) if lines[i].startswith("- opened: ")), None)
    at = opened + 1 if opened is not None else start + 1
    lines[at:at] = picked
    return "\n".join(lines) + "\n"


def _set_first_state_line(readme: str, prefix: str, value: str) -> str:
    """The `- <prefix>` line as the first line of `## State` — moved there if it stood elsewhere."""
    out, in_state = [], False
    for ln in readme.rstrip("\n").split("\n"):
        if ln.startswith("## "):
            in_state = ln == "## State"
            out.append(ln)
            if in_state:
                out.append(f"- {prefix}{value}")
            continue
        if in_state and ln.startswith(f"- {prefix}"):
            continue
        out.append(ln)
    return "\n".join(out) + "\n"


def _draw_waits(case: Path, readme: str, waits: List[str]) -> str:
    """The State line `- ждёт: [<case>](<case>/README.md)` for every nested case a phase waits for (F6) — drawn from
    TODO on every README write, like `progress:`, never typed (feedback 2026-09-30: written once as a bare name, it did
    not click, and the patch that removed it at the child's close removed every `ждёт:` line — the agent's own too).
    A drawn line keeps its place; one whose case no longer waits goes; a new one goes at the end of State. The bare
    name el wrote before 1.31.0 is el's line as well when it names a case of this one, and is drawn as a link."""
    root_mode = _is_project(case)
    kids = {k.name for k in order.child_cases(case, root_mode)}
    lines = readme.rstrip("\n").split("\n")
    out: List[str] = []
    drawn, in_state = set(), False

    def add_missing():
        k = len(out)
        while k > 0 and out[k - 1] == "":
            k -= 1
        out[k:k] = [f"- ждёт: {_case_link(w, root_mode)}" for w in waits if w not in drawn]
        drawn.update(waits)

    for ln in lines:
        if ln.startswith("## "):
            if in_state:
                add_missing()
            in_state = ln == "## State"
        elif in_state:
            m = grammar.DRAWN_WAIT_RE.match(ln) or OLD_WAIT_LINE_RE.match(ln)
            if m and (ln.startswith("- ждёт: [") or m.group(1) in waits or m.group(1) in kids):
                name = m.group(1)
                if name in waits and name not in drawn:
                    out.append(f"- ждёт: {_case_link(name, root_mode)}")
                    drawn.add(name)
                continue
        out.append(ln)
    if in_state:
        add_missing()
    return "\n".join(out) + "\n"


OLD_WAIT_LINE_RE = re.compile(r"^- ждёт: (\d{4}-\d{2}-\d{2}-[A-Za-z0-9-]+)$")  # the bare name `spawn` wrote before 1.31.0
OLD_PARENT_LINE_RE = re.compile(r"^- parent: ([^\s\[]+)( · .*)?$")


def _parent_line(case: Path, line: str) -> str:
    """The child's Links line about its parent, as a link to the parent's README (feedback 2026-09-30: the bare folder
    name did not click). The bare line el wrote before 1.31.0 is drawn as a link on the next write; anything else as is."""
    m = OLD_PARENT_LINE_RE.match(line)
    if not m or not store.is_case_dir(case.parent) or m.group(1) != case.parent.name:
        return line
    return f"- parent: [{m.group(1)}](../README.md){m.group(2) or ''}"


PROVENANCE_RE = re.compile(r"^session: [\w.:-]+$")  # the trailer el adds under an event: one id, no words


def _event_words(ev: grammar.Event) -> str:
    """An event as one line of words: the headline without its «there is a body» mark, then the body — the provenance
    lines el adds (`session: …`) left out. What README shows of the journal is the whole event, not a cut of it."""
    head = ev.text[:-2].rstrip() if ev.text.endswith(" …") else "" if ev.text == "…" else ev.text  # «…» alone: all is below
    body = list(ev.body)
    while body and PROVENANCE_RE.match(body[-1]):  # el's own trailer, last — not a wrapped line of the author's words that
        body.pop()                                  # happens to begin «session:» (Codex acceptance, round 14)
    return " ".join([head, *body]).strip()


def _blank_before_headings(text: str) -> str:
    """Exactly one blank line before every `## ` heading — the shape a reader expects, whatever
    the agent's draft looked like."""
    out: List[str] = []
    for ln in text.rstrip("\n").split("\n"):
        if ln.startswith("## "):
            while out and out[-1] == "":
                out.pop()
            if out:
                out.append("")
        out.append(ln)
    return "\n".join(out) + "\n"


def _write_readme(case: Path, body: str, out: Outcome, anchor: bool = False):
    """Every README write goes through here: derived parts refreshed, `as of` anchored when the
    agent rewrote State (S5), then the stamp door."""
    if anchor:
        try:
            header = order.newest_header(grammar.parse_journal(store.read(case, "JOURNAL.md")))
        except StoreError:
            header = None
        if header:
            body = _set_state_line(body, "as of: ", header)
    out.absorb(store.write(case, "README.md", _derive_readme(case, body)))
    _say_drawn_edits(out)
    _refresh_parents(case, out)
    _redraw_todo(case, out)


def _redraw_todo(case: Path, out: Outcome, look: bool = False) -> None:
    """The phase lines of TODO follow their files' `goal:` at every README door too (F18), not only at a TODO write and
    the entry — the owner reads TODO (his word, 2026-11-30: «the user looks mostly at TODO to understand where we are»),
    and a report of 2026-11-25 found the line stale after `el order` said ✓ and `readme touch` said «confirmed», while the
    thread already showed the new goal: el's own refusal says «edit it there, the TODO line follows», and 2 of 11 commands
    kept that promise. Cheap: only the files of open phases are read. Written only when a line changed (a second call
    writes nothing); a look says a denied write in its own line, a write command's failure goes to its rollback."""
    try:
        body, _ = stamp.split(store.read(case, "TODO.md"))
    except (StoreError, OSError):
        return
    todo = grammar.parse_todo(body)
    if todo.errors or not _derive_todo(case, todo):
        return
    try:
        out.absorb(store.write(case, "TODO.md", render_todo(todo, _case_two_hands(case), _is_project(case))))
        out.say("TODO refreshed: open phase lines follow their phase files (goal · path)")
    except StoreError as e:
        if getattr(e, "denied", False):
            if not look:  # the system let nothing be written: the write command is refused whole and put back
                raise
            return
        # a goal the TODO line cannot carry (` — hold: ` is el's mark of a pause — Codex, round 4): the line stays as it
        # was, the command stands, and the goal is said
        out.warn(f"TODO not refreshed — {str(e).splitlines()[0]} · a phase file's goal holds what the TODO line cannot "
                 f"carry (` — hold: ` is el's mark of a pause): word it otherwise in phases/")


def _say_drawn_edits(out: Outcome) -> None:
    """A line el draws from the journal, edited by hand, is kept as the agent's own Decisions line — and said, with the
    door that corrects a decision where it lives (the owner's word «а», 2026-11-06)."""
    while DRAWN_EDITED:
        words, old = DRAWN_EDITED.pop(0)
        door = (f"el log DECISION {_q(words)} --corrects {_q(old)}" if old
                else "el log DECISION \"what is true\" --corrects \"a few words of the old one, as the journal has them\"")
        out.warn(f"README Decisions: a line el draws from the journal was edited by hand — «{order._short(words, 60)}» — kept "
                 f"as your own Decisions line; the journal's decision still reads the old way. To correct it where it lives: "
                 f"{door} — README then shows the correction")


def _refresh_parents(case: Path, out: Outcome) -> None:
    """L5 (measured 2026-10-06: a child with three phases, its line at the parent still «no phases yet»): what a parent
    shows about a child is drawn from the child's README — and was drawn only when the parent itself was written, so the
    owner reading the parent's README read yesterday. Every write of a child's README now redraws its parents, up while
    something changes (a grandparent shows the parent's State, which a child's write leaves as it was). A parent whose
    README el cannot vouch for (a hand edit, a case from before el) is left to its own next write — a command in the
    child never rebuilds a file in another case. The hand stays where the command wrote."""
    try:
        root = store.find_root(case)
    except StoreError:
        return
    child = case
    for _ in range(16):  # nesting is not bounded by the rules, a loop is (a link cycle is not a tree)
        parent = store.parent_case(child, root)
        if parent is None or parent == child:
            return
        try:
            text = store.read(parent, "README.md")
        except StoreError:
            return
        if not stamp.verify(text)[0]:
            return
        body, _ = stamp.split(text)
        derived = _derive_readme(parent, body)
        if derived == body:
            return
        try:
            store.write(parent, "README.md", derived)  # the parent's own warnings are its own, said at its own entry
        except StoreError as e:
            if getattr(e, "denied", False):  # the system let the parent's line not follow: the write is refused whole
                raise                         # and put back, a look says it in its own line (the second hand, 2026-11-08)
            return
        child = parent


def _sync_progress(case: Path, todo: grammar.Todo, out: Outcome):
    _write_readme(case, _readme_text(case, out), out)


# the pointer el writes into a new case's State — el's own words, so el takes them down once they are done
DEFAULT_NEXT = 'open phase 1 — `el phase open 1 <Name> --goal "…"`'


def _say_default_next_down(had: bool, case: Path, out: Outcome) -> None:
    """A phase opened: el's own «next: open phase 1» is done and would read as the next step on every entry (L2: a sign
    «opening soon» left on an open shop). The render takes it down (`_derive_readme`) — only el's words, never a `next:` the
    agent wrote; this says so at the moment it happens."""
    if had and not _default_next_in_state(_readme_text(case)):
        out.say("State: el's own «next: open phase 1» is taken down — your next step in your words: el readme set next \"…\"")


def _default_next_in_state(readme_body: str) -> bool:
    parsed = grammar.parse_readme(readme_body)
    return not parsed.errors and f"- next: {DEFAULT_NEXT}" in parsed.sections.get("State", [])


# ---- journal ------------------------------------------------------------------------------------
BODY_WRAP = grammar.BODY_WRAP


LONG_RUN = 300  # chars of one run command past which the command, not the words, is what overflows an event


def _fits(kind: str, text: str) -> bool:
    try:
        _render_event(kind, text)
        return True
    except TooLong:
        return False


class TooLong(StoreError):
    """F7: the text does not fit one event — raised before anything is written, so a command that writes an event on
    the agent's behalf (a verdict) can say it in its own role's words."""


def _event_too_long(what: str) -> TooLong:
    """The refusal names the size and a door (feedback 2026-10-11: «too long even for a headline plus 5 body lines» said
    neither how much fits nor a way out the writer could take)."""
    return TooLong(f"event text is too long even for a headline plus {grammar.EVENT_BODY_LINES} body lines (F7): {what} — "
                   f"put the story into the phase file (## Notes) or a file of the case, and log a short line with its path", 3)


def _free_spaces(text: str) -> List[int]:
    """Where a line of `text` may end: its spaces outside a markdown link — a link with spaces in its name is one word."""
    spans = [m.span() for m in grammar.LINK_RE.finditer(text)]
    return [i for i, c in enumerate(text) if c == " " and not any(a < i < b for a, b in spans)]


def _units(text: str) -> List[str]:
    """`text` split at the spaces where a line may end — a link is one unit, whatever its name holds."""
    out, start = [], 0
    for i in _free_spaces(text):
        out.append(text[start:i])
        start = i + 1
    return out + [text[start:]]


def _wrap(text: str) -> List[str]:
    """Body lines of `text`: each ends at the last space before BODY_WRAP; a link longer than that stands whole on its own
    line, never cut (feedback 2026-10-15: a hard cut at 160 chars split a link's target over two lines; the journal link
    died and README `last:` drew it with a space inside) — body lines have no length limit (F7). Any other word that long
    is cut, as before: it points at nothing, and the event's size stays counted in lines."""
    lines = []
    while text:
        if len(text) <= BODY_WRAP:
            lines.append(text)
            break
        free = _free_spaces(text)
        cut = max((i for i in free if 0 < i < BODY_WRAP), default=None)
        if cut is None:
            end = min((i for i in free if i >= BODY_WRAP), default=len(text))
            cut = end if grammar.LINK_RE.search(text[:end]) else BODY_WRAP
        lines.append(text[:cut])
        text = text[cut:].strip()
    return lines


def _split_headline(typ: str, text: str) -> Tuple[str, str]:
    """(headline words, the rest) — split at a space outside a link, under the SOFT threshold, so a split line never
    triggers «close to the limit» later. A first word longer than that stands alone up to the hard limit; a link longer
    still is refused (el does not cut a link); any other word that long is cut, as before."""
    budget = grammar.EVENT_WARN_CHARS - len(typ) - 3
    units = _units(text)
    head, i = "", 0
    while i < len(units) and len(head) + len(units[i]) + 1 <= budget - 2:
        head += (" " if head else "") + units[i]
        i += 1
    if head:
        return head, " ".join(units[i:])
    first, hard = units[0], grammar.EVENT_CHARS - len(typ) - 5
    if len(first) <= hard:
        return first, " ".join(units[1:])
    if grammar.LINK_RE.search(first):
        raise TooLong(f"the text starts with a link of {len(first)} chars — a headline holds {hard}, and el does not cut a "
                      f"link (F7): words first, the link after them — el log {typ} \"what came out: [name](path)\"", 3)
    return first[: budget - 2], " ".join([first[budget - 2:], *units[1:]])


def _render_event(typ: str, text: str, room: int = 0):
    """Turn text into journal lines: `  TYPE · headline` + up to 5 wrapped body lines (F7).

    A long text is split at word boundaries instead of being refused — the limit shapes the
    record, it must not block the write (live feedback 2026-08-31). An author's line break is kept
    as a body line of its own: fields written one per line stay one per line (feedback 2026-09-14:
    `closed BUG-1 / root: a / fix: b` came out as one run-on sentence, and nothing said so).
    A link is never cut (feedback 2026-10-15): it stands whole on a body line of its own.
    """
    typed = [(i, " ".join(p.split())) for i, p in enumerate(text.split("\n"), 1) if p.strip()]  # numbered as the writer typed
    paras = [p for _, p in typed]
    text, extra = (paras[0] if paras else ""), paras[1:]
    if extra:
        lines, _ = _render_event(typ, text, room=0 if text.endswith(" …") else 2)  # room for the « …» it will get
        if not lines[0].endswith(" …"):
            lines[0] += " …"  # a headline with a body says so — the entry shows headlines only
        body = [ln[4:] for ln in lines[1:]]
        for para in extra:
            body += _wrap(para)
        if len(body) > grammar.EVENT_BODY_LINES:
            # which of the writer's lines grew into more body lines, and where el wraps (two live reports, 2026-10-15 and
            # 10-17: four lines refused as «6 body lines», the writer guessed twice which line and why)
            grew = ([f"the first line ({len(text)} chars) spills {len(lines) - 1} past the headline"] if len(lines) > 1 else [])
            grew += [f"line {i} ({len(para)} chars) takes {len(_wrap(para))}" for i, para in typed[1:] if len(_wrap(para)) > 1]
            raise _event_too_long(f"{len(body)} body lines, {grammar.EVENT_BODY_LINES} fit — el wraps a line at {BODY_WRAP} "
                                  f"chars" + (f": {' · '.join(grew)}" if grew else ""))
        return [lines[0]] + [f"    {b}" for b in body], True
    if len(f"{typ} · {text}") <= grammar.EVENT_CHARS - room:
        return [f"  {typ} · {text}"], False
    head, rest = _split_headline(typ, text)
    body = _wrap(rest)
    if len(body) > grammar.EVENT_BODY_LINES:
        # the count measured on these words, not a nominal size: lines end at a space, so a text under the nominal size can
        # still need a sixth line (a live wall report, 2026-10-26: «972 chars, about 980 fit» — the refusal and its numbers
        # contradicted each other)
        fit = _plain_fit(typ, text)
        raise _event_too_long(f"{len(text)} chars wrap into a headline and {len(body)} body lines, {grammar.EVENT_BODY_LINES} "
                              f"fit (a line ends at the last space before {BODY_WRAP} chars) — the first {fit} chars of these "
                              f"words fit, {len(text) - fit} do not")
    return [f"  {typ} · {head} …"] + [f"    {b}" for b in body], True


def _plain_fit(typ: str, text: str) -> int:
    """How many chars of a one-paragraph `text` one event holds, wrapped as el wraps it — the longest prefix that renders."""
    def fits(t: str) -> bool:
        if len(f"{typ} · {t}") <= grammar.EVENT_CHARS:
            return True
        try:
            return len(_wrap(_split_headline(typ, t)[1])) <= grammar.EVENT_BODY_LINES
        except TooLong:
            return False
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        lo, hi = (mid, hi) if fits(text[:mid].rstrip()) else (lo, mid - 1)
    return lo


def _rewrap_events(text: str) -> str:
    """The journal after el's own rewrite of a link (mv, relink): an event line it pushed past the limit sends the tail of
    its headline into the body — the words stay, only the line break moves (feedback 2026-10-15: relink of a moved file
    was refused, «event line is 201 chars», by the path el itself wrote; the link stayed dead)."""
    lines, out, i = text.split("\n"), [], 0
    while i < len(lines):
        m = grammar.EVENT_RE.match(lines[i])
        if not m or len(lines[i].strip()) <= grammar.EVENT_CHARS:
            out.append(lines[i])
            i += 1
            continue
        typ, txt = m.groups()
        j = i + 1
        while j < len(lines) and grammar.BODY_RE.match(lines[j]):
            j += 1
        body = [ln[4:] for ln in lines[i + 1:j]]
        words = txt[:-2].rstrip() if txt.endswith(" …") else txt
        try:
            head, rest = _split_headline(typ, words)
        except TooLong:  # a link at the very start, longer than any headline: whole into the body, the headline says «…»
            head, rest = "", words  # (Codex, 76.5 r18: `relink … none` of a 191-char link was refused by its own two backticks)
        if rest and len(body) < grammar.EVENT_BODY_LINES:
            body.insert(0, rest)
        elif rest:
            body[0] = f"{rest} {body[0]}"
        out += [f"  {typ} · {head} …" if head else f"  {typ} · …"] + [f"    {b}" for b in body]
        i = j
    return "\n".join(out)


PHASES_NAMED = 5  # a refusal names this many phases near the one asked, never the whole list (Codex #139: 356 of them)


def _resolve_phase(todo: grammar.Todo, ref: str, out: Optional[Outcome] = None, case: Optional[Path] = None) -> str:
    """Accept what the user sees — `p1`, `1`, an item `356.3` or a sub-item `356.3.2` (the phase it belongs to: phase
    numbers are whole), or a unique phase name — and return canonical `pN` of a phase that exists (`p0` — the case
    itself). An item number once made a tag `p356.3` no phase ever counts, `002` a tag `p002`, `999` a tag of no phase;
    a sub-item number met a refusal listing every phase of a long case (Codex #139 and its acceptance, 2026-11-08)."""
    ref = ref.strip()
    m = re.fullmatch(r"p?(\d+)((?:\.\d+){1,2})?", ref)
    if m:
        n = int(m.group(1))
        if (n or m.group(2)) and not any(p.n == n for p in todo.phases):  # an item of phase 0 needs a phase 0 (a real
            # phase, batch 24); a bare `0` is the case itself and stays
            raise StoreError(f"--phase {ref}: there is no phase {n}{' for that item' if m.group(2) else ''} — "
                             f"{_phases_near(todo, n, case)} · a phase to come: el phase plan {n} \"Name\" --goal \"…\"", 2)
        if m.group(2) and out is not None:
            out.say(f"filed under p{n}: {ref.lstrip('p')} is an item of phase {n} — --phase takes the phase")
        return f"p{n}"
    named = [p for p in todo.phases if p.name.lower() == ref.lower()]
    if len(named) == 1:
        return f"p{named[0].n}"
    flying = _flying(case, todo) if case is not None else None
    real = flying or (max(todo.phases, key=lambda x: x.n) if todo.phases else None)  # an example that runs as printed
    raise StoreError(f"cannot resolve phase `{ref}` — --phase takes a phase number or its name, e.g. "
                     f"`el log --phase p{real.n if real else 0} DECISION \"…\"`; {_phases_near(todo, None, case)}", 2)


def _phases_near(todo: grammar.Todo, n: Optional[int], case: Optional[Path] = None) -> str:
    """A few phases to choose from — the one in flight first, then those nearest the number asked — and the door to the
    rest: never the whole list of a long case."""
    ordered = sorted(todo.phases, key=lambda x: x.n)
    if not ordered:
        return "no phases yet"
    current = _flying(case, todo) if case is not None else None
    near = sorted(ordered, key=lambda p: (abs(p.n - n), p.n)) if n is not None else ordered[::-1]
    rest = sorted([p for p in near if p is not current][:PHASES_NAMED - (1 if current is not None else 0)], key=lambda x: x.n)
    shown = ([current] if current is not None else []) + rest
    more = len(ordered) - len(shown)
    return ("phases: " + " · ".join(f"p{p.n} {p.name}" + (" (in flight)" if p is current else "") for p in shown)
            + (f" (+{more} more — the plan: el todo)" if more > 0 else ""))


ITEM_REF_RE = re.compile(r"(?<![\d.])(\d+)\.(\d+)(?:\.(\d+))?(?![\d.]*\d)")  # N.M or N.M.K (F25), not a version 1.20.0.1


def _named_refs(text: str, items: List[grammar.Item]) -> set:
    """The item numbers the text names among `items` (and their sub-items): `N.M`, and `N.M.K` only where that sub-item
    exists — a three-part number that names nothing here is a version (1.20.0), not a reference."""
    known = {x.ref for x in grammar.flat(items, cancelled=True)}
    found = set()
    for m in ITEM_REF_RE.finditer(text):
        ref = m.group(0) if m.group(3) else f"{m.group(1)}.{m.group(2)}"
        if ref in known:
            found.add(ref)
    return found


def _phase_by_refs(todo: grammar.Todo, text: str, out: Outcome, case: Optional[Path] = None) -> str:
    """The phase an event belongs to when `--phase` is not given: the one whose items the text names, else the
    phase in flight (feedback 2026-09-22: a RESULT about items 2.x landed under p1 because p1 was open — the
    journal then told the wrong story under the wrong phase). Items of several phases: the one in flight, said."""
    named = sorted({int(r.split(".")[0]) for r in _named_refs(text, [it for p in todo.phases if not p.done for it in p.items])})
    default = _phase_of(todo, case)
    if len(named) == 1 and f"p{named[0]}" != default:
        out.say(f"filed under p{named[0]}: the text names its item(s) — another phase: el log --phase N …")
        return f"p{named[0]}"
    if len(named) > 1:
        out.say(f"filed under {default} (in flight): the text names items of {', '.join(f'p{n}' for n in named)} — "
                f"another phase: el log --phase N …")
    return default


def _paused_note(case: Path, todo: grammar.Todo, phase: str, typ: str) -> List[str]:
    """An event that went into a paused phase while another is in flight says so where it is written (the radio with
    Codex, #227–#228, 2026-11-12: for two days every event of his — four bugs of other phases and a merge of main among
    them — went under a phase paused for the next one, by a `--phase` kept from an earlier command; el answered
    «logged: … · p350» and nothing more, and the owner's TODO did not move). Work in a paused phase stays legal (el help
    phases) — the line names what stands and the door for the work in flight; one that only waits hears the inspector."""
    p = todo.phase(int(phase[1:])) if re.fullmatch(r"p\d+", phase) else None
    if p is None or p.done or not p.held:
        return []
    flying = _flying(case, todo)
    if flying is None or flying.n == p.n:
        return []
    state = "waits for its second hand" if _awaits_hand(p) else "is paused"
    lines = [f"phase {p.n} {p.name} {state} — phase {flying.n} {flying.name} is in flight: this {typ} went into {p.n}'s "
             f"story, and the journal keeps it there · the work of {flying.n}: el log --phase {flying.n} {typ} \"…\""]
    rule = _inspector_line(case, todo, p)
    return lines + ([rule] if rule else [])


def _item_beside(case: Path, todo: grammar.Todo, phase: str, text: str) -> Optional[grammar.Item]:
    """The item in hand when a RESULT typed by the agent names no item of its running phase — None when it names one,
    or the phase is not running, or nothing in it is open (feedback 2026-10-02: an agent logged its steps as free
    RESULTs while TODO kept one coarse `[ ]` line — the work went on beside the plan, and nothing above the item moved;
    measured the same day on 19 live cases: 98 of 489 RESULTs were free ones logged before the next item ended)."""
    p = todo.phase(int(phase[1:])) if re.fullmatch(r"p\d+", phase) else None
    if p is None or p.done or p.held or not _phase_file(case, p.n, p.name).exists():  # paused: not running — the radio
        return None  # with Codex, #228: a RESULT filed under a paused phase heard «350.2 ended?» of the item it waits on
    if _named_refs(text, p.items):
        return None
    open_items = [it for it in p.items if not it.done]
    blocked = _blocking(case, todo)
    ready = [it for it in open_items if not it.held and f"{it.ref}" not in blocked]
    return (ready or open_items or [None])[0]


# The types agents reach for that the journal does not keep, and the door that does (the polygon, 2026-10-07: told «put
# your questions to me in the case», Haiku wrote `el log QUESTION`, was refused with the list alone and put the question
# into Decisions — a question is not a decision; Sonnet made a file of its own). A question is not an event until answered.
TYPE_DOORS = (
    ({"QUESTION", "QUESTIONS", "Q", "ASK", "OWNER", "ВОПРОС"},
     "a question to the owner is not an event until it is answered: it blocks an item → el todo hold N.M \"waiting for the "
     "owner: <question>\" (the entry names the wait) · it blocks nothing yet → el readme add problems \"question to the owner: "
     "<question>\" · the answer, when it comes → el log DECISION \"…\" and drop the line"),
    ({"NOTE", "NOTES", "INFO", "COMMENT", "ЗАМЕТКА"},
     "a note lives where it is needed: under an item → el todo note N.M \"…\" · on a phase → el phase note N \"…\""),
    ({"FACT", "FACTS", "ФАКТ"},
     "a fact is knowledge under the item it came from: el todo fact N.M \"…\" (el facts draws the chain)"),
    # a live Codex session, 2026-10-15…19: FINDING, OBSERVATION, PROGRESS ×3, REFLECT, PLAN — nine refusals of the list alone
    ({"FINDING", "FINDINGS", "OBSERVATION", "PROGRESS", "STATUS", "UPDATE", "OUTCOME", "НАХОДКА"},
     "what the work found or reached is a RESULT: el log RESULT \"N.M: …\" — an item that ended: el todo done N.M <kind> \"…\"; "
     "a step still in work: el todo note N.M \"…\""),
    ({"REFLECT", "REFLECTION", "LESSON", "RETRO", "ALIGN"},
     "a lesson of the phase is a DECISION with its word: el log DECISION \"reflect: …\" (\"align: …\") — or at the close: "
     "el phase close N \"…\" --reflect \"…\" --align \"…\""),
    ({"PLAN", "TODO", "NEXT", "TASK", "ПЛАН"},
     "a plan is not an event: an item → el todo add N \"…\" · a phase → el phase plan N \"Name\" --goal \"…\" · the next step → "
     "el readme set next \"…\""),
)


# el's own opening of a correcting DECISION: a quote for the reader, and the corrected event's place in the journal — its
# entry (date, time, phase) and its number in that entry; the place, not the words, says which one (the second hand,
# 2026-11-07: an opening shared by two decisions, bodies alike, a literal «…» hid decisions nobody corrected)
CORRECTION_RE = re.compile(r"^поправка к «([^«»]*)» \((\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}) · (p[\d.]+), событие (\d+)\): ")


CORRECTABLE = ("DECISION", "RESULT", "PROBLEM")  # PHASE is el's own record


def _correction_text(case: Path, words: str, text: str, typ: str = "DECISION"):
    """`el log <TYPE> "…" --corrects "words"` — the record of the same type it corrects, found by its words, named at the
    front of the new one; the journal keeps both. README shows a corrected decision as its correction alone (the owner's
    word, 2026-11-06, «а»: a wrong decision drawn into README had no door — the agent edited the line by hand, the next
    write redrew the old one). A result or a problem that turned out wrong is corrected the same way (a wall report,
    2026-12-11: «--corrects is for a DECISION» — the agent wrote a second RESULT, the link held by words alone). An
    item's result is the same record twice — its line in TODO and its RESULT: the correction names the items first and
    returns them, and `log` rewrites their results in the same write, so the journal, TODO and `last:` say one thing
    (Codex, 2026-12-17: a door that only restated the TODO line left the journal and `last:` saying the old words).
    Returns the event's text, the items whose result it corrects ("" for none), the old event with the journal it was read
    from, and its phase."""
    kind = typ.lower()
    journal = _journal(case)
    want = " ".join(words.split()).lower()

    def own(ev) -> bool:
        return ev.type == typ and not (typ == "DECISION" and EL_DECISION_RE.match(ev.text))
    found = [(e, ev) for e in journal.entries for ev in reversed(e.events)
             if own(ev) and want in " ".join(_event_words(ev).split()).lower()]
    if not found:
        newest = [f"{e.date} · {order._short(ev.text, 70)}" for e in journal.entries for ev in reversed(e.events) if own(ev)][:5]
        raise StoreError(f"--corrects «{words}»: no {kind} of the journal holds these words — nothing written"
                         + (": the newest are\n  " + "\n  ".join(newest) if newest else "") +
                         "\n  take a few words from the one it corrects, as they stand", 4)
    if len(found) > 1:
        raise StoreError(f"--corrects «{words}»: {len(found)} {kind}s hold these words — nothing written; more words of "
                         f"the one it corrects:\n  " + "\n  ".join(f"{e.date} · {order._short(ev.text, 70)}" for e, ev in found[:6]), 4)
    e, ev = found[0]
    whole = " ".join(_event_words(ev).split())  # headline and body: a long list of items goes on in the body (Codex, r7)
    item = ITEM_RESULT_RE.match(whole) if typ == "RESULT" else None
    refs = item.group(0)[:-1].strip() if item else ""
    old = " ".join((whole[item.end():] if item else ev.text).split()).replace("«", '"').replace("»", '"')  # the quote is
    quote = old if len(old) <= 60 else old[:old.rfind(" ", 0, 60) if " " in old[:60] else 60].rstrip() + "…"  # for the
    k = next(i for i, x in enumerate(e.events, 1) if x is ev)  # reader; its marks are not el's
    said = f"поправка к «{quote}» ({e.date} {e.time} · {e.phase}, событие {k}): {text}"
    return (f"{refs}: {said}" if refs else said), refs, (ev, journal), e.phase


def _result_doors(case: Path, refs: str, words: str, out: "Outcome") -> None:
    """A corrected RESULT that was an item's: the journal holds the correction; the item's result line in TODO is the
    item's own, and el prints the one command that changes it — with the right words already in it. el does not rewrite
    TODO from the journal: which record wrote which line is no fact el holds (Codex, eight rounds, 2026-12-17: a long
    result in the body, a fact after it, an item done again, a typed «N.M: … — success», a hand-typed anchor, a typed
    `session:` line, a restated line, the event chosen with its proofs — every rule that guessed had its twin; the
    lesson of 2026-12-09). Each item of a shared result answers for itself; one gone or in a closed phase is named."""
    todo = _todo(case, out)
    items, away = [], []
    for token in (t.strip() for t in refs.split(",")):
        try:
            items += [it for it in _select_items(todo, token, case)[1] if it not in items]
        except StoreError:  # a closed phase or a gone item: no line in TODO carries its result
            away.append(token)
    done = [it for it in items if it.done and it.result]
    groups: dict = {}
    for it in done:  # items whose line a done with the same proof restates — one door for each such group
        groups.setdefault(_restate_arg(case, it), []).append(it)
    proofish = _is_kind_token(words)  # what `done` reads as a proof, by its own reader of the form — not whether the proof
    # would hold (Codex, round 10: «run:pending» is no valid run, yet done takes it for one and refuses)
    for arg, its in groups.items():
        refs_ = [it.ref for it in its]
        lines = ", ".join(f"{it.ref} «{order._short(it.result, 40)}»" for it in its[:3]) + (f" +{len(its) - 3}" if len(its) > 3 else "")
        if proofish:  # (Codex, round 9: `el todo done 1.1 owner "owner"` kept the old result and added nothing)
            door = (f"`el todo done {_refs_arg(refs_)}` with a proof it has and the result as a sentence — «{words}» alone "
                    f"reads as a proof there")
        elif arg:  # words that begin with «-» come after `--`, or argparse takes them for an option (Codex, round 10)
            door = f"el todo done {_refs_arg(refs_)} {arg} {'-- ' if words.startswith('-') else ''}{_q(words)}"
        else:  # no proof it holds can restate the line now (Codex, round 9: a file changed since done, or gone)
            door = (f"no proof of {', '.join(refs_)} can restate it now (a file changed since done, or gone) — its "
                    f"doors: el order")
        out.say(f"  {lines}: the result line in TODO is the item's own — the journal's correction does not rewrite it; "
                + (f"if it is wrong too: {door}" if door.startswith("el todo done ") else f"to change it too: {door}"))
    for it in items:
        if it not in done:
            out.say(f"  {it.ref}: {'cancelled' if getattr(it, 'cancelled', False) else 'open again'}, no result line in TODO")
    if away:
        out.say(f"  {', '.join(away)}: no TODO line holds this result now (its phase closed, or the item is gone) — the "
                f"journal holds the correction; a closed phase's file keeps the phase as it closed")


def log(case: Path, typ: str, text: str, phase: Optional[str] = None, trailer: str = "", typed: bool = False,
        corrects: Optional[str] = None) -> Outcome:
    """`trailer` — a provenance body line el adds under the event (`session: 1a2b3c4d` under a RESULT, F23): kept out of
    the headline, so the entry, which shows headlines only, does not change; dropped when the body is already full.
    `typed` — the agent wrote this event itself (`el log`), not a command on its behalf: only then a RESULT that no
    item carries is named at the moment it is written."""
    out = Outcome()
    typ = typ.upper()
    if typ not in grammar.JOURNAL_TYPES:
        door = next((d for words, d in TYPE_DOORS if typ in words), "")
        raise StoreError(f"unknown type `{typ}` — allowed: PHASE · DECISION · PROBLEM · RESULT (F8)" + (f"\n  {door}" if door else ""), 2)
    if corrects is not None:
        if not corrects.strip() or not text.strip():  # an empty search matches every record; empty words erase a result
            raise StoreError("--corrects needs both: words of the old record to find it, and the right words to put in its "
                             f"place — el log {typ} \"what is true\" --corrects \"a few words of the old one\"", 2)
        if typ not in CORRECTABLE:
            raise StoreError(f"--corrects is for a DECISION, RESULT or PROBLEM — a {typ} is el's own record (DECISION and "
                             f"PROBLEM alike): el log RESULT \"…\" --corrects \"words of the old one\"", 2)
        new_words = " ".join(text.split())
        text, corrected, old_words, old_phase = _correction_text(case, corrects, text, typ)
        if corrected and phase is None:  # an item's result is corrected under the item's phase — the one it was written
            phase = old_phase  # in, closed or not (Codex, 2026-12-17: it landed under the phase in flight)
    else:
        corrected, new_words, old_words = "", "", ""
    event_lines, split = _render_event(typ, text)
    if trailer and len(event_lines) - 1 < grammar.EVENT_BODY_LINES:
        event_lines = event_lines + [f"    {trailer}"]
    if not split and len(event_lines[0].strip()) > grammar.EVENT_WARN_CHARS:
        out.warn(f"logged — its line is {len(event_lines[0].strip())} chars, close to the limit {grammar.EVENT_CHARS} (F7) — "
                 f"a line break in the text makes a body line")  # a write's warning says the write went in: read first by
        # `2>&1 | head -1`, it looked like a failure and the event was logged twice (the maintainer, 2026-11-06)
    if split and "\n" in text.strip():
        out.warn(f"logged — as a headline + {len(event_lines) - 1} body line(s): your line breaks are kept (F7)")
    elif split:
        out.warn(f"logged — longer than {grammar.EVENT_CHARS} chars, split into a headline + {len(event_lines) - 1} body line(s) (F7)")
    todo = _todo(case, out)
    # an explicit `--phase ""` is a phase asked for and not named — refused, never the default (the second hand, round 3)
    phase = _resolve_phase(todo, phase, out, case) if phase is not None else _phase_by_refs(todo, text, out, case)
    date, time = _now()
    if migrate.legacy_reason(case, "JOURNAL.md"):
        raise _unparsable(case, "JOURNAL.md")
    body, report = store.load(case, "JOURNAL.md")
    out.absorb(report)
    lines = grammar.mend_cuts(body).rstrip("\n").split("\n")  # a link el once cut is sewn back at this write
    first = next((i for i, ln in enumerate(lines) if grammar.ENTRY_RE.match(ln)), None)
    if first is not None:  # a clock gone back (daylight saving ended, another machine's clock) never puts el's own entry
        top = grammar.ENTRY_RE.match(lines[first]).groups()[:2]  # under an older one: the newest entry's time stands in —
        if (date, time) < top:  # order is what the journal keeps; a time an hour off is said by nothing worse (two live
            date, time = top  # reports, 2026-11-01/02: el called its own write a hand edit and moved events to .recover.md)
    if typed and first is not None:  # the same event twice in a row is a repeat, not news (the maintainer, 2026-11-06:
        end = first + 1  # head -1 showed a warning, the event looked unwritten, the repeat wrote a second PROBLEM)
        while end < len(lines) and lines[end].startswith("  "):
            end += 1
        events, cur = [], []  # the newest entry's events, whole: a headline and its body lines
        for ln in lines[first + 1:end]:
            if not ln.startswith("    ") and cur:
                events.append(cur)
                cur = []
            cur.append(ln)
        if cur:
            events.append(cur)
        if event_lines in events:  # the whole event, not a run of its lines (the second hand: «h/a» inside «h/a/b» was
            # taken for a repeat)
            raise StoreError(f"the newest journal entry holds this {typ} already — «{order._short(text, 60)}» — nothing "
                             f"written: the first one went in («logged:» was its line). A second one on purpose says what "
                             f"differs: el log {typ} \"…\"", 4)
    header = f"- {date} {time} · {phase}"
    if first is not None and lines[first] == header:
        j = first + 1
        while j < len(lines) and lines[j].startswith("  "):
            j += 1
        lines[j:j] = event_lines
    else:
        at = first if first is not None else len(lines)
        block = [header] + event_lines
        if at < len(lines) and first is not None:
            lines[at:at] = block
        else:
            if lines and lines[-1] != "":
                lines.append("")
            lines.extend(block)
    report = store.write(case, "JOURNAL.md", "\n".join(lines) + "\n")
    inserted = set()
    for idx, ln in enumerate(lines, start=1):
        if ln == header or ln in event_lines:
            inserted.add(idx)
    report.warnings = [w for w in report.warnings if w.line == 0 or w.line in inserted]
    out.absorb(report)
    out.say(f"logged: {typ} → JOURNAL.md ({header[2:]})")
    if corrected:  # an item's result line in TODO: el prints its door, with the right words in it (Codex, eight rounds)
        _result_doors(case, corrected, new_words, out)
    if typed:
        out.say(*_paused_note(case, todo, phase, typ))
    if typ == "RESULT":  # README `last:` follows the newest RESULT (derived, never hand-written)
        try:
            _write_readme(case, _readme_text(case), out)
        except StoreError as e:
            if getattr(e, "denied", False):  # the system denied it: the command is refused whole and put back
                raise
            out.warn(f"README `last:` not refreshed — {e}")
        if typed:
            hints.attach(out, "log", typ=typ, text=text, item=_item_beside(case, todo, phase, text))
    if typ == "PROBLEM":
        hints.attach(out, "log", typ=typ, text=text, project=_project_root(case))
    return out


def _events_for_phase(journal: grammar.Journal, phase: str):
    return [ev for e in journal.entries if e.phase == phase for ev in e.events]


def _journal(case: Path, out: Optional[Outcome] = None) -> grammar.Journal:
    if migrate.legacy_reason(case, "JOURNAL.md"):
        raise _unparsable(case, "JOURNAL.md")
    body, report = store.load(case, "JOURNAL.md")
    if out is not None:
        out.absorb(report)
    j = grammar.parse_journal(body)
    if j.errors:
        raise _unparsable(case, "JOURNAL.md")
    return j


CLAUSE_SEPS = (" — ", "; ", ": ", " · ", ", ")  # strongest boundary of meaning first
# links, code spans, autolinks, emphasis (* and _), entities, strikethrough — a split never falls between the first and the last;
# a snake_case word or «A & B» on both sides of a boundary costs the ready split, never a broken construct (Codex, 2026-10-05)
MARKUP_CHARS = "[]()`\\<>*_&~"


def _clause_cut(text: str, limit: int):
    """(head, rest, at_clause): the text cut at the last boundary of meaning that fits — a dash, `;`, `:`, `·`, `,` —
    else at a word (feedback 2026-09-22: a cut in the middle of a phrase, «не «следил за», cost two or three
    rounds per item). The head is a suggestion to rephrase from, the rest is context: a `note:`, never lost."""
    # a boundary is taken only outside the marked-up stretch — left of its first markup char or right of its last: every
    # link, code span, autolink and emphasis lies inside that stretch, so no split can cut one, whatever the escaping or
    # the title (Codex, 2026-10-05: four passes found markdown wider than any pattern; the guarantee is by construction)
    marks = [i for i, ch in enumerate(text) if ch in MARKUP_CHARS]
    marks += [m.end() - 1 for m in re.finditer(r"&#?\w+;", text)]  # an entity ends on its `;`, which is also a boundary
    marks.sort()
    lo, hi = (marks[0], marks[-1]) if marks else (len(text), -1)
    for sep in CLAUSE_SEPS:
        pos = text.rfind(sep, 0, limit + 1)
        while pos >= 0 and lo <= pos <= hi:
            pos = text.rfind(sep, 0, pos)
        if pos >= limit // 3:
            return text[:pos].rstrip(" ,;:·—"), text[pos + len(sep):].strip(), True
    cut = text.rfind(" ", 0, limit)
    cut = cut if cut > limit // 2 else limit
    return text[:cut].rstrip(), text[cut:].strip(), False


def _typed_path(raw: str) -> Path:
    """A path read from the agent's words, `~` as the shell reads it: `~` and `~/x` are the home folder, `~name` a user
    only where one exists — else the word as written (a wall report, 2026-12-09: «by ~28.12» in a long note ended el in a
    Python traceback, the RuntimeError of a user nobody has). The one door for every path el reads from the agent's
    words: a second call of pathlib's tilde expansion in el is a test failure (tests/test_crash_voice_1217.py)."""
    p = Path(raw)
    try:
        return p.expanduser()
    except (RuntimeError, KeyError, OSError, ValueError):
        return p


def _bare_paths(text: str) -> List[str]:
    """Paths written as words, outside markdown links, that name a file on disk — from here, from the project root or inside
    a case; a token is a path only by the file it names, never by its shape (Codex, 2026-10-12: a URL's query, an anchor,
    an absolute path — each shape a pattern got wrong). The anchor stays with the path."""
    try:
        root = store.find_root()
        bases = [Path.cwd(), root.parent] + list(store.all_cases(root))
    except Exception:
        bases = [Path.cwd()]
    found = []
    def names_a_file(path: str) -> bool:
        try:
            here = _typed_path(path)
            return here.is_file() if here.is_absolute() else any((b / path).is_file() for b in bases)
        except (OSError, ValueError):
            return False

    for raw in grammar.LINK_RE.sub(" ", text).split():
        # the token as written first, then without the punctuation around it — the file decides which (Codex, round 3)
        for tok in dict.fromkeys((raw, raw.strip("`([<«\"'").rstrip("`)]>»\"',;:.!?"))):
            if "://" in tok:
                continue
            # the whole token first (a `#` may be in a file's name), then cut at each `#`, longest first — the file decides
            # where the anchor begins (Codex, rounds 4–5: `docs/review#draft.md#section`)
            cuts = [tok] + [tok[:i] for i in range(len(tok) - 1, -1, -1) if tok[i] == "#"]
            path = next((p for p in dict.fromkeys(cuts) if p and ("/" in p or "." in p) and names_a_file(p)), None)
            if path is not None:
                if tok not in found:
                    found.append(tok)
                break
    return found


def _too_long(what: str, text: str, limit: int, rule: str) -> str:
    """The head of every length refusal — one voice at every door (feedback 2026-10-05: a note refused «when linking a
    doc» made the agent ask el to stop counting link targets, which never counted; the pocket refusal had not said so).
    A bare path counts whole — named with its size, the link that costs only its name (a live report, 2026-10-12: a note
    8 over with an artifact's path in it asked for a wider limit; written as a link the path costs nothing)."""
    names = sum(grammar.visible_len(m.group(0)) for m in grammar.LINK_RE.finditer(text))
    share = f" — {names} of them are link names: a short name keeps the link" if names else ""
    bare = _bare_paths(text)
    if bare:
        path = max(bare, key=len)
        share += (f" — «{order._short(path, 60)}» is a bare path, {len(path)} of them: written as a markdown link, only "
                  f"its name counts")  # no link template: a path can carry what breaks one (Codex, round 3)
    # a promise names a file that is not there yet: the scan above, which goes by the file, does not see it (a live wall
    # report, 2026-10-17: a phase goal of 129 chars, 50 of them `[file: artifacts/…-verification.json]`, sixteen such
    # refusals in one session). A link inside a slot would end the slot at its `]` — the door is a short name
    slots = [m for m in grammar.EXPECT_SLOT_RE.finditer(text) if m.group(1) in ("file", "ref") and m.group(2)
             and len(m.group(2).split()) == 1 and "/" in m.group(2) and m.group(2).strip() not in bare]
    if slots:
        m = max(slots, key=lambda s: len(s.group(0)))
        share += (f" — «{m.group(0)}» promises a path, {len(m.group(0))} of them: the promise names the thing, its path comes "
                  f"with done — [{m.group(1)}: <a short name>]")
    return f"{what} is {grammar.visible_len(text)} visible chars, limit {limit} ({rule}); markdown links count as their name{share}"


def _cut_loss(text: str, limit: int, why: str = "") -> str:
    """What a cut at the limit would drop, named instead of offered: a pocket has no second place for the rest, so a
    cut there is never whole (feedback 2026-10-05: the cut dropped the link a note exists for, ended a fact on «was»)."""
    text = " ".join(text.split())  # _short measures the normalized text — slice the same one
    kept = order._short(text, limit)
    lost = text[len(kept) - 1:].strip(" ,;:·—") if kept != text else ""
    over = grammar.visible_len(text) - limit
    if not lost:
        return f"  {over} over{why} — one token longer than the limit: rephrase around it"
    return f"  {over} over{why} — a cut at {limit} would lose «{order._short(lost, 40)}»" + (
        " (with its link)" if grammar.LINK_RE.search(lost) else "")


def _split_suggestion(text: str, add: str, note: str) -> str:
    """The refusal of a long item, with the rest kept: `add` is the command for the head, `note` the one for
    the rest — the agent's words move into the item's context pocket instead of being thrown away."""
    head, rest, at_clause = _clause_cut(text, grammar.TODO_ITEM_CHARS)
    if not at_clause:  # no boundary of meaning fits: the cut is not offered, the words it would drop are named
        # (a live report, 2026-10-02: the refusal printed the cut as `suggestion:` and «rephrase, do not truncate» under
        # it; the agent took the cut and lost a word of the claim — the printed line wins over the advice below it)
        return _cut_loss(text, grammar.TODO_ITEM_CHARS, " and no boundary of meaning to split at")
    if grammar.visible_len(rest) > grammar.POCKET_CHARS:  # the rest has no ready place: no head is offered without it
        return (f"  the rest after the boundary of meaning is too long for a note: a cut there would lose «{order._short(rest, 40)}» "
                f"— it goes to a file in the case, linked")
    slot = grammar.EXPECT_SLOT_RE.search(rest)
    if slot:  # a proof slot in a goal is its promise: moved into a note it is dropped, and the phase opens promising nothing
        return (f"  no ready cut: the words after the boundary of meaning carry {slot.group(0)} — a promise stays where it is "
                f"written, not in a note: shorten the words around it")  # (feedback 2026-10-10)
    if head.startswith("-") or rest.startswith("-"):  # argparse would take it for an option: the command would not run
        return _cut_loss(text, grammar.TODO_ITEM_CHARS, " and the split would start with `-`")
    quote = lambda t: "'" + t.replace("'", "'\\''") + "'"  # single quotes: the shell leaves `$` and `>` alone, `'` kept as typed
    return f"  suggestion — the item, the rest as its note: {add.replace('«head»', quote(head))} {note.replace('«rest»', quote(rest))}"


# ---- todo ---------------------------------------------------------------------------------------
EVIDENCE_KINDS_HELP = ("file:<path in the case or the project> (a photo, pdf, receipt, letter, screenshot, transcript, a source file) · "
                       "ref:<trace outside the case> (a request number, a URL, a letter in the mailbox) · "
                       "run:\"<command -> outcome>\" (a machine check; → or ->) · owner (the owner's word — the only word that counts)")


def _file_value(case: Path, value: str) -> str:
    """A typed `file:` value as the door reads it: a link pasted whole gives its path; a path from `/`, `~` or through
    `..` is taken when it lands inside the project, as a path from there."""
    m = re.fullmatch(rf"\[{grammar.LINK_NAME}\]\(({grammar.LINK_DEST})\)", value)  # a link pasted whole is accepted; the path is what counts
    if m:
        value = _dest_path(m.group(1))
    if value.startswith(("/", "~")) or ".." in Path(value).parts:
        inside = _inside_project(case, value)  # the form wider, the canon inside (a live migration, 2026-10-07: a recipe
        if inside is None:                     # in .howto/ named from the case as ../../.howto/x.md was refused)
            raise StoreError(f"file: takes a path inside the case or the project, e.g. file:evidence/receipt.pdf or "
                             f"file:src/app/parser.ts — `{value}` leads outside the project", 2)
        meant = _typed_path(value)
        meant = _real(meant if meant.is_absolute() else case / meant)
        from_case = os.path.relpath(meant, _real(case))  # the case holds a file of the same path: said from the case, or
        value = next((x for x in (inside, from_case) if (f := _evidence_file(case, x)) is not None  # the proof would be
                      and _same_file(f, meant)), inside)  # the other one's (Codex, 76.1 r19: `$PWD/shared/Report.pdf`)
    return value


def _shown_rel(rel: str) -> str:
    """A path as words of a refusal: a line break or another control character in it shown escaped, not as a break."""
    return rel if rel.isprintable() else repr(rel)[1:-1]


def _dash(*paths: str) -> str:
    """`-- ` before paths of a printed el call when one starts with `-`: argparse reads it as an option otherwise."""
    return "-- " if any(p.startswith("-") for p in paths) else ""


def _mv_word(rel: str) -> str:
    """A case path as a word of `el mv`: one that begins with a space goes as `./ name` — the door takes outer spaces off."""
    return _door_word(f"./{rel}" if rel.startswith(" ") else rel)


def _door_word(text: str) -> str:
    """A shell word of a printed door: `_word`, and a control character in it as `$'…'` (shell_word) — one line, run as printed."""
    return _word(text) if text.isprintable() else shell_word(text)


def _reads_back_as(case: Path, name: str, rel: str) -> bool:
    """el's proof line `- file: [name](rel)`, written and read by the readers themselves, names `rel`: the proof line's
    reader, the reader of Order and the rewriting doors — on the whole line, so a backtick in the name that opens code over
    the link counts (Codex, 76.1 r11) — and the journal keeps the path whole. Asked, not guessed from a list of characters."""
    link = f"[{name}]({rel})"
    t = order.link_parts(rel, case, _in_place({_real(case / rel)}))
    return (_link_path(link) == rel and order.link_targets_as_written(f"- file: {link} · #00000000") == [rel]
            and order.link_parts(rel) is not None and t is not None and t.path == rel and _name_kept(rel))


def _name_kept(rel: str) -> bool:
    """A path the journal writes back as it is: printable, no run of spaces — the journal makes one space of any run, so a
    proof named so is a dead link there (Codex, 76.1, rounds 4 and 8: a tab, two spaces)."""
    return (rel.isprintable() and "  " not in rel and rel == rel.rstrip(" ")
            and not order._LINE_TAIL_RE.match(rel))  # a space at an end, a `:7` read as a cited line (Codex, 76.1 r20)


def _readable_name(name: str) -> str:
    """`name` with what no link el writes can hold read back — `[`, `]`, `<`, `>`, a backtick, a parenthesis that pairs
    with none — each made `-`."""
    out = re.sub(r"[\[\]<>`\\]", "-", name)
    out = "".join(ch if ch.isprintable() else "-" for ch in out)  # a line break, a tab, U+0080, U+200B … (Codex, 76.1 r3, r9)
    out = re.sub(r" {2,}", " ", out).strip(" ") or "-"  # a run of spaces as the journal writes it (Codex, 76.1 r8); no
    # space first: the doors take it off a typed path (Codex, 76.1 r12)
    depth, bad = 0, False
    for ch in out:
        depth += (ch == "(") - (ch == ")")
        bad = bad or depth < 0
    return out.replace("(", "-").replace(")", "-") if bad or depth else out


def _fit_name(name: str, k: int) -> str:
    """`name` no longer than a file system takes, its `-k` and its extension kept."""
    stem, ext = os.path.splitext(name)
    tail = f"-{k}" if k > 1 and stem.endswith(f"-{k}") else ""
    stem = stem[:len(stem) - len(tail)]
    while len(os.fsencode(stem + tail + ext)) > NAME_MAX_BYTES and stem:
        stem = stem[:-1]
    return stem + tail + ext


def _readable_choice(case: Path, target: Path) -> Optional[Path]:
    """A free name for `target` that el's link reads back, by the same test the doors ask (`_reads_back_as`): the odd
    characters made `-`, then the parentheses too, then the spaces — in every part of its path from the case, or from the
    project for a project file (a folder too: Codex, 76.1 r6, r10); a taken name, or a file where a folder would go, gets
    -2, -3 … on every part renamed (Codex, 76.1 r5, r8, r10)."""
    root = case if _real(case) in _real(target).parents else _project_root(case)
    try:
        parts = target.relative_to(root).parts
    except ValueError:
        try:
            parts = _real(target).relative_to(_real(root)).parts
            root = _real(root)
        except ValueError:
            root, parts = target.parent, (target.name,)

    def odd(x: str) -> str:
        return _readable_name(x)

    def plain(x: str) -> str:
        return odd(x).replace("(", "-").replace(")", "-") if odd(x) != x or "(" in x or ")" in x else x

    def dashed(x: str) -> str:
        return re.sub(r"\s+", "-", plain(x))

    def unschemed(x: str) -> str:  # `http:note.txt` reads as an address, not a file (Codex, round 8 of 2026-10-14)
        return re.sub(r"^#+", "", dashed(x).replace(":", "-")).replace("#", "-") or "-"  # `#42.md` reads as an anchor (Codex, 76.1 r14)

    for fn in (odd, plain, dashed, unschemed):
        new = [fn(x) for x in parts]
        for k in range(1, 1000):
            named = [n if (n == o or k == 1) else (f"{Path(n).stem}-{k}{Path(n).suffix}" if i == len(new) - 1 else f"{n}-{k}")
                     for i, (n, o) in enumerate(zip(new, parts))]
            named = [_fit_name(n, k if n != o else 1) for n, o in zip(named, parts)]
            cand = root.joinpath(*named)
            rel = os.path.relpath(cand, case)
            if rel.lower() == "none":  # `el relink <old> none` retires: no name to propose (Codex, 76.1 r16)
                continue
            if _real(root) not in _real(cand).parents:  # through a folder link it would leave the case (Codex, 76.1 r18)
                continue
            if (cand.name != target.name or named != list(parts)) and not os.path.lexists(cand) \
                    and _reads_back_as(case, cand.name, rel) \
                    and not any(os.path.lexists(q) and not q.is_dir() for q in cand.parents):  # a dead shortcut too (Codex, 76.1 r17)
                return cand
    return None

def _unreadable_name(case: Path, target: Path, then: str, moving: Optional[str] = None, on_disk: bool = False) -> str:
    """The refusal of a write that would leave a link el cannot read back — a name with `]` or a parenthesis that pairs
    with none (L15, Codex, acceptance of 76.1: `Document ] notes.md` written, read «gone» by check; none of 6 199 files of
    the live cases on this machine has such a name, measured 2026-12-17). Refused at the door, never written: a proof
    el cannot find is a record that lies. The door is a rename el can read back, printed only when it is one."""
    rel = os.path.relpath(target, case)
    new = _readable_choice(case, target)
    new_rel = os.path.relpath(new, case) if new is not None else ""
    head = (f"{_shown_rel(rel)} — el cannot write a link to this name and read it back (a [ or ] that pairs with none, "
            f"<, >, a backtick, a line break or a tab, two spaces in a row or one at an end, a parenthesis that pairs with none): a proof el cannot find would read «gone» "
            f"— nothing was written")
    ok = new is not None
    inside = _real(case) in _real(target).parents
    if on_disk:  # renamed outside el: renamed back the same way, then the door again — `then` is the old path
        if ok:
            make = f"mkdir -p -- {_door_word(str(new.parent))} && " if not order._exists(new.parent) else ""  # a folder
            return (f"{head}; rename it on disk to a name el reads back: {make}mv -- {_door_word(str(target))} "  # renamed
                    f"{_door_word(str(new))}, then el relink {_dash(then, new_rel)}{_door_word(then)} {_door_word(new_rel)}")
        return f"{head}; rename it on disk to a name without them, then el relink {_dash(then)}{_door_word(then)} <that name>"
    if moving is not None:  # `mv` onto the name: the same move onto a name el reads back
        return f"{head}; el mv {_dash(moving, new_rel)}{_mv_word(moving)} {_mv_word(new_rel)}" if ok else f"{head}; move it onto a name without them"
    if ok and inside:
        return f"{head}; rename it first: el mv {_dash(rel, new_rel)}{_mv_word(rel)} {_mv_word(new_rel)}, then {then}"
    if ok:  # a file of the project: el moves no file outside the case — the shell does (Codex, 76.1, round 8)
        make = f"mkdir -p -- {_door_word(str(new.parent))} && " if not order._exists(new.parent) else ""
        return (f"{head}; rename it first: {make}mv -- {_door_word(str(target))} {_door_word(str(new))}, "
                f"then {then.replace('<the new name>', _door_word(new_rel))}")
    return f"{head}; rename the file to a name without them, then {then}"


def _reads_back(case: Path, target: Path) -> bool:
    """el's link to this file, as `done` writes it, names this very file when read back — a name with `]` and the like
    does not yet (L15), and a proof moved onto it would read «gone» (Codex acceptance, round 19)."""
    try:
        rel = os.path.relpath(target, case)
        _, proof = _parse_evidence(case, "N.M", f"file:./{rel}")
    except Exception:
        return False
    found = _evidence_file(case, _link_path(grammar.split_fingerprint(proof)[0]))
    return found is not None and _same_file(found, target)


def _token_path(case: Path, token: str) -> Optional[Path]:
    """The path a typed `file:` word names, unresolved — a link or a hard link inside the case is the case's file there
    (Codex acceptance, round 17: `docs/approved.txt` hard-linked to the archive was taken for the archive)."""
    kind, _, value = token.strip().partition(":")
    if kind.strip().lower() != "file" or not value.strip():
        return None
    try:
        value = _file_value(case, value.strip())
    except StoreError:
        return None
    for base in (case, _project_root(case)):
        try:
            if (base / value).is_file():
                return base / value
        except (OSError, ValueError):  # a folder without access: Python 3.9 raises where newer ones answer False
            continue                    # (Codex acceptance, round 18)
    return None


def _token_file(case: Path, token: str) -> Optional[Path]:
    """The file a typed `file:` word names, read by the door's own normalization — never by reading back the link el
    built from it (Codex acceptance, round 11: «Archive [signed].txt» — a `]` in the name, and the link read back named
    nothing). None for another kind, or no file."""
    kind, _, value = token.strip().partition(":")
    if kind.strip().lower() != "file" or not value.strip():
        return None
    try:
        return _evidence_file(case, _file_value(case, value.strip()))
    except StoreError:
        return None


def _parse_evidence(case: Path, ref: str, token: str):
    """`file:evidence/x.jpg` → ("file", "[x.jpg](evidence/x.jpg)") · `ref:R000123` → ("ref", "R000123") ·
    `run:"cmd → out"` → ("run", "cmd → out") · `owner` → ("owner", ""). Anything else is refused with
    the four kinds: the list is closed on purpose (the owner's word, 2026-09-14) — a kind that is
    missing arrives through `el feedback`, not through a fifth spelling. The tool checks what it can:
    a file exists in the case, a run has its arrow, owner carries no value; the truth is the owner's."""
    token = token.lstrip() if token.lower().lstrip().startswith("file:") else token.strip()  # a line break at
    if not token.strip():  # the end of a file name is the name's (Codex, 76.1 r9) — the other kinds take their words trimmed
        raise StoreError(f"done takes the kind of evidence first (F20): el todo done {ref} <kind> \"what came out\" — "
                         f"four kinds: {EVIDENCE_KINDS_HELP}; a kind that is missing: el feedback \"…\" · el help evidence", 2)
    kind, _, value = token.partition(":")
    kind, typed, value = kind.strip().lower(), value, value.strip()
    if kind not in grammar.EVIDENCE_KINDS:
        raise StoreError(f"`{token}` is not a kind of evidence — done takes the kind first: el todo done {ref} <kind> \"what came out\"; "
                         f"four kinds, closed on purpose: {EVIDENCE_KINDS_HELP}; need another: el feedback \"…\" · el help evidence", 2)
    if kind == "owner":
        if value:
            raise StoreError(f"owner takes no value — the outcome IS the owner's word: el todo done {ref} owner \"what the owner confirmed\"", 2)
        return kind, ""
    if not value:
        example = {"file": "file:evidence/receipt.pdf", "ref": "ref:R000123-000001",
                   "run": "run:\"python3 -m unittest → 12 OK\""}[kind]
        raise StoreError(f"{kind}: needs a value — e.g. el todo done {ref} {example} \"what came out\"", 2)
    if kind == "file":
        value = _file_value(case, _as_typed(case, typed) if typed.strip() else value)  # a control character at an end is the
        target = _evidence_file(case, value)  # name's, not a typing slip (Codex, 76.1 r9: `Note.pdf<LF>` read as `Note.pdf`)
        if target is None:
            folder = _evidence_folder(case, value)
            if folder is not None:  # a wall report, 2026-11-27: `file:artifacts/redgreen` (25 outputs) read «no such file»
                raise StoreError(_folder_proof_refusal(case, ref, value, folder), 3)
            raise StoreError(f"file:{value} — no such file in the case or the project (paths are read from the case folder, "
                             f"then from the project root); put it there or name what you have: ref:<trace> · owner", 3)
        target = _true_spelling(target, _project_root(case).resolve())  # as the disk spells it (Codex, 76.1 r15)
        link = f"[{target.name}]({os.path.relpath(target, case)})"
        found = _evidence_file(case, _link_path(link))
        if found is None or not _same_file(found, target) or not _reads_back_as(case, target.name, os.path.relpath(target, case)):
            # el writes no link it cannot read back (L15, 2026-12-17) — nor one with a tab or another control character:
            # the journal writes a tab as a space, and its link goes dead (Codex, acceptance of 76.1, round 4)
            raise StoreError(_unreadable_name(case, target, f"el todo done {ref} file:<the new name> …"), 4)
        return kind, link + (f" · #{_fingerprint(target)}" if _versioned(case, target) else "")  # L8: the version done against
    if kind == "run":
        value = value.replace("->", "→")  # ASCII is accepted, the record keeps one arrow
        if "→" not in value:
            # feedback 2026-09-15: `run:curl x -> UP` typed WITHOUT quotes reached el as `run:curl x -` — the shell took
            # `>` as a redirection and wrote the outcome into a file; the refusal named only → and the agent
            # concluded that -> is rejected. A trailing `-` is the trace; it is named, like a swallowed `$150`.
            trace = (" — the value ends with `-`: a `->` cut by the shell? unquoted, `>` redirects the rest into a file "
                     "named like the outcome (remove it); quote the value" if value.rstrip().endswith("-") else "")
            raise StoreError(f"run: needs the command and what came out, joined by → or ->: "
                             f"el todo done {ref} run:\"python3 -m unittest -> 12 OK\" \"…\"{trace}", 2)
        return kind, value
    return kind, value


def _inside_project(case: Path, value: str) -> Optional[str]:
    """A path that climbs (`../../.howto/x.md`) or starts at `/` or `~`, read from the case folder: the project-relative
    path when it lands inside the project, else None."""
    try:
        p = _typed_path(value)
        p = _real(p if p.is_absolute() else case / p)
        return p.relative_to(_real(_project_root(case))).as_posix()
    except (ValueError, OSError):
        return None


def _pair_slots(slots: List[Tuple[str, str]], evidence: List[Tuple[str, str]]):
    """Each promised slot next to ITS proof: one proof of a kind fills one slot of that kind, in order (L5: two promised
    runs — the tests and the load test — were «2 of 2 filled» by one run, and both were shown against it). Returns
    [(kind, what, proof or None)] in the order of the slots."""
    left: Dict[str, List[str]] = {}
    for k, pr in evidence:
        left.setdefault(k, []).append(pr)
    return [(k, w, left[k].pop(0) if left.get(k) else None) for k, w in slots]


def _gate_pairs(slots: List[Tuple[str, str]], evidence: List[Tuple[str, str]]):
    """_pair_slots as a gate may trust it: a kind whose promises are only partly filled proves none of them in particular —
    which one the proof answers, the order does not say (Codex, round 2, 2026-10-20: a goal's `[run: alpha]` was proved by
    the item's `run:beta`, the second of its two run promises, and the phase closed; in HEAD as well). Filled whole, every
    promise of the kind holds."""
    n_slots, n_proofs = Counter(k for k, _ in slots), Counter(k for k, _ in evidence)
    return [(k, w, None if 0 < n_proofs[k] < n_slots[k] else pr) for k, w, pr in _pair_slots(slots, evidence)]


def _expect_check(phase: grammar.Phase, items: List[grammar.Item]):
    """Hold `done` to the item's own `expect:` (F22): which promised proofs arrived, which did not. Shown, never
    refused — the expectation may have been wrong, and the honest move is to say so, not to forge a proof.
    Returns (the note the RESULT carries when something is short — "" when every promise is kept, the lines to say)."""
    notes, lines = [], []
    out = Outcome()
    for it in items:
        slots = grammar.expected_kinds(it.expect)
        if not slots:
            continue
        paired = _pair_slots(slots, it.evidence)
        filled = [(k, w, pr) for k, w, pr in paired if pr is not None]
        missing = [(k, w) for k, w, pr in paired if pr is None]
        ref = f"{it.ref}"
        # a pair el knows is one promise and one proof of a kind; more of either side and the order is a guess (feedback
        # 2026-10-20: `[ref: the design on the canvas]` was shown against the commit, the first ref of two)
        n_slots, n_proofs = Counter(k for k, _ in slots), Counter(k for k, _ in it.evidence)
        known = lambda k: n_slots[k] == 1 and n_proofs[k] == 1
        if missing:
            gap, said = [], set()
            for k, w in missing:
                if n_proofs[k] and k not in said:  # some of the kind came: which promise is still owed, el cannot tell
                    said.add(k)
                    gap.append(f"{n_slots[k] - n_proofs[k]} of " + " · ".join(_slot(k, ww) for kk, ww in slots if kk == k))
                elif not n_proofs[k]:
                    gap.append(f"[{k}: {w}]" if w else f"[{k}]")
            gap = " ".join(gap)
            out.say(Stored(f"expect {ref}: {len(filled)} of {len(slots)} filled — missing {gap}: the proof is short, or the "
                           f"expectation was wrong — say which:"),  # the promise as written; el's doors on their own line
                    f"  el todo done {ref} <kind> \"…\" adds a proof · el todo expect {ref} \"…\" corrects the promise")
            notes.append(f"{ref} expected {' · '.join(k for k, _ in slots)}, got {' · '.join(k for k, _ in it.evidence) or 'nothing'}")
        else:
            # «filled» is a count of kinds, said as one (feedback 2026-11-17: «2 of 2 filled» over a run whose outcome
            # said the criterion failed read as met — only the second hand caught it)
            out.say(f"expect {ref}: {len(slots)} of {len(slots)} filled — {' · '.join(k for k, _ in slots)} · by kind: "
                    f"el matches the kind, not what it shows")
        # the promise next to what arrived, in words — the tool matches kinds, the reader matches meaning
        # (feedback 2026-09-16: «HTTP 200 with benefits» filled a run slot that meant «discount applied»)
        grouped, asked = set(), False
        for k, w, brought in filled:
            if known(k):
                if w:
                    out.say(Stored(f"  {_slot(k, w)} ← {k} {brought}".rstrip() + "  — does it show that?"))  # as recorded
                    asked = True
            elif k not in grouped:  # the promises of the kind beside its proofs: the reader pairs them, el does not
                grouped.add(k)
                said = [_slot(k, ww) for kk, ww in slots if kk == k]  # a bare `[run]` is a promise of the kind too (Codex)
                if any(ww for kk, ww in slots if kk == k):
                    brought_all = " · ".join(f"{k} {pr}".rstrip() for kk, pr in it.evidence if kk == k)
                    out.say(Stored(f"  {' · '.join(said)} ← {brought_all}  — which proof shows which? el pairs only one "
                                   f"promise with one proof of a kind"))  # the promises and proofs as recorded (Codex, round 8)
                    asked = True
        if asked:  # the question el asks has a door for its «no» (the same feedback: el asked, and «no» led nowhere)
            out.say(f"  it does not? then {ref} is not done: el todo reopen {ref} \"what fell short\" — the RESULT stays as "
                    f"history · the promise was wrong: el todo expect {ref} \"…\"")
    return "; ".join(notes), out.lines


def _link_path(proof: str) -> str:
    """The path a proof points at — its link, without el's version mark (L8)."""
    proof = grammar.split_fingerprint(proof)[0]
    m = re.fullmatch(rf"\[{grammar.LINK_NAME}\]\(({grammar.LINK_DEST})\)", proof)
    return _dest_path(m.group(1)) if m else proof


def _dest_path(target: str) -> str:
    """A link's destination as a path: `<…>` and a title taken off, a cited line or an anchor kept — the one reading of
    `order._dest`, which every door shares (L15, 2026-12-17)."""
    d = order._dest(target)
    return d[0] if d else target


_FINGERPRINTS: Dict[Tuple[str, int, int, int], str] = {}  # cleared by main.run: a file is hashed once per command


def _fingerprint(path: Path) -> Optional[str]:
    """The version of a file's content: the first 8 hex of its sha256. A line ending is not content — CRLF reads as LF,
    so a checkout with autocrlf on another machine does not read as a change. Streamed (a pdf is not loaded whole) and
    cached by path, size and mtime for the life of the command. None when the file cannot be read."""
    try:
        st = path.stat()
        key = (str(path.resolve()), st.st_size, st.st_mtime_ns, st.st_ctime_ns)
        if key not in _FINGERPRINTS:
            h, carry = hashlib.sha256(), b""
            with open(path, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    chunk = carry + chunk
                    carry, chunk = (b"\r", chunk[:-1]) if chunk.endswith(b"\r") else (b"", chunk)
                    h.update(chunk.replace(b"\r\n", b"\n"))
            h.update(carry)
            _FINGERPRINTS[key] = h.hexdigest()[:8]
        return _FINGERPRINTS[key]
    except OSError:
        return None


def _versioned(case: Path, target: Path) -> bool:
    """Which file proofs carry a version (the owner's word, 2026-10-02: «only the files of the case»): a document of
    the case — a letter, a note, a pdf, reviewed whole. Not a file of the project: source code lives on, its fixed version
    is a commit (`ref:`), its truth a run. Not a file el writes itself — the three case files of this case or a nested one,
    a phase file — or every write of el would read as a change of content. In root mode the project folder IS the case,
    so «inside the case» is everywhere: there the case's content is what el already counts as content (L4,
    order.content_folders) — a folder of a known kind (docs, evidence, letters …) or one that Links lists; code is not."""
    try:
        rel = target.resolve().relative_to(case.resolve())
    except ValueError:
        return False
    if _el_writes(case, target):
        return False
    if not _is_project(case):
        return True
    try:
        links = grammar.parse_readme(store.read(case, "README.md")).sections.get("Links", [])
    except (StoreError, OSError):
        links = []
    listed = {f[0].split("/")[0] for ln in links for f in [order.folder_line(ln)] if f}
    return len(rel.parts) > 1 and (rel.parts[0] in order.KNOWN_KINDS or rel.parts[0] in listed)


def _el_writes(case: Path, target: Path) -> bool:
    """A file el writes itself, found by its place, not its name: the three files of this case or of a case inside it, in
    any spelling a legacy case keeps (`journal.md`), and a phase file of either. A document that happens to be called
    README.md in docs/ is the author's (Codex's review of 2026-10-02: a basename rule hid it, and missed `journal.md`)."""
    t = target.resolve()
    owners = {case.resolve()} | {d for d in t.parents if store.is_case_dir(d)}
    names = {f.lower() for f in store.FILES}
    return any((t.parent == o and t.name.lower() in names) or t.parent == o / "phases" for o in owners)


def _changed_proofs(case: Path, todo: grammar.Todo, phases: Optional[List[grammar.Phase]] = None):
    """[(phase, item, path, the version done against, the version now)] — file proofs of done items whose content changed
    since `done` wrote their version (L8). Phases not closed only — a closed phase is history; the same set for every
    reader (entry, check, show, brief, accept, close). A file that is gone is a dead link, said by its own line; one that
    cannot be read is «unreadable» — not verified is not fresh; a proof without a version (before 1.35.0) is read as it was."""
    found = []
    for p in [p for p in (phases if phases is not None else todo.phases) if not p.done]:
        for it in grammar.flat(p.items):
            if not it.done:
                continue
            for kind, proof in it.evidence:
                link, was = grammar.split_fingerprint(proof)
                f = case / _link_path(link)
                if kind != "file" or not was or not f.is_file():
                    continue
                now = _fingerprint(f) or "unreadable"
                if now != was:
                    found.append((p, it, _link_path(link), was, now))
    return found


def _gone_proofs(case: Path, todo: grammar.Todo, phases: Optional[List[grammar.Phase]] = None):
    """[(phase, item, path, the version done against)] — versioned file proofs of done items in phases not closed whose path
    holds no file any more: gone, or a folder now. A gone file is a dead link, said by its own Order line (relink is its
    door); a folder in its place is no dead link, so Order and check say it here (`_not_a_file_lines`). The gates hold on
    both: there is nothing to accept and nothing to close over (Codex, 2026-10-14: the version kept as `kept.txt`, the
    original deleted, then a folder made at its path — accept and close passed with exit 0 over a proof that is not there)."""
    found = []
    for p in [p for p in (phases if phases is not None else todo.phases) if not p.done]:
        for it in grammar.flat(p.items):
            if not it.done:
                continue
            for kind, proof in it.evidence:
                link, was = grammar.split_fingerprint(proof)
                if kind == "file" and was and not (case / _link_path(link)).is_file():
                    found.append((p, it, _link_path(link), was))
    return found


def _not_a_file_lines(case: Path, todo: grammar.Todo) -> List[Tuple[str, str]]:
    """[(ref, line)] for gone proofs no dead-link line names — a folder in the file's place, or a path the dead-link scan does
    not read as a link (`_dead_in_todo`): every gate that refuses over a gone proof has its line on entry (Order) and in check (Codex, 2026-10-14:
    a proof path with a space, deleted — accept and close refused, check said «violations: 0»)."""
    lines, seen = [], None
    for _, it, path, was in _gone_proofs(case, todo):
        seen = _dead_in_todo(case) if seen is None else seen
        if path not in seen:
            state = "is not a file any more" if (case / path).exists() else "is gone"
            lines.append((it.ref, f"{it.ref} proof {path} {state} (done against #{was}) → {_gone_moves(case, it.ref, path, was)}"))
    return lines


def _dead_in_todo(case: Path) -> set:
    """The paths the dead-link scan names in TODO.md — the one reader of links el has (code, URI schemes, `#` fragments are its
    to judge, not a second regex's: Codex found an edge behind each imitation, 2026-10-14). A gone proof it names is said by
    its line, and relink, which follows the same links, can mend it; a gone proof it does not name is said by el's own line,
    and relink is not printed for it."""
    try:
        text = store.file_path(case, "TODO.md").read_text(encoding="utf-8")
    except OSError:
        return set()
    return {path for f, path in order.broken_links(case, [], "", text) if f == "TODO.md"}


def _gone_moves(case: Path, ref: str, path: str, was: str, acceptor: bool = False, who: str = "") -> str:
    """The doors of a versioned proof whose file is gone: the version kept as another file · the file moved (relink carries
    the version when the bytes are the same) · or the item goes back."""
    door, found = _copy_door(case, ref, path, was, acceptor)
    back = f"el todo reopen {ref}" + (f" --by {who}" if who else "") + " \"why\""
    try:  # relink reads its old path its own way (`~` expanded, project root tried): it must land on this very path
        mended = _relink_source(case, path).resolve() == (case / path).resolve()
    except Exception:
        mended = False
    if path not in _dead_in_todo(case) or path.startswith("-") or not mended:
        # a door printed is a door that works (Codex, 2026-10-14): relink mends only the links the dead-link scan sees, and
        # reads a leading `-` as an option
        return f"{door} · or {back}"
    moved = f"the file moved? el relink {_word(path)} <where it is now> — the version goes along when the bytes are the same"
    return f"{door} · {moved} · or {back}" if found else f"{moved} · {door} · or {back}"


def _proof_owners(case: Path) -> List[Path]:
    """The case and every case above it up to the project: a parent may prove by a document inside its child, and el's
    rewrite in the child then touches the parent's proof too (Codex's review of 2026-10-02)."""
    top = _project_root(case).resolve()
    owners = [case]
    for d in case.resolve().parents:
        if d == top.parent:
            break
        if d != case.resolve() and store.file_path(d, "TODO.md").is_file():
            owners.append(d)
    return owners


def _fresh_proofs(case: Path, relocated: Optional[Tuple[Path, Path]] = None) -> List[Tuple[Path, set]]:
    """[(owner case, {(phase, item, k)})] — versioned file proofs whose file is still the version they were done against,
    in this case and the cases above it. Taken before el rewrites documents itself (`mv`, `relink`, `order --adopt`), so
    that afterwards el carries those versions along: a link rebased by el is not a change of content. `relocated` (old,
    new): a file renamed outside el, about to be relinked — its proof is checked against the bytes at the new place before
    el rewrites them. A proof already changed by its author is not in the set — el never launders it."""
    found = []
    for owner in _proof_owners(case):
        try:
            todo = _todo(owner)
        except StoreError:
            continue
        fresh = set()
        for p in todo.phases:
            for it in grammar.flat(p.items):
                for k, (kind, proof) in enumerate(it.evidence):
                    link, was = grammar.split_fingerprint(proof)
                    f = owner / _link_path(link)
                    if relocated is not None and not f.exists() and f.resolve() == relocated[0].resolve():
                        f = relocated[1]
                    if kind == "file" and was and f.is_file() and _fingerprint(f) == was:
                        fresh.add((it.ref, k))
        if fresh:
            found.append((owner, fresh))
        found += _fresh_closed_proofs(owner, relocated)
    return found


# a proof line of a closed phase's file, as `phase close` writes it under `## Items at close` — its link from phases/
CLOSED_PROOF_RE = re.compile(rf"^[ \t]*- file: \[{grammar.LINK_NAME}\]\(({grammar.LINK_DEST})\) · #([0-9a-f]{{8}})$")


def _fresh_closed_proofs(owner: Path, relocated: Optional[Tuple[Path, Path]] = None) -> List[Tuple[Path, set]]:
    """[(a closed phase's file, {line number})] — its proof lines whose file is still the version they were done against.
    The items of a closed phase live in its file, not in TODO, and el rewrites links there as everywhere (`mv`, `relink`,
    `rename`): a document proof whose link el rebased changed its bytes by el's hand, and the file kept the old version —
    a closed record el itself made false (L24, Codex, acceptance of 72.1 r7). Kept by line: a rewrite changes no line count."""
    folder = owner / "phases"
    found = []
    for pf in sorted(folder.glob("*.md")) if folder.is_dir() else []:
        try:
            lines = pf.read_text(encoding="utf-8").split("\n")
        except (OSError, ValueError):  # not UTF-8 text: el rewrites nothing in it (Codex, round 20 of 71), nor carries
            continue
        keep = set()
        for i, ln in enumerate(lines):
            m = CLOSED_PROOF_RE.match(ln)
            t = order.link_parts(m.group(1), pf.parent) if m else None
            if t is None:
                continue
            f = pf.parent / t.path
            if relocated is not None and not f.exists() and f.resolve() == relocated[0].resolve():
                f = relocated[1]
            if f.is_file() and _fingerprint(f) == m.group(2):
                keep.add(i)
        if keep:
            found.append((pf, keep))
    return found


def _carry_closed(pf: Path, keep: set) -> None:
    """The closed phase's proof lines `keep` names carry the version of their file now — el's rewrite, not the author's."""
    try:
        with open(pf, encoding="utf-8", newline="") as fh:  # its line ends as they are (Codex, 76.3 r12)
            lines = fh.read().split("\n")
    except (OSError, ValueError):
        return
    moved = False
    for i in keep:
        m = CLOSED_PROOF_RE.match(lines[i].rstrip("\r")) if i < len(lines) else None
        t = order.link_parts(m.group(1), pf.parent) if m else None
        now = _fingerprint(pf.parent / t.path) if t is not None else None
        if now and now != m.group(2):
            lines[i] = lines[i][:m.start(2)] + now + lines[i][m.end(2):]
            moved = True
    if moved:
        store.write_file(pf, "\n".join(lines))


def _carry_versions(fresh: List[Tuple[Path, set]], out: Outcome) -> None:
    """After el's own rewrite: every proof that was fresh before it carries the version of its file now (L8) — in TODO
    and in the file of a closed phase (L24)."""
    for owner, keys in fresh:
        if owner.is_file():  # a closed phase's file (`_fresh_closed_proofs`)
            _carry_closed(owner, keys)
            continue
        todo = _todo(owner, out)
        moved = False
        for p in todo.phases:
            for it in grammar.flat(p.items):
                for k, (kind, proof) in enumerate(it.evidence):
                    if (it.ref, k) not in keys:
                        continue
                    link, was = grammar.split_fingerprint(proof)
                    now = _fingerprint(owner / _link_path(link))
                    if now and now != was:
                        it.evidence[k] = (kind, f"{link} · #{now}")
                        moved = True
        if moved:
            out.absorb(_write_todo(owner, todo))


KEPT_COPY_LOOK = 50  # siblings el hashes looking for the version done against — a folder of versions, not a whole case


def _kept_copy(case: Path, path: str, was: str, taken=frozenset()) -> Optional[str]:
    """A file beside the changed proof, of the same type, that holds the version done against — the copy an agent keeps
    before working on (feedback 2026-10-13: `cp a.html a.v1.html`, then round five of the map went into a.html). The
    case-relative path, or None. Only the proof's own folder is read: the door is printed whole or not at all."""
    f = case / path
    try:
        siblings = sorted(x for x in f.parent.iterdir() if x.is_file() and x.suffix == f.suffix and x.name != f.name)
    except OSError:
        return None
    for x in siblings[:KEPT_COPY_LOOK]:
        rel = os.path.relpath(x, case)
        if rel.startswith(" "):  # a name el offers only as `./ name`
            continue
        if rel in taken:  # a proof of the item's own is a claim of its own, not a kept copy (Codex acceptance, round 4)
            continue
        try:  # the door itself reads the path — `file:` strips, expands `~`, follows links, versions only case files
            _, proof = _parse_evidence(case, "N.M", f"file:{rel}")
        except Exception:
            continue
        link, version = grammar.split_fingerprint(proof)
        # only what `done` records with this version, under a link el reads back as this very path (Codex, 2026-10-14: a
        # link to a project file got no version, a `)` broke the link, a `~` or a leading space named another file)
        if version == was and _link_path(link) == rel:
            return rel
    return None


def _word(text: str) -> str:
    """One shell word handed back whole: bare when it is plain, quoted otherwise — a space or a shell character anywhere,
    a `=` or `~` up front (zsh expands `=name` to a command's path; Codex, 2026-10-14)."""
    return text if re.fullmatch(r"[\w.:/@+,][\w.:/@+,=-]*", text) else _sh(text)


def _file_arg(path: str, case: Optional[Path] = None) -> str:
    """`file:<path>` as the shell hands it back whole and the `file:` door reads back as this very path (Codex, 2026-10-14: a
    copy named `note kept.txt` printed bare was refused; `file:~note.txt` and `file: note.txt` — of a proof recorded through
    `./` — named another file). With the case given, the door itself is asked: `file:<path>`, else `file:./<path>`; neither
    reads back as the path — the placeholder, never a command that does something else."""
    if case is None:
        return _word(f"file:{path}")
    forms = (f"file:{path}", f"file:./{path}")  # a leading `~` is home to a reader — a person, a shell: `./~x` first
    for token in (reversed(forms) if path.startswith(("~", " ")) else forms):
        try:
            _, proof = _parse_evidence(case, "N.M", token)
        except Exception:
            continue
        if _link_path(grammar.split_fingerprint(proof)[0]) == path:
            return _word(token)
    return "file:<its path>"


NAME_MAX_BYTES = 255  # the longest file name the common file systems take (APFS, ext4, NTFS in UTF-16 units — the least)

# where a kept copy must lie for the proof to move there: el versions the case's files only (the owner's word, 2026-10-02 —
# a project file's truth is its commit and a run); a copy in the project's .backup/ was added beside the stale proof, and
# the Order line that named the door stayed (feedback 2026-12-02)
COPY_INSIDE = "inside the case"


def _outside_copy_refusal(case: Path, items, proofs, outcome: str = "", tokens: Optional[List[str]] = None, ref: str = "",
                          fact: Optional[str] = None):
    """A `file:` outside the case that holds the very version a done item's proof was done against: the doer kept a copy
    to move the proof there, as the Order line said — but outside the case el keeps no version, so the line would be ADDED
    beside the stale proof and Order would name the item again (feedback 2026-12-02). Refused before anything is written,
    with the door that does it: each such copy put inside the case (the `cp` printed whole), then the agent's own call
    again with the copies in place — said in words, not rebuilt: a call has more forms than a rebuild keeps (Codex
    acceptance, rounds 3–5: the other proofs, `--fact` before or after `--`, a range with an open item, two archives —
    each rebuilt retry lost one of them)."""
    found = []  # (src, fp, refs, old, dest, token) for each outside copy of the call
    for proof in tokens if tokens is not None else [f"file:{_link_path(pr)}" for k, pr in proofs if k == "file"]:
        src = _token_file(case, proof)  # what the agent typed, read by the door — not el's link read back (round 11)
        if src is None or _versioned(case, src):  # what carries a version is `_versioned`'s word — root mode too (round 4)
            continue
        if any(_same_file(src, f[0]) or (_fingerprint(src) and _fingerprint(src) == f[1]) for f in found):
            continue  # one file however typed (round 10), one copy per version (round 17: two archives, two copies, one orphan)
        fp = _fingerprint(src)
        # only a proof whose own file no longer holds the version done against: one that still holds it stands, and a
        # copy has nothing to take over (Codex acceptance, round 14: the door promised a move that did not happen)
        # and not where another file of the item that the call names still holds that version: the stale line moves
        # onto it, and a copy would be left with no line (Codex acceptance, round 15) — the merge's own rule, asked here
        # any file the call names that el versions and that holds this version takes the line in the merge — the line of
        # the item or a new one (Codex acceptance, rounds 15–16: a copy inside the case named beside the archive; a file
        # moved where el keeps no version is no such file) — so no copy is asked there
        served = [(it, old) for it in (items if fp else []) for old in [next((_link_path(pr) for k, pr in
                  it.evidence if k == "file" and grammar.split_fingerprint(pr)[1] == fp
                  and _fingerprint(case / _link_path(pr)) != fp), None)] if old is not None]
        holder = next((p for p in (_token_path(case, tok) for tok in tokens or []) if p is not None
                       and _versioned(case, p) and _fingerprint(p) == fp and _reads_back(case, p)), None) if served else None
        named = holder is not None  # the call named it; else the item's own line holds it — said as it is (Codex, 2026-12-17)
        if holder is None and fp:  # or the item's own line whose file still holds it (Codex acceptance, round 21: an archive
            holder = next((case / _link_path(pr) for it in items for k, pr in it.evidence  # beside an unchanged file)
                           if k == "file" and grammar.split_fingerprint(pr)[1] == fp
                           and _fingerprint(case / _link_path(pr)) == fp and _versioned(case, case / _link_path(pr))
                           and _reads_back(case, case / _link_path(pr))), None)  # the same two questions as a named holder
            served = served or [(it, "") for it in items if any(k == "file" and grammar.split_fingerprint(pr)[1] == fp
                                                               for k, pr in it.evidence)]
        if holder is not None:  # said as it is: the call named it or not, however it was found (Codex, 2026-12-17)
            named = any(p is not None and _same_file(p, holder) for p in (_token_path(case, tok) for tok in tokens or []))
        if holder is not None:  # the version is kept in the case by a file the call names: the archive is not needed, and
            # added beside it, it would stand as a line with no version — gone when the archive is cleared away (Codex
            # acceptance, round 20). Refused with the door: the call without it.
            refs = [it.ref for it, _ in served]
            whose = "named in the same call" if named else "the item's own proof"
            raise StoreError(f"{', '.join(refs)}: {_shown_path(src)} holds the version done against (#{fp}), and "
                             f"{os.path.relpath(holder, case)} — {whose} — keeps it in the case already; "
                             f"the archive outside would stand as a line el cannot version: nothing was written", 4,
                             recovery=f"your call again without {' and '.join(_typed(case, tokens, src, proof, fp))}")
        if not served:
            continue
        refs, old = [it.ref for it, _ in served], served[0][1]
        taken = {_link_path(pr) for it, _ in served for k, pr in it.evidence if k == "file"}  # a proof of its own is no place
        taken |= {d for *_, d, _ in found if d}
        found.append((src, fp, refs, old, _copy_place(case, old, fp, taken), proof))
    if not found:
        return
    steps, swaps = [], []
    for src, fp, refs, old, dest, proof in found:
        if dest is None:
            steps = []
            break
        token = f"file:{dest}" if re.fullmatch(r"\w[\w./-]*", dest) else f"file:./{dest}"
        typed = _typed(case, tokens, src, proof, fp)  # each of them, not either (Codex acceptance, round 19)
        swaps.append(f"{_word(token)} in place of " + (typed[0] if len(typed) == 1 else f"each of {' and '.join(typed)}"))
        if (case / dest).exists():
            continue
        folder = (case / dest).parent  # the folder may be gone; `--`: a name may start with a dash (Codex, round 2)
        if not folder.is_dir():
            steps.append(f"mkdir -p -- {_word(_shown_path(folder))}")
        steps.append(f"cp -- {_word(_shown_path(src))} {_word(_shown_path(case / dest))}")
    refs = list(dict.fromkeys(r for _, _, rs, *_ in found for r in rs))
    who = _refs_arg(refs)
    if len(swaps) == len(found):
        door = ((f"copy it into the case — the same bytes: {' && '.join(steps)}; then " if steps
                 else "the copy is in the case already: ")
                + f"your call again with {' · '.join(swaps)} — the version done against is then kept in the case")
    else:  # one has no ready place: every archive is named, none dropped (Codex, round 6); where to, in words el can
        # stand behind — a folder of the case el versions (Codex, round 7: «beside» named a folder el does not version)
        door = ("copy each into a folder of the case that el keeps versions of (el help evidence) — " + " · ".join(
                    f"{' and '.join(_typed(case, tokens, s, pr, v))} (the version of {old})" for s, v, _, old, _, pr in found)
                + " — then your call again with file:<each copy> in place of each; the version done against is then kept in the case")
    src, fp = found[0][0], found[0][1]
    raise StoreError(f"{', '.join(refs)}: {_shown_path(src)} holds the version {who} {'was' if len(refs) == 1 else 'were'} "
                     f"done against (#{fp}), but it lies outside the case — el keeps versions of the case's files only "
                     f"(a project file's truth is its commit and a run), so the proof cannot move there: nothing was "
                     f"written", 4, recovery=door)


def _same_file(a: Path, b: Path) -> bool:
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def _typed(case: Path, tokens: Optional[List[str]], src: Path, proof: str, fp: str = "") -> List[str]:
    """Every `file:` word of the call that names this very file, as the agent typed it — each one to swap in its own call
    (Codex, round 10: `file:archive.txt file:./archive.txt` — the swap named one, the retry met the other; round 11: a
    hard link with `]` in its name, read back through el's link, named nothing)."""
    words = []
    for tok in tokens or []:
        found, at = _token_file(case, tok), _token_path(case, tok)
        if at is not None and _versioned(case, at):  # a file of the case is no archive, a hard link to it neither (round 21)
            continue
        same = found is not None and (_same_file(found, src) or (fp and not _versioned(case, found) and _fingerprint(found) == fp))
        if same and _word(tok) not in words:
            words.append(_word(tok))
    return words or [_word(proof)]


def _copy_place(case: Path, old: str, fp: str, taken=frozenset()) -> Optional[str]:
    """Where a copy of `old`'s version goes inside the case: beside it, the version in its name — a name that is free, or a
    file of the case that already holds these very bytes. None when ten names are taken, or when the folder is not the
    case's (a link out of it): the door is printed whole or not at all (Codex acceptance, 2026-12-09: a link in the place
    pointed outside, and the printed done refused and printed itself)."""
    beside = _copy_place_in(case, Path(old), fp, taken)
    if beside is not None:
        return beside
    # beside the proof is no place (a file where its folder was, a folder el does not version in root mode): the case's
    # evidence/ is a folder el versions everywhere (Codex acceptance, round 7)
    return _copy_place_in(case, Path("evidence") / Path(old).name, fp, taken)


def _copy_place_in(case: Path, p: Path, fp: str, taken=frozenset()) -> Optional[str]:
    cur, made = case, case  # `made`: the deepest folder that exists — the one `mkdir -p` or `cp` writes into
    for part in (p.parent.parts if str(p.parent) != "." else ()):  # each folder on the way that exists is a real folder
        cur = cur / part                                           # of the case: no link out, no file where a folder goes
        if cur.is_symlink() or (cur.exists() and not cur.is_dir()):  # (Codex, round 2: `mkdir -p` met a file, a dead link)
            return None
        if not cur.exists():
            break  # the rest `mkdir -p` makes
        made = cur
    if not os.access(made, os.W_OK | os.X_OK):  # a folder the printed command cannot write into is no place (rounds 8–9)
        return None
    stem = re.sub(r"[^\w.-]+", "-", p.stem).strip("-.") or "copy"  # the copy's own name is el's: one the door reads back
    suffix = p.suffix if re.fullmatch(r"\.\w{1,16}", p.suffix) else ""  # (Codex, round 2: `~proof`; round 4: a long suffix)
    for k in range(10):
        tail = f".{fp}{'' if not k else f'-{k + 1}'}{suffix}"
        room = NAME_MAX_BYTES - len(tail.encode("utf-8"))  # a name the file system takes (Codex, round 3: 254 → 263 bytes)
        name = stem.encode("utf-8")[:room].decode("utf-8", "ignore") + tail
        rel = str(p.with_name(name)) if str(p.parent) != "." else name
        target = case / rel
        if target.is_symlink() or rel in taken:  # a line of the item's own is a claim, not a free place (Codex, round 3)
            continue
        if not _versioned(case, target):  # a place where el keeps no version is no place (Codex, round 6: root mode)
            return None
        if not target.exists():
            return rel
        if target.is_file() and _fingerprint(target) == fp:
            return rel
    return None


def _item_proof_paths(case: Path, ref: str) -> set:
    """The file proofs an item of the case holds now, as case-relative paths."""
    try:
        todo = store.todo_of(case)
    except (StoreError, OSError):
        return set()
    return next(({_link_path(pr) for k, pr in it.evidence if k == "file"} for it in _all_items(todo) if f"{it.ref}" == ref), set())


def _copy_door(case: Optional[Path], ref: str, path: str, was: str, acceptor: bool = False) -> Tuple[str, bool]:
    """The door to the version done against, kept as another file — named with its ready command when the copy lies beside
    the changed file (same folder, same type), in words otherwise; one voice for the doer (Order, check, close) and the
    acceptor (accept, brief), each in its role. (text, found)."""
    copy = _kept_copy(case, path, was, _item_proof_paths(case, ref)) if case is not None and was else None
    if copy:
        return ((f"the version claimed is kept in {copy} — the doer moves the proof there: el todo done {ref} {_file_arg(copy, case)}"
                 if acceptor else f"the version done against is kept in {copy}: el todo done {ref} {_file_arg(copy, case)} — the proof "
                 f"moves there, the acceptance stays"), True)
    return ((f"the doer kept a copy of the version claimed {COPY_INSIDE}? el todo done {ref} file:<the copy> moves the proof "
             f"there" if acceptor else f"kept a copy of the version done against {COPY_INSIDE}? el todo done {ref} file:<the copy> "
             f"moves the proof there, the acceptance stays"), False)


def _changed_moves(ref: str, path: str, case: Optional[Path] = None, was: str = "") -> str:
    """The doors of a proof whose file changed since done (L8). Three, not two: this version is the new claim · the version
    done against is kept in another file, and the proof moves to it · or the item goes back (feedback 2026-10-13: with
    only the first and the last, an agent who kept the round-1 copy could write round 5 as round 1's proof, or reopen
    work that was done — both false)."""
    door, found = _copy_door(case, ref, path, was)
    this = (f"this version is the proof: el todo done {ref} {_file_arg(path, case)} "
            f"\"what this version is\" (acceptance starts over)")
    return (f"{door} · {this}" if found else f"{this} · {door}") + f" · or el todo reopen {ref} \"why\""


def _appended_since(target: Path, was: str) -> Optional[Tuple[int, int]]:
    """(lines kept, lines after) when the version done against reads as the file's beginning — the hash streamed and
    compared at each line end, CRLF read as LF like the version itself. A hint, never a pass: 8 hex are 32 bits, and a
    different beginning can share them (Codex, 2026-11-30, found such a pair); an append can also take back what was
    proven. So the gate stands (the owner's rule of 2026-10-02) and the door gets cheaper. None when it does not read so."""
    try:
        data = target.read_bytes().replace(b"\r\n", b"\n")
    except OSError:
        return None
    h = hashlib.sha256()
    lines = data.split(b"\n")
    total = len(lines) - (1 if data.endswith(b"\n") else 0)
    for i, line in enumerate(lines[:total]):
        h.update(line)  # the version done against may end without a line break (Codex, acceptance of 1.89.0)
        if h.copy().hexdigest()[:8] == was and i + 1 < total:
            return i + 1, total - i - 1
        h.update(b"\n")
        if h.copy().hexdigest()[:8] == was and i + 1 < total:
            return i + 1, total - i - 1
    return None


def _stray_door(phase: grammar.Phase, items: List[grammar.Item]) -> str:
    """The door for a proof line added by mistake: reopen, then done again — a sub-item under a done parent first takes
    the parent back, as reopen asks (Codex, round 4: the printed reopen of 1.1.1 met «1.1 is done over its sub-items»)."""
    parents = []
    for it in items:
        if it.ref.count(".") == 2:
            parent = next((p for p in phase.items if p.ref == it.ref.rsplit(".", 1)[0]), None)
            if parent is not None and parent.done and parent.ref not in parents:
                parents.append(parent.ref)
    first = (f"el todo reopen {_refs_arg(parents)} \"a sub-item goes back\" && " if parents else "")
    return (f"a proof line went in by mistake? before acceptance nothing is lost: {first}el todo reopen "
            f"{_refs_arg([it.ref for it in items])} \"which line and why\" — then done again with the right proofs (the "
            f"reason stays in the journal)")


def _refs_arg(refs: List[str]) -> str:
    """The items as one argument of done: a range when they run on (`2.1-2.4`), else a list in quotes (`"2.1, 2.3"`)."""
    nums = [tuple(int(x) for x in r.split(".")) for r in refs]
    if len(refs) == 1:
        return refs[0]
    if all(len(n) == 2 and n[0] == nums[0][0] for n in nums) and [n[1] for n in nums] == list(range(nums[0][1], nums[0][1] + len(nums))):
        return f"{refs[0]}-{refs[-1]}"
    return shlex.quote(", ".join(refs))


def _changed_group_lines(case: Path, changes, single) -> List[Tuple[str, str]]:
    """[(refs, line)] — the changed proofs grouped by file and version: the items that stand on one file get one door for
    all of them (a wall report, 2026-11-29: a think log, appended after each asker, was the proof of 2.1–2.6, and the
    refusal of close printed a door per item — four `done`s for one append; `el todo done 2.1-2.4 file:…` records the new
    version for all in one command, one RESULT). The appended hint says what el sees, never decides."""
    groups: Dict[Tuple[int, str, str], List[Tuple[grammar.Item, str]]] = {}
    for p_, it, path, was, now in changes:  # by phase, file and version now: one new version for all, whatever each was
        groups.setdefault((p_.n, path, now), []).append((it, was))  # done on — a done takes one phase per call (Codex)
    out = []
    for (_, path, now), pairs in groups.items():
        items = [it for it, _ in pairs]
        refs = [it.ref for it in items]
        if len(items) == 1:  # one item: the line each reader always printed (its doors are read back by tests and agents)
            out.append((refs[0], single(next(c for c in changes if c[1] is items[0] and c[2] == path and c[4] == now))))
            continue
        olds = list(dict.fromkeys(w for _, w in pairs))
        was = olds[0] if len(olds) == 1 else "/#".join(olds)
        grew = _appended_since(case / path, olds[-1]) if now != "unreadable" else None
        looks = (f"; it reads appended — the version done against as its first {grew[0]} line(s), {grew[1]} after (a hint: "
                 f"8 hex prove no beginning, and an addition can take back what was proven)" if grew else "")
        accepted = [r for r, it in zip(refs, items) if it.accepted]
        shown_now = f"#{now}" if now != "unreadable" else now
        # the words that stand: each item's own result, one command per set of words — one phrase over several results
        # would overwrite them (Codex, round 4: check kept them, the close door did not)
        bare = [it.ref for it in items if not it.result]  # an older proof-only record has no words to keep (Codex, round 5)
        door = " · ".join(d for d in (_same_words([it for it in items if it.result], path, case, ""),
                                      f"el todo done {_refs_arg(bare)} {_file_arg(path, case)} \"what this version is\""
                                      if bare else "") if d)
        out.append((", ".join(refs), f"{', '.join(refs)} proof {path} changed since done (#{was} → now {shown_now}){looks} — this "
                    f"version is the proof of all {len(refs)}, with the words that stand: {door} (one RESULT a command; "
                    f"acceptance starts over" + (f" — {', '.join(accepted)} were accepted on the earlier one" if accepted else "")
                    + ")" + (f" · kept a copy of the version done against {COPY_INSIDE}? el todo done {_refs_arg(refs)} file:<the copy> moves "
                             f"the proofs there, the acceptance stays" if len(olds) == 1 else "")
                    + f" · or el todo reopen {_refs_arg(refs)} \"why\""))
    return out


def _changed_line(p: grammar.Phase, it: grammar.Item, path: str, was: str, now: str, case: Optional[Path] = None) -> str:
    ref = f"{it.ref}"
    return (f"{ref} {path} changed since done (#{was} → now {'#' + now if now != 'unreadable' else now})" + (", accepted on the earlier version" if it.accepted else "")
            + f" → {_changed_moves(ref, path, case, was)}")


def _same_words(items: List[grammar.Item], path: str, case: Optional[Path], outcome: str) -> str:
    """The re-record of a file's new version with the words that stand — given now, else each item's own result: one command
    per set of words, `--` before words that start with a dash (Codex, round 3, 2026-10-20: a result `--help` printed a
    command that showed the help, `--case=x` one that wrote into another case; a done without words printed «the same done»)."""
    def words(w: str) -> str:
        return ("-- " if w.startswith("-") else "") + _q(w)
    if outcome:
        return f"el todo done {', '.join(it.ref for it in items)} {_file_arg(path, case)} {words(outcome)}"
    by_words: Dict[str, List[str]] = {}
    for it in items:
        if it.result:
            by_words.setdefault(it.result, []).append(it.ref)
    return " · ".join(f"el todo done {', '.join(refs)} {_file_arg(path, case)} {words(w)}" for w, refs in by_words.items())


def _proof_warnings(phase: grammar.Phase, items: List[grammar.Item], proofs: List[Tuple[str, str]], out: Outcome,
                    case: Optional[Path] = None, outcome: str = ""):
    """What the tool can see about a proof without judging its truth (the owner's eye, 2026-09-16: a closed
    phase whose four items all pointed at one markdown the agent had written — the link resolved, the proof was
    hollow). Shown at the moment of writing, never refused: sometimes a case document IS the deliverable, and
    two items may honestly share one receipt."""
    named = ", ".join(f"{it.ref}" for it in items)
    for kind, proof in proofs:
        if kind != "file":
            continue
        path = _link_path(proof)
        # said once: a file already frozen — by this item or any done item, closed phases too — is not asked again (Codex, 2026-10-14)
        held = any((kind, proof) in it.evidence for it in items) or (case is not None and (case / path).resolve() in _frozen_proofs(case))
        summary = order.read_summary(case / path) if case is not None and " · #" in proof and not held else None
        if summary and grammar.visible_len(summary) > order.SUMMARY_CHARS:  # frozen from now on: the moment the edit is cheap
            # the command whole, with the same words: a version re-recorded for its summary is not a new outcome (a live
            # report, 2026-10-20: «the same done» asked for words, and the note «summary shortened» became the item's result)
            same = _same_words(items, path, case, outcome)
            out.warn(f"file:{path} — its `summary:` is {grammar.visible_len(summary)} chars, over {order.SUMMARY_CHARS}: once "
                     f"accepted the file is frozen (its version holds the acceptance) and nothing asks again — rephrase line "
                     f"2 now, then record that version with the same words: " + (same or "the same done with its words"))
        if _case_markdown(proof):
            out.warn(f"file:{path} is a markdown inside the case — your own text, not the thing it describes. The proof is "
                     f"what stands behind it: run:\"<command → outcome>\" for a call or a test, file:<source or spec in the "
                     f"project> for code, file:<saved response, log, screenshot> for a result; keep the document as material")
        others = [f"{it.ref}" for it in grammar.flat(phase.items) if it.done and it not in items
                  and any(k == "file" and _link_path(pr) == path for k, pr in it.evidence)]
        if others:
            out.warn(f"file:{path} already proves {', '.join(others)} — one file for {len(others) + len(items)} items: "
                     f"is it the artifact of each, or one report about all of them? items are cut by what they leave behind — "
                     f"one outcome with its own proof each; two items with one artifact were one item with steps in its notes")
    for it in items:
        for k, note in enumerate(it.notes, start=1):
            if _note_repeats_proof(note, proofs + list(it.evidence)):
                out.warn(f"{it.ref} note {k} only points at the proof file — a note carries a constraint or context, the proof "
                         f"line carries the file: el todo note {it.ref} --drop {k}")
    if not named:
        return


def _case_markdown(proof: str) -> bool:
    """A file proof that is a markdown inside the case — the agent's own text about the thing, not the thing (2026-09-16):
    warned at done, and judged at acceptance against its sources by the brief's protocol (2026-10-10)."""
    path = _link_path(proof)
    return path.lower().endswith(".md") and not path.startswith("../")  # `.MD` too (Codex, 2026-10-10)


def _note_repeats_proof(note: str, proofs: List[Tuple[str, str]]) -> bool:
    """A note that is nothing but a link to a file already standing as the item's proof (2026-09-16: «Documented
    in [x](…)» above `- file: [x](…)`)."""
    links = [_dest_path(t) for t in re.findall(rf"\]\(({grammar.LINK_DEST})\)", note)]
    if not links:
        return False
    paths = {_link_path(pr) for k, pr in proofs if k == "file"}
    stripped = re.sub(rf"\[{grammar.LINK_NAME}\]\({grammar.LINK_DEST}\)", "", note)
    return all(ln in paths for ln in links) and len(stripped.split()) <= 3


def _project_root(case: Path) -> Path:
    """The folder that holds `.cases/` — the project the case works on. In root mode the case IS the
    project; a nested case walks up to the `.cases/` above it."""
    if (case / store.CASES_DIR).is_dir():
        return case
    for d in case.parents:
        if d.name == store.CASES_DIR:
            return d.parent
    return case


def _evidence_file(case: Path, value: str) -> Optional[Path]:
    """`file:` evidence resolves in the case first, then in the project (feedback 2026-09-14: for
    software work the proof IS the source file, `frontend/app/utils/x.ts` — forcing it into `ref`
    made ref mean «a path we could not check»). Outside the project → None."""
    for base in (case, _project_root(case)):
        target = (base / value)
        try:
            found = target.is_file()
        except (OSError, ValueError):  # a folder without access, a name too long: no file el can read (Codex, round 7;
            continue  # Python 3.9's is_file raises where newer ones answer False)
        if found:
            resolved = _real(target)
            try:
                resolved.relative_to(_real(_project_root(case)))
            except ValueError:
                return None
            return resolved
    return None


def _evidence_folder(case: Path, value: str) -> Optional[Path]:
    """The folder a `file:` proof named, read the way `_evidence_file` reads a file — the case first, then the project;
    None when it is no folder there (or outside the project)."""
    for base in (case, _project_root(case)):
        target = base / value
        try:
            found = target.is_dir()
        except (OSError, ValueError):
            continue
        if found:
            try:
                target.resolve().relative_to(_project_root(case).resolve())
            except ValueError:
                return None
            return target.resolve()
    return None


INDEX_NAMES = ("readme", "index", "summary", "report", "results")


def _folder_proof_refusal(case: Path, ref: str, value: str, folder: Path) -> str:
    """A folder named as `file:` — the reason first (a file proof is one file: el keeps the version of its bytes, and the
    acceptor opens one thing), then a door with a real name where el sees one: the folder's only file, or one file in it
    named like an index; else the folder's files by count and the other kinds. Agents substitute a placeholder (0 of 176
    refused calls and 0 of 546 live TODO carried one literally, 2026-11-30); a real name runs as printed."""
    # only what `file:` takes — a link to a file outside the project is no proof (Codex, acceptance of 1.89.0: the
    # folder's only entry was such a link, and the printed door was refused «no such file»)
    files = sorted((p for p in folder.rglob("*") if p.is_file() and p.name != ".DS_Store"  # a dotfile is a file too
                    and _evidence_file(case, (Path(value.rstrip("/")) / p.relative_to(folder)).as_posix()) is not None),
                   key=lambda p: p.as_posix())  # (Codex, round 5: `.result` alone read «holds no file»)
    rel = value.rstrip("/")
    head = (f"file:{value} is a folder — a file proof is one file: el keeps the version of its bytes and the acceptor opens "
            f"that one thing")
    if not files:
        return f"{head}; this folder holds no file — name what shows the outcome: run:\"<command → outcome>\" · ref:<trace> · owner"
    index = [p for p in files if p.stem.lower() in INDEX_NAMES and p.parent == folder]
    pick = files[0] if len(files) == 1 else (index[0] if len(index) == 1 else None)
    if pick is not None and (pick.name != pick.name.strip()  # `file:` drops the spaces round a name (Codex, round 3)
                             or re.search(r"[#:]", pick.name)  # `report#1.md` reads as a fragment (Codex, round 5)
                             or not re.fullmatch(grammar.LINK_TARGET, f"{value.rstrip('/')}/{pick.relative_to(folder).as_posix()}")):
        pick = None  # or a name no link can hold whole — `x).txt` (Codex, round 4): no ready door, the choice is said
    some = ", ".join(p.relative_to(folder).as_posix() for p in files[:3]) + (f" … +{len(files) - 3}" if len(files) > 3 else "")
    if pick is not None:
        door = f"el todo done {ref} file:{shlex.quote(rel + '/' + pick.relative_to(folder).as_posix())} \"…\""
        return (f"{head} ({len(files)} file(s): {some}) — the one that shows it: {door} · or the command that made them: "
                f"run:\"<command → outcome>\"")
    return (f"{head} ({len(files)} file(s): {some}) — name the one that shows the outcome, or write an index that lists "
            f"them and name it: el todo done {ref} file:{shlex.quote(rel)}/<file> \"…\" · or the command that made them: "
            f"el todo done {ref} run:\"<command → outcome>\" \"…\"")


CODE_TRACE_RES = (re.compile(r"\b(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}\b"),  # a commit hash — hex with at least one letter
                  re.compile(r"\b\w+\(\)"),                                 # a call: update()
                  re.compile(r"[!=]=|::|->\s*\w+\("))                          # code operators


def _outcome_warning(outcome: str, out: Outcome) -> None:
    """The words of `done` are for the owner who was not in the session (feedback 2026-09-16: «Commit a1b2c3d4e5
    removed region == EU check and gutted update()» — a code trace where the owner wanted «why was it
    disconnected»). The tool cannot judge meaning; it can see a token class: a commit hash, a call, an operator.
    A trace is proof — `ref:<hash>`, `file:<source>` — not the words. Shown, never refused."""
    found = [m.group(0) for rx in CODE_TRACE_RES for m in rx.finditer(outcome)]
    if not found:
        return
    hashes = [t for t in found if re.fullmatch(r"[0-9a-f]{7,40}", t)]
    proof = f"ref:{hashes[0]}" if hashes else "ref:<trace>"
    out.warn(f"the words of done read like a code trace ({', '.join(found[:3])}) — the owner reads TODO and JOURNAL: say what "
             f"came out for the item, in the owner's words; the trace is proof, not the words: {proof} · file:<the source file> "
             f"(el help practice)")


def _is_kind_token(token: str) -> bool:
    """A leading argument of `done` that names evidence: `file:…` · `ref:…` · `run:…` · `owner`."""
    return bool(re.fullmatch(r"(file|ref|run):.+", token, re.S)) or token.strip() == "owner"


RERUN_NOTE = "to re-run:"  # the note that tells the second hand what a run proof needs beyond its command


def _rerun_question(proofs: List[Tuple[str, str]], items: List[grammar.Item], case: Optional[Path] = None) -> List[str]:
    """The second hand re-runs from the brief alone; what the command does not say is lost on the way (the owner's word,
    2026-10-20: «add the context — how to run it, what details the second hand needs»; a live report the same day: a fresh
    checker timed out until it was told the doer's proxy and TLS settings, which no record carried). Asked of each item
    of the call that has no `to re-run:` note yet, whether the run came with the tick or after it (Codex, 2026-10-20)."""
    if not any(k == "run" for k, _ in proofs):
        return []
    bare = [it.ref for it in items if not any(n.lower().startswith(RERUN_NOTE) for n in it.notes)]
    if not bare:
        return []
    own = _todo_own_lines(case) if case is not None else 0
    if own + len(bare) > grammar.TODO_MAX_LINES:  # the note would be refused (F4): said with the room it needs, not as a
        # ready command (a live wall report, 2026-10-21: the question printed `el todo note 2.2 'to re-run: …'` six times
        # over a TODO at 200 lines of the agent's text, and six notes were refused)
        return [f"a fresh hand re-runs it from the brief alone — what the command does not say (the folder, a setting, the "
                f"input, a login) belongs in a `{RERUN_NOTE}` note the brief carries, and TODO holds {own} of "
                f"{grammar.TODO_MAX_LINES} lines of your text: make room first — {grammar.make_room(_todo_text_lines(case), hands=_case_two_hands(case))} "
                f"— then el todo note {bare[0]} '{RERUN_NOTE} …'"]
    return [f"a fresh hand re-runs it from the brief alone — does it need what the command does not say (the folder, a "
            f"setting, the input, a login)? el todo note {', '.join(bare)} '{RERUN_NOTE} …' — one line, "
            f"{grammar.POCKET_CHARS} chars at most, like «{RERUN_NOTE} cd web, Node 18» (a longer story: a file of the case, "
            f"its link in the note); the brief carries it; secrets stay out"]  # the limit before the first refusal, a short sample (the radio, Codex #32:
    # a 152-char note was refused at 150 — a count and «nothing written» helped, the limit up front would have saved it)


def _todo_text_lines(case: Path) -> List[str]:
    """TODO's lines as it stands, without the stamp — read, never written."""
    try:
        return stamp.split(store.read(case, "TODO.md"))[0].rstrip("\n").split("\n")
    except (StoreError, OSError):
        return []


def _todo_own_lines(case: Path) -> int:
    """F4's count of the agent's lines in TODO as it stands — read, never written."""
    return grammar.todo_lines(_todo_text_lines(case))[0]


def todo_done(case: Path, ref: str, tokens: List[str], outcome: str = "", fact: Optional[str] = None) -> Outcome:
    """Done with evidence (F20): `el todo done N.M <kind> [<kind> …] "what came out"` — the kinds come
    first (file:<path> · ref:<trace> · run:"<command → outcome>" · owner), several when the proof is several
    things; the outcome goes to the journal as `RESULT · N.M: <kinds> — …` and under the TODO line as
    `result: …` with one proof line per kind (F22). The tick, the words and the proofs are one write.
    Nothing to say? Then it was not done: `el todo cancel N.M "why"`. A second `done` on a done item ADDS
    evidence (the owner's word, 2026-09-15: several artifacts per item) and renews the words only when given —
    the door for items ticked before 1.5.0; no RESULT, since the tick is not new (2026-09-22)."""
    out = Outcome()
    if not re.fullmatch(r"[\d.,\s–-]+", ref) or "." not in ref:
        raise StoreError("use `el todo done N.M <kind> \"what came out\"` (or a range N.A-N.B, a list N.A, N.B) for items, "
                         "`el phase close N` for a phase", 2)
    if not tokens:
        _parse_evidence(case, ref, "")  # raises the four-kinds refusal
    proofs: List[Tuple[str, str]] = []
    for token in tokens:
        kind, proof = _parse_evidence(case, ref, token)
        if kind == "ref" and order.link_parts(proof.split(" ")[0]) is not None and _evidence_file(case, proof.split(" ")[0]) is not None:
            out.warn(f"ref:{proof} is a file in reach — file:{proof.split(' ')[0]} would be checked (it exists) and linked; "
                     f"ref is for a trace outside the case a person checks elsewhere")
        if (kind, proof) not in proofs:
            proofs.append((kind, proof))
    outcome = " ".join(outcome.split())
    _outcome_warning(outcome, out)
    todo = _todo(case, out)
    phase, items = _select_items(todo, ref, case)
    gone = [it for it in items if it.cancelled]
    if gone:  # F25: a cancelled sub-item stays in sight, ended — done on it would be a second end
        raise StoreError(f"{gone[0].ref} is cancelled ({gone[0].cancel_reason}) — the path came back? el todo reopen {gone[0].ref} "
                         f"\"why it is open again\", then done", 4)
    for it in items:
        if not it.done and it.open_subs():
            _open_subs_refusal(it, f"el todo done {it.ref} …")
    fresh_items = [it for it in items if not it.done]
    if fresh_items and phase.n and _could_open(case, todo, phase):  # the door before the work, not after it (feedback 2026-10-05)
        opener = f"el phase open {phase.n}" + ("" if phase.summary else " --goal '<what it delivers>'")  # a plan without a goal needs one
        raise StoreError(f"phase {phase.n} {phase.name} is planned, not open — it can open now: {opener} "
                         f"(its file holds the goal and the digest), then el todo done {ref} … · adding items to the plan stays "
                         f"open; work that ends out of turn — beside a phase still running — closes from the plan", 4)
    _outside_copy_refusal(case, [it for it in items if it.done], proofs, outcome, tokens, ref, fact)
    if all(it.done for it in items):  # a proof for an old tick: an edit of the record, not a new event
        attached = _attach_evidence(case, todo, phase, items, proofs, outcome, out)
        attached.say(*_rerun_question(proofs, items, case))
        return attached
    if not outcome:
        # the proof came, the words did not — said as such, and the command printed whole, each proof quoted (an agent's
        # report through `el feedback --wall`, pm-haiku-7, 2026-10-07: the refusal echoed a proof with spaces unquoted,
        # and the agent read it as a quoting error, not as the missing second argument)
        quoted = " ".join(t if re.fullmatch(r"[\w.:/@+-]+", t) else _sh(t) for t in tokens)
        raise StoreError(f"done needs what came out (F20) — the proof is here, the words are not: the outcome is a separate "
                         f"argument after the proof(s), in your words: el todo done {ref} {quoted} \"what came out\" — "
                         f"nothing came out? then it was not done: el todo cancel {ref} \"why\"", 2)
    # the `result:` line is el's (rendered from done) and it is whole: not counted in any limit, never cut (the owner's word,
    # 2026-09-25 — it reverses 2026-09-16, when el shortened it with «…»: the part cut off was lost to the owner reading TODO)
    shown_outcome = outcome
    fact = " ".join(fact.split()) if fact is not None else None
    if fact == FACT_FROM_RESULT:  # one form, one meaning at every door: `=` is the result's words (feedback 2026-10-08: done
        fact = " ".join(outcome.split())  # recorded a literal «=» as an established fact, while `todo fact N.M =` took the words)
    expected_facts = [it for it in items if it.fact and not it.done]
    if expected_facts and fact is None:  # an expected fact asks for its verdict: confirmed, changed, or none
        it0 = expected_facts[0]
        raise StoreError(f"{it0.ref} expected the fact «{it0.fact}» — what is established now? "
                         f"el todo done {ref} {' '.join(_word(t) for t in tokens)} {_q(outcome)} --fact confirmed · "
                         f"--fact \"the fact as it turned out\" · "
                         f"--fact = (the result's words) · --fact - (no fact came out)", 2)
    if fact is not None and fact.lower() not in ("confirmed", "same") and fact not in FACT_NONE:
        fact = _pocket_text("fact", fact, ref)
    _proof_warnings(phase, items, proofs, out, case, outcome)
    already = [it for it in items if it.done]
    fresh = [it for it in items if not it.done]
    blocking = _blocking(case, todo)
    done_now = {f"{it.ref}" for it in fresh}
    was = {f"{it.ref}": (list(it.evidence), it.result) for it in already}
    signed = f"{_sign_text(case)} · {_now()[0]}"
    phase_had_done = any(it.done for it in grammar.flat(phase.items))  # before this call marks its own (Codex, 2026-10-20)
    for it in fresh:
        it.done, it.held, it.hold_reason = True, False, ""
        it.evidence = list(proofs)
        it.done_by = signed  # L8: who did it, on the item itself — read later, never guessed from the journal
    # A proof that is the owner's word and nothing else is his acceptance too (a wall report, 2026-11-30: «done 2.4 owner
    # 'the owner: …it is accepted'» stood [/], the close asked for accept --by owner with the same words): a second hand has
    # nothing to re-run — the only one who can confirm it is the owner, and he said it. Accepted in the same write, counted
    # as the owner's word. A file or a run added to it later joins the record as a proof for an old tick (_attach_evidence);
    # a new version of a file it holds is a new claim, and its acceptance starts over.
    said_once = ([it for it in fresh if it.evidence and all(k == "owner" for k, _ in it.evidence)]
                 if fresh and all(k == "owner" for k, _ in proofs) and _case_two_hands(case) else [])
    for it in said_once:
        it.accepted = f"owner · {_session_word('owner')} · {_now()[0]}"
    moved: list = []
    renewals: list = []  # (ref, path) of each line renewed — `renewed` names the words below, the moves read this
    renewed = [it for it in already if _merge_proofs(case, it, proofs, moved, renewals)]  # L8: the same door as on done items
    taken = _hand_taken(case, renewed)
    for it in renewed:
        it.done_by = signed  # a new version is a new claim, and this hand made it
    owed_again = [it for it in renewed if it.accepted]
    for it in owed_again:
        it.accepted = ""
    fact_note = ""
    for it in items:
        if it in already and it.result and it not in renewed:
            continue  # a done item in the call keeps its result: the RESULT of this call carries the words (2026-10-23)
        it.result = shown_outcome
        if fact is not None:
            if fact.lower() in ("confirmed", "same"):
                fact_note = f" · fact confirmed: {it.fact}" if it.fact else ""
            elif fact in FACT_NONE:
                fact_note = " · no fact" if it.fact else ""
                it.fact = ""
            else:
                fact_note = f" · fact: {fact}"
                it.fact = fact
    out.absorb(_write_todo(case, todo))
    refs = _refs(phase, items)
    shown = " · ".join(f"{k} {pr}".strip() for k, pr in proofs)
    short, expect_lines = _expect_check(phase, items)
    sid = session_id()
    event = f"{refs}: {shown} — {outcome}" + (f" ({short})" if short else "") + fact_note
    try:
        _render_event("RESULT", event)
    except TooLong:  # the exact command is the long part: a door that keeps it whole (a Codex report, 2026-11-06: a Jest
        cmd = max((pr.split(" → ", 1)[0] for k, pr in proofs if k == "run"), key=len, default="")  # call of 1 189 chars)
        script = _shown_path(case / "artifacts" / f"{items[0].ref}-run.sh")  # run from where el runs (the second hand)
        if len(cmd) > LONG_RUN and _fits("RESULT", event.replace(cmd, f"sh {script}")):  # only when the command overflows
            raise TooLong(f"event text is too long even for a headline plus {grammar.EVENT_BODY_LINES} body lines (F7): the run "
                          f"command alone is {len(cmd)} chars — save the exact command as a file of the case ({script}, or "
                          f"the invocation JSON beside it) and prove with run:\"sh {script} → what came out\": the second "
                          f"hand re-runs the same file, nothing of the command is lost", 3)
        raise
    out.lines += log(case, "RESULT", event, f"p{phase.n}", trailer=f"session: {sid}" if sid else "").lines
    out.say(*_sign_ask(case))
    _say_folded(case, phase, said_once, out)
    for it in fresh:
        left = [f"{r} ({st})" for r, st in blocking.get(f"{it.ref}", []) if r not in done_now]  # each by its state: gone is not open
        if left:
            out.warn(f"{it.ref} was after {', '.join(left)} — was the dependency wrong, or the order?")
    if len(fresh) == 1:
        out.say(Stored(f"done: {_refs(phase, fresh)} {fresh[0].text} → TODO.md (result + {len(proofs)} proof line(s)) · RESULT in the "
                       f"journal · evidence: {shown}"))  # the item's words and its proof as stored: no command el composed
    elif fresh:
        out.say(Stored(f"done: {_refs(phase, fresh)} ({len(fresh)} items) → TODO.md · one RESULT in the journal · evidence: {shown}"))
    out.say(*expect_lines)  # after `done:` — the promise, then what arrived
    if said_once:
        out.say(f"accepted: {_refs(phase, said_once)} by the owner's word — it is the only proof, and only the owner could "
                f"confirm it: nothing for a second hand to re-run (this case's rule: two hands — the owner is the other)")
    out.say(*_rerun_question(proofs, items, case))
    if fresh and not phase_had_done and _real_phase(todo, phase) and not phase.done and not _phase_file(case, phase.n, phase.name).exists():
        # work in a planned phase beside one in flight is lawful, and it closes from the plan — said at the first done of the
        # phase, with what its close will ask (a live report, 2026-10-20: four dones passed in silence, then the close
        # refused twice — the phase was only planned, and its promise [owner] nothing had proved)
        running = [p for p in _running_phases(case, todo) if p.n != phase.n]
        flight = f"phase {running[0].n} {running[0].name} is in flight" if running else "the phase before it has not ended"
        asks, bare = [], []
        for slots, status, _, _ in _goal_promises(phase, phase.summary or ""):  # a fork decided by one side asks no more
            if status == "proved":
                continue
            asks.append(_fork_text(slots))
            if status == "uncovered" and any(w for _, w in slots):  # a bare kind is proved by any proof of it: no carrier asked
                bare.append(next((k, w) for k, w in slots if w))
        door = _add_door(phase.n, _slot(*bare[0])) if bare else ""
        gap = (f"; its close asks for {' · '.join(asks)}, none proved yet" if asks else "") + (
            f"; no item carries {' · '.join(_slot(*s) for s in bare)}" + (f": {door}" if door else "") if bare else "")
        # the close printed whole, with the two lessons it asks of every phase (a live wall report, 2026-10-20: the note sent
        # the agent to `el phase close 2 "…"`, and that close was refused twice for reflect and align)
        out.say(f"note: phase {phase.n} {phase.name} is planned, not open — {flight}: this work closes from the plan once every "
                f"item ended — el phase close {phase.n} \"what came out\" --reflect \"the lesson\" --align \"what changes next\"{gap}")
    if _real_phase(todo, phase):  # the moment a fork is decided — the other side named while the point is fresh (2026-10-09)
        promises = _goal_promises(phase, _phase_goal(case, phase))
        for promise in promises:
            won, left = _fork_left(phase, promise, promises)
            if left and promise[2] in {f"{it.ref}" for it in items}:
                out.say(f"  {_fork_point(phase.n, promise, won, left)}")
    for it in items:
        if it.fact:
            out.say(f"  fact {it.ref}: «{it.fact}» — established; it enters the chain: el facts")
    hints.attach(out, "todo_done", items=items, proofs=proofs)
    if owed_again:
        out.say(f"new version recorded for {_refs(phase, owed_again)} → acceptance starts over: el todo brief {owed_again[0].ref} "
                f"— the old verdict stays in the journal")
    out.say(*taken)
    for it in already:
        ev0, words0 = was[f"{it.ref}"]
        before = " · ".join(f"{k} {pr}".strip() for k, pr in ev0) or "untyped"
        renewed = (f"result renewed (was: «{words0}»)" if words0 and words0 != outcome and it.result == outcome
                   else "result kept")
        out.say(Stored(f"{it.ref} was already done — evidence now: "  # the proofs as recorded
                       f"{' · '.join(f'{k} {pr}'.strip() for k, pr in it.evidence)} (was: {before}) · {renewed} · RESULT in the journal"))
    grown = [it for it in already if not it.accepted and len(it.evidence) > len(was[f"{it.ref}"][0])]
    if grown:  # a range of open and done items: the done ones got a line too (Codex, round 3)
        out.say(_stray_door(phase, grown))
    out.say(*_moved_lines(moved, set(renewals)))
    return out


def _moved_lines(moved, renewed=()) -> List[str]:  # renewed: (ref, path) of the lines that changed bytes
    """What a move of a proof onto the kept version did, said as such: no new claim, no new version, the acceptance kept.
    Where the place it moved to was a proof of the item of its own, in other bytes, that line changed — a new version, and
    the acceptance starts over: an acceptance does not record which bytes it saw, so el cannot tell bytes added after it
    from bytes it was given on (feedback 2026-12-05: one done said «the acceptance stays» and «acceptance starts over»;
    the Codex acceptance of 2026-12-09: keeping it dropped an accepted file's own bytes)."""
    return [(f"{ref}: the proof in {old} moved to {new} — the version done against (#{version}); but {new} was a proof of "
             f"{ref} of its own, in other bytes, and that line changed: a new version — the acceptance starts over, as said "
             f"below (an acceptance does not record which bytes it saw)") if (ref, new) in renewed else
            (f"{ref}: the proof moved to {new} — it holds the version done against (#{version}), the same bytes the proof "
             f"in {old} named; not a new claim — but another proof of {ref} is a new version in this call, so the acceptance "
             f"starts over, as said below") if any(r == ref for r, _ in renewed) else
            (f"{ref}: the proof moved to {new} — it holds the version done against (#{version}), the same bytes the proof "
             f"in {old} named; not a new claim: the doer, the acceptance and the result stay") for ref, old, new, version in moved]


ACCEPT_WORD_RE = re.compile(r"приёмк|приемк|принять|принят[ьоаы]|\baccept", re.I)
ACCEPT_WHO_RE = re.compile(r"рук|hand|сесси|session|субагент|subagent|\b\d+\.\d+", re.I)


def acceptance_as_text(case: Optional[Path], text: str) -> str:
    """Acceptance written as words of the plan — an item «accept 1.1–1.3 with a clean hand, not this session», a goal
    slot «[owner: acceptance by a clean hand]» — is a wall nobody can pass (the live migration of 2026-10-07: the rule
    «two hands» was lost, agents rebuilt it as text, and four fresh sessions in a row read «not this session» as
    themselves). el does not judge meaning; a word of acceptance next to a hand, a session or an item number is narrow
    enough to name the door (the owner's word, 2026-10-08)."""
    if case is None or not text or not (ACCEPT_WORD_RE.search(text) and ACCEPT_WHO_RE.search(text)):
        return ""
    line = ("acceptance written as text reads as a wall: every next session takes «not this session» for itself, and an "
            "[owner] slot waits for the owner alone. Acceptance is not an item — the second hand runs el todo accept N.M "
            "over the done item (el todo brief N.M prints its task) — el help acceptance")
    if not _case_two_hands(case):
        line += (" · this case has no rule «two hands»: one Context line switches it on — el readme add context "
                 f"\"{RULE_TWO_HANDS}\"")
    return line


def _hand_taken(case: Path, items) -> List[str]:
    """A new version signed by another session than the one that did the item names what it costs (the live migration of
    2026-10-07: each fresh session improved the map, recorded the new version and so became its doer — and none came
    only to check, so the acceptance never happened). The words are said before the item is re-signed."""
    if not _case_two_hands(case):
        return []
    sid = session_id()
    lines = []
    for it in items:
        m = re.search(r"\bsession (\S+)", it.done_by or "")
        if sid and m and m.group(1) != sid[:len(m.group(1))]:
            lines.append(f"{it.ref}: this version is signed by this session — it was session {m.group(1)}'s; you are its "
                         f"doer now, and its acceptance is another hand's: a fresh session or a clean-context subagent "
                         f"(el todo brief {it.ref}). Came only to check? A version you did not make is still a new claim — "
                         f"say so in the words, and leave the acceptance to the next hand")
    return lines


def _open_subs_refusal(it: grammar.Item, then: str) -> None:
    """F25: an item is assembled from its sub-items, as a phase from its items — it ends only when each of them has ended.
    The refusal names each open one and both of its ends."""
    left = it.open_subs()
    named = ", ".join(f"{s.ref} ({'on hold' if s.held else 'open'})" for s in left)
    s0 = left[0].ref
    raise StoreError(f"{it.ref} rests on its sub-items — {named}: end each first — el todo done {s0} <kind> \"what came out\" · "
                     f"el todo cancel {s0} \"why it is no longer needed\" — then {then}", 4)


def _merge_proofs(case: Path, it: grammar.Item, proofs, moved: Optional[list] = None,
                  renewals: Optional[list] = None) -> Optional[Tuple[str, str, str]]:
    """Put `proofs` onto a done item: one proof line per file — the same file replaces its line (and any duplicate the item
    carries), another kind or file is added. A version is never dropped silently: when the line had one and the new proof
    has none (the file moved where el gives no version), the version is kept by hashing the file. Returns (path, was, now)
    when the file came in another version — a new claim (L8; Codex's review of 2026-10-02: a range mixing an open and a
    done item appended a second line of the same file, and a proof without a version erased tracking and kept the
    acceptance). A file that holds the very version a proof of the item was done against, while that proof's own file no
    longer holds it (changed or gone), takes that proof's line: the bytes handed in, and maybe accepted, are the same — only
    where they lie moved, so the acceptance stays (feedback 2026-10-13: the kept copy of round one was ADDED beside the
    changed file, and Order kept the item; feedback 2026-11-13: the old file need not have changed — the same bytes are
    the same proof). Each move goes to `moved` as (ref, old path, new path, version)."""
    renewed = None
    # a file the item already proves by comes first: its new version is seen before a move could take its line away —
    # the same call gives the same outcome in any order of its proofs (Codex acceptance, round 12: the copy first moved
    # the stale line off, and the live file's new version joined as a fresh line, the acceptance kept)
    was_at = {_link_path(pr): grammar.split_fingerprint(pr)[1] for k, pr in it.evidence if k == "file"}
    standing = {_link_path(pr) for k, pr in proofs if k == "file" and grammar.split_fingerprint(pr)[1]
                and was_at.get(_link_path(pr)) == grammar.split_fingerprint(pr)[1]}  # named again in the bytes it held
    # the lines that stand first, then files the item proves by in new bytes, then new files by their path — the same
    # call, the same lines, in any order of its words (Codex acceptance, rounds 12–13)
    proofs = sorted(proofs, key=lambda kp: (0, "") if kp[0] == "file" and _link_path(kp[1]) in standing
                    else (1, _link_path(kp[1])) if kp[0] == "file" and _link_path(kp[1]) in was_at  # by path (round 14)
                    else (2, _link_path(kp[1]) if kp[0] == "file" else ""))
    fresh: set = set()  # lines whose bytes this call wrote (a new version, a new file) — no version anything was done against
    for kind, proof in proofs:
        if kind != "file":
            if (kind, proof) not in it.evidence:
                it.evidence.append((kind, proof))
            continue
        path = _link_path(proof)
        version = grammar.split_fingerprint(proof)[1]
        # the same bytes under another path are the same proof, whether or not the old file still holds them: one line,
        # moved at once (feedback 2026-11-13: a copy made before the live file changed was ADDED as a second proof, and
        # only a second done, after the edit, moved it)
        # the same bytes are one proof (2026-11-13); which line stands is not the order of the words: a line whose file
        # the call names in the bytes it already held stands, others move onto it (Codex acceptance, round 13: two
        # accepted files, one given the other's bytes — the order of the two words decided which path stayed)
        # and only a version something was done against moves: bytes this very call wrote are no such version (Codex
        # acceptance, round 15: two lines renewed to one new version — the output called it «the version done against»)
        stale = {_link_path(pr) for k, pr in it.evidence if version and k == "file" and _link_path(pr) != path
                 and grammar.split_fingerprint(pr)[1] == version and _link_path(pr) not in standing}
        told = stale - fresh  # the same bytes are one proof, new bytes too (round 18: a file and its copy in one done
        # gave two lines); only a version something was done against is told as moved (round 15)
        if path not in was_at and version and any(k == "file" and _link_path(pr) in standing
                                                  and grammar.split_fingerprint(pr)[1] == version for k, pr in it.evidence):
            continue  # a new path in the bytes a standing line holds is that proof already: one line (2026-11-13)
        if stale and moved is not None:
            for old in sorted(stale):  # told from the state before the call (round 17), and to where the line ends — a line
                prior = [m for m in moved if m[0] == it.ref and m[2] == old]  # moved here earlier in this call goes on with
                for m in prior:                                                # it (round 19)
                    moved.remove(m)
                if prior:
                    moved.extend((it.ref, m[1], path, m[3]) for m in prior)
                elif old in told:
                    moved.append((it.ref, old, path, version))
        same = [j for j, (k, pr) in enumerate(it.evidence) if k == "file" and _link_path(pr) == path]
        if not same:
            at = next((j for j, (k, pr) in enumerate(it.evidence) if k == "file" and _link_path(pr) in stale), None)
            if at is None:
                it.evidence.append((kind, proof))
                fresh.add(path)
            else:
                it.evidence[at] = (kind, proof)  # in its place: the proof moved, it did not change
            it.evidence = [(k, pr) for k, pr in it.evidence if not (k == "file" and _link_path(pr) in stale)]
            continue
        it.evidence = [(k, pr) for k, pr in it.evidence if not (k == "file" and _link_path(pr) in stale)]
        same = [j for j, (k, pr) in enumerate(it.evidence) if k == "file" and _link_path(pr) == path]
        was = next((grammar.split_fingerprint(it.evidence[j][1])[1] for j in same if grammar.split_fingerprint(it.evidence[j][1])[1]), "")
        link, now = grammar.split_fingerprint(proof)
        if was and not now:
            now = _fingerprint(case / path) or "unreadable"
            proof = f"{link} · #{now}"
        it.evidence[same[0]] = (kind, proof)
        for j in reversed(same[1:]):
            del it.evidence[j]
        if now != was:  # a version written in this call — a first one too (Codex acceptance, round 16: a folder el
            fresh.add(path)  # began to version gave its line a first version, taken for «the version done against»)
        if was and now != was:
            renewed = (path, was, now)
            if renewals is not None:  # every path renewed, by path: the story of a move reads its own file (Codex, round 3)
                renewals.append((it.ref, path))
    return renewed


def _new_proofs(it: grammar.Item, proofs) -> List[Tuple[str, str]]:
    """The proofs of a call the done item does not carry yet — a file by its path (the same path in other bytes is a new
    version, not a new proof), any other kind by its words."""
    paths = {_link_path(pr) for k, pr in it.evidence if k == "file"}
    return [(k, pr) for k, pr in proofs if (k == "file" and _link_path(pr) not in paths) or (k != "file" and (k, pr) not in it.evidence)]


def _attach_evidence(case: Path, todo: grammar.Todo, phase: grammar.Phase, items, proofs, outcome: str, out: Outcome) -> Outcome:
    """`done` on items that are already done: the proofs join theirs, the words are renewed only when given.
    No RESULT, `last:` untouched — the tick is not new, and the journal grows only from what changes the
    next reader's knowledge (P5; feedback 2026-09-22: kinds attached to six old ticks wrote six RESULTs,
    «the journal filled with bookkeeping»). The TODO lines carry the proofs; git keeps the edit."""
    _proof_warnings(phase, items, proofs, out, case, outcome)
    renewed = []  # L8: the same file in another version — a new claim, not a proof for an old tick
    moved: list = []  # the version done against, found kept in another file — the proof moves, the claim stays
    befores = {}
    # a new proof with other words beside a result the item has: the proof joins and the result stays — the words say what
    # this proof shows, so they go to the journal with it (the DECISION of 2026-09-15: a second done ADDS, it does not
    # replace; a live report, 2026-10-23: `done 9.2 file:B 'local proof before deploy'` replaced the result, and the brief
    # read «the doer says came out: local proof before deploy»). The words with no new proof restate the result, as before.
    captions = {it.ref: _new_proofs(it, proofs) for it in items
                if outcome and it.result and outcome != it.result and _new_proofs(it, proofs)}
    counts = {it.ref: len(it.evidence) for it in items}  # how many proof lines each had: a line added is said with its door
    renewals: list = []
    for it in items:
        befores[it.ref] = " · ".join(f"{k} {pr}".strip() for k, pr in it.evidence) or "untyped"
        r = _merge_proofs(case, it, proofs, moved, renewals)
        if r:
            renewed.append((it, *r))
    # a move is not a new claim, so it does not restate the result either: the words given with it say what the move is,
    # and they go to the journal beside the moved proof (feedback 2026-11-13: the second done on the kept copy printed
    # «result renewed» — the accepted item's result became words about bookkeeping)
    for it in items:
        to = [new for ref_, _, new, _ in moved if ref_ == it.ref]
        if to and it.ref not in captions and outcome and it.result and outcome != it.result:
            captions[it.ref] = [(k, pr) for k, pr in proofs if k == "file" and _link_path(pr) in to]
    if renewed and not outcome:
        it, path, was, now = renewed[0]
        same = _same_words([it], path, case, "")
        same = f" · it shows what it showed, only edited (a summary, a typo): the same words — {same}" if same else ""
        raise StoreError(f"{it.ref}: a new version of {path} (#{was} → now #{now}) is a new claim — say what this version is: "
                         f"el todo done {it.ref} {_file_arg(path, case)} \"what this version is\"{same}", 2)
    for it in items:
        before = befores[it.ref]
        words = ""
        if it.ref in captions and not any(r[0] is it for r in renewed):
            words = f" · result kept «{order._short(it.result, 60)}» — your words go to the journal with the proof"
        elif outcome and outcome != it.result:
            words = f" · result renewed (was: «{it.result or '—'}»)"
            it.result = outcome
        out.say(Stored(f"{it.ref} was already done — evidence now: "  # the proofs as recorded
                       f"{' · '.join(f'{k} {pr}'.strip() for k, pr in it.evidence)} (was: {before}){words}"))
    added = [it for it in items if not it.accepted and len(it.evidence) > counts[it.ref]]
    if added:  # a stray line has its honest door already (a report, 2026-11-29: «nothing removes one wrong proof line»)
        out.say(_stray_door(phase, added))
    out.say(*_moved_lines(moved, set(renewals)))
    if renewed:  # what was done, and maybe accepted, was other bytes: the new version is a RESULT, its acceptance starts over
        owed = [it for it, *_ in renewed if it.accepted]
        for it in owed:
            it.accepted = ""
        signed = f"{_sign_text(case)} · {_now()[0]}"
        taken = _hand_taken(case, [it for it, *_ in renewed])
        for it, *_ in renewed:
            it.done_by = signed  # L8: a new version is a new claim, signed by the hand that made it
        out.say(*_sign_ask(case))
        out.absorb(_write_todo(case, todo))
        refs = ", ".join(sorted({it.ref for it, *_ in renewed}, key=lambda r: [int(x) for x in r.split(".")]))
        shown = " · ".join(f"{k} {pr}".strip() for k, pr in proofs)
        def merged(it, path: str, now: str) -> str:  # a renewed line that is one proof with another now says so (round 20) —
            kept = {_link_path(pr): grammar.split_fingerprint(pr)[1] for k, pr in it.evidence if k == "file"}  # of its own
            if path in kept:                                                                    # item (round 21)
                return ""
            other = next((p for p, v in kept.items() if v == now), None)
            return f", one proof with {other} now" if other else ""
        changes = "; ".join(f"{it.ref} {path} #{was} → #{now}{merged(it, path, now)}" if len({x[0].ref for x in renewed}) > 1
                            else f"{path} #{was} → #{now}{merged(it, path, now)}" for it, path, was, now in renewed)
        sid = session_id()
        text = f"{refs}: {shown} — {outcome} (new version: {changes})"
        try:  # the proof shown carries its version mark; the tail says the change — dropped when it is what overflows
            _render_event("RESULT", text)  # (Codex, round 3: an 870-char result could not be re-recorded at all; in HEAD too)
        except TooLong:
            text = f"{refs}: {shown} — {outcome}"
        out.lines += log(case, "RESULT", text, f"p{phase.n}", trailer=f"session: {sid}" if sid else "").lines
        two = _case_two_hands(case)
        out.say(f"new version recorded: {refs} ({changes}) → TODO.md · RESULT in the journal"
                + (f" · acceptance starts over: el todo brief {owed[0].ref} — the old verdict stays in the journal" if owed else "")
                + (f" · a verdict given for the old version does not carry to this one: the acceptor checks it — "
                   f"el todo brief {renewed[0][0].ref}" if two and not owed else ""),
                *taken)
        return out
    out.absorb(_write_todo(case, todo))
    said = {r: cs for r, cs in captions.items() if not any(x[0].ref == r for x in renewed)}
    if said:  # what the new proof shows, in the doer's words — history, beside the tick's own RESULT
        sid = session_id()
        for ref_, cs in said.items():
            shown = " · ".join(f"{k} {pr}".strip() for k, pr in cs)
            out.lines += log(case, "RESULT", f"{ref_}: {shown} — {outcome}", f"p{phase.n}",
                             trailer=f"session: {sid}" if sid else "").lines
        ref0 = next(iter(said))
        it0 = next(it for it in items if it.ref == ref0)
        arg = _restate_arg(case, it0, proofs)
        again = (f": el todo done {ref0} {arg} \"…\"" if arg
                 else " — the same done with a proof it already has and the new words")
        out.say(f"→ TODO.md · RESULT in the journal: the proof with your words; the result stays — words with no new "
                f"proof restate it{again}")
    else:
        out.say("→ TODO.md · no journal event: the tick is not new, only its proof (the words stay unless you give new ones)")
    out.say(*_expect_check(phase, items)[1])  # the promise, then what is attached now
    return out


def _restate_arg(case: Path, it: grammar.Item, brought: Sequence[Tuple[str, str]] = ()) -> str:
    """The proof a `done` on this done item would only restate — its words then replace the result and nothing else —
    as the door reads it back; "" when it holds none such, and the door is said in words. One rule for every door that
    prints it (done's own line, a correction of an item's result — 2026-12-17). Not a file whose bytes are no longer the
    version it was done against: that done records a new version and clears the acceptance. Of several, the one this
    call `brought` first (the acceptor's rounds, 2026-11-18: `<a proof it has>`, `file:<its path>` of a deleted file,
    `file:b` after b and c of the same bytes left c, and a changed `file:a` — each run as printed did another thing than
    restate)."""
    key = lambda k, pr: (k, _link_path(pr) if k == "file" else pr)
    wanted = {key(k, pr) for k, pr in brought}

    def same_again(k: str, pr: str) -> bool:
        version = grammar.split_fingerprint(pr)[1] if k == "file" else ""
        return not version or _fingerprint(case / _link_path(pr)) == version
    held = [(k, pr) for k, pr in it.evidence if same_again(k, pr)]
    k0, pr0 = next((p_ for p_ in held if key(*p_) in wanted), held[0] if held else ("", ""))
    arg = (_file_arg(_link_path(pr0), case) if k0 == "file" else "owner" if k0 == "owner"
           else _word(f"{k0}:{pr0}") if k0 else "")
    return "" if arg == "file:<its path>" else arg  # the placeholder _file_arg prints, asked of it — not any «<» (Codex, r11:
    # `run:check 1<2 → OK` is a proof that restates)


def _split_suffixes(text: str):
    """`text — after: N.M, case — due: YYYY-MM-DD` → (text, due, after); either suffix may be absent.
    A date the tool can parse is a date it can count (feedback 2026-09-03); a dependency the tool
    can parse is a dependency it can check (F19)."""
    text = " ".join(text.split())
    due, after = "", []
    if " — due: " in text:
        text, d = text.rsplit(" — due: ", 1)
        due = _valid_date(d.strip())
    if " — after: " in text:
        text, refs = text.rsplit(" — after: ", 1)
        after = [x.strip() for x in refs.split(",") if x.strip()]
    return text.strip(), due, after


def _all_items(todo: grammar.Todo) -> List[grammar.Item]:
    """Every live node of TODO — items and their sub-items (F25); a cancelled sub-item is gone from the work like a
    cancelled item, it only stays in sight."""
    return [it for p in todo.phases for it in grammar.flat(p.items)]


def _find_cycle(todo: grammar.Todo) -> Optional[List[str]]:
    """A cycle among `after` edges between items, as a path; None when the graph is a DAG."""
    graph = {it.ref: [r for r in it.after if re.fullmatch(grammar.ITEM_REF, r)] for it in _all_items(todo)}
    color = {k: 0 for k in graph}
    stack: List[str] = []

    def visit(u: str):
        color[u] = 1
        stack.append(u)
        for v in graph.get(u, []):
            if v not in graph:
                continue
            if color[v] == 1:
                return stack[stack.index(v):] + [v]
            if color[v] == 0:
                found = visit(v)
                if found:
                    return found
        stack.pop()
        color[u] = 2
        return None

    for k in graph:
        if color[k] == 0:
            found = visit(k)
            if found:
                return found
    return None


def _set_after(case: Path, todo: grammar.Todo, item: grammar.Item, refs: List[str]):
    """Validate and set `after` (F19): every N.M exists (any phase) and is not the item itself, a
    name is a nested case; no cycle appears. Raises before anything is written."""
    kids = {k.name for k in order.child_cases(case, _is_project(case))}
    items = {f"{it.ref}" for it in _all_items(todo)}
    me = f"{item.ref}"
    clean: List[str] = []
    for ref in refs:
        if not grammar.AFTER_REF_RE.fullmatch(ref):
            raise StoreError(f"`{ref}` — after expects N.M or a nested case name (F19)", 2)
        if re.fullmatch(grammar.ITEM_REF, ref):
            if ref == me:
                raise StoreError(f"{me} cannot be after itself", 2)
            if ref not in items and not _done_in_closed(case, todo, [ref]):  # done in a closed phase: an input already there
                under = ".".join(ref.split(".")[:-1]) if ref.count(".") == 2 else ref.split(".")[0]  # a sub-item: its item
                raise StoreError(f"no item {ref} to be after{_no_item_cause(case, under)} — check the number or add it first: "
                                 f"el todo add {under} \"…\"", 4)  # a door that runs as printed, not `N` (rounds 7, 9)
        elif ref not in kids:
            raise StoreError(f"`{ref}` is neither an item N.M nor a nested case here" + (f" (cases: {', '.join(sorted(kids))})" if kids else ""), 4)
        if ref not in clean:
            clean.append(ref)
    old, item.after = item.after, clean
    cycle = _find_cycle(todo)
    if cycle:
        item.after = old
        raise StoreError(f"after would close a cycle: {' → '.join(cycle)} (F19)", 3)


def _next_number(case: Path, todo: grammar.Todo, phase: grammar.Phase) -> int:
    """The next free number in a phase: above every item present, every `after` reference and every
    number the journal already speaks of — a number someone still refers to is never reused (F19,
    the Codex finding: a moved item freed its number and `after` would have pointed at a stranger)."""
    used = {it.m for it in phase.items}
    for it in _all_items(todo):
        for r in it.after:
            m = re.fullmatch(rf"{phase.n}\.(\d+)", r)
            if m:
                used.add(int(m.group(1)))
    try:
        journal = grammar.parse_journal(store.read(case, "JOURNAL.md"))
    except StoreError:
        journal = None
    if journal is not None:
        # a sum, a version, a share, a time or a measure is not an item: `$1.27`, `v1.2`, `1.5%`, `16.09`, `16.639s` (the
        # polygon, 2026-10-07: a run's cost «$1.27» made the next item of phase 1 «1.28»; a time «сбой 16.09» in a
        # headline made the next item of phase 16 «16.10» — an item number never starts with 0 and never runs into a unit)
        pat = re.compile(rf"(?<![\w.$€£₽]){phase.n}\.(?!0)(\d+)(?![0-9A-Za-z.%])")  # «2.5проверен» is 2.5 (Codex)
        for e in journal.entries:
            for ev in e.events:
                for m in pat.finditer(ev.text):
                    used.add(int(m.group(1)))
    return max(used, default=0) + 1


def _done_in_closed(case: Path, todo: grammar.Todo, refs) -> Dict[str, grammar.Item]:
    """The items among `refs` that ended done in a closed phase, read back from its file — only the phases the refs name.
    A close folds the phase's items out of TODO; the item stays done (feedback 2026-10-12: a done, accepted 1.3 read
    «gone (cancelled or dropped)» to 2.81, moved out of phase 1 before the close — in Order, the thread, show, done and
    `todo after`). Cancelled or never there: not in the map, gone as before."""
    want = {r for r in refs if re.fullmatch(grammar.ITEM_REF, r)}
    named = {int(r.split(".")[0]) for r in want}
    found: Dict[str, grammar.Item] = {}
    for p in todo.phases:
        if p.done and p.n in named:
            found.update({f"{it.ref}": it for it in grammar.flat(_closed_phase_items(case, p)) if it.done and f"{it.ref}" in want})
    return found


def _blocking(case: Path, todo: grammar.Todo) -> Dict[str, List[Tuple[str, str]]]:
    """item key → [(ref, 'open' | 'case open' | 'gone')] for open items with unsatisfied `after`; an item that ended
    done in a closed phase satisfies the edge."""
    items = {f"{it.ref}": it for it in _all_items(todo)}
    kids = {k.name: order.child_status(k)[0] for k in order.child_cases(case, _is_project(case))}
    ended = _done_in_closed(case, todo, {r for it in _all_items(todo) if not it.done for r in it.after if r not in items})
    out: Dict[str, List[Tuple[str, str]]] = {}
    for it in _all_items(todo):
        if it.done or not it.after:
            continue
        blockers = []
        for r in it.after:
            if r in items:
                if not items[r].done:
                    blockers.append((r, "open"))
            elif r in kids:
                if kids[r] != "closed":
                    blockers.append((r, "case open"))
            elif r not in ended:
                blockers.append((r, "gone"))
        if blockers:
            out[f"{it.ref}"] = blockers
    return out


def _unblocked_line(case: Path, todo: grammar.Todo) -> Optional[str]:
    """Printed on entry only when the case declares dependencies: open items whose blockers are all
    done, ordered by due date then position — candidates, not the owner's `next:` (Codex: ready ≠
    what should happen next; never persisted into README)."""
    if not any(it.after for it in _all_items(todo)):
        return None
    blocking = _blocking(case, todo)
    open_items = [it for p in todo.phases if not p.done for it in p.items if not it.done and not it.held]
    ready = sorted((it for it in open_items if f"{it.ref}" not in blocking), key=lambda it: (it.due or "9999-99-99", it.n, it.m))
    blocked = [(it, blocking[f"{it.ref}"]) for it in open_items if f"{it.ref}" in blocking]
    shown = ", ".join(f"{it.ref} «{order._short(it.text, 40)}»" for it in ready[:6]) + (f" … +{len(ready) - 6}" if len(ready) > 6 else "")
    parts = [f"unblocked: {shown or 'none'}"]
    if blocked:
        parts.append("blocked: " + ", ".join(f"{it.ref} (after {', '.join(r for r, _ in bl)})" for it, bl in blocked[:6])
                     + (f" … +{len(blocked) - 6}" if len(blocked) > 6 else ""))
    return " · ".join(parts)


def _gone_lines(case: Path, todo: grammar.Todo) -> List[str]:
    """Order: an item waiting for something that no longer exists (cancelled or dropped) has two exits."""
    out = []
    for key, blockers in _blocking(case, todo).items():
        gone = [r for r, st in blockers if st == "gone"]
        if gone:
            out.append(f"{key} is after {', '.join(gone)}, which is gone (cancelled or dropped) → el todo after {key} <refs|none> · or el todo cancel {key} \"why\"")
    return out


def _closed_words(readme_body: str) -> str:
    """A closed case's outcome as `done` recorded it: the `closed:` line without its date and el's acceptance tail."""
    parsed = grammar.parse_readme(readme_body)  # State only: a Context line «closed: …» is the agent's text (Codex, 2026-10-05)
    line = next((ln for ln in parsed.sections.get("State", []) if ln.startswith("- closed: ")), "") if not parsed.errors else ""
    if not line:
        return ""
    text = grammar.CLOSED_TALLY_RE.sub("", line[len("- closed: "):]).strip()
    return re.sub(r"^\d{4}-\d{2}-\d{2} · ", "", text)


def _closed_wait_lines(case: Path, todo: grammar.Todo) -> List[str]:
    """Order (L7): a phase waits for a nested case that is closed — the child's close was cut between its own record and
    this one (a killed process), so its outcome never landed here and the phase cannot close. The repair is the same
    door: `done` in the closed child delivers what it recorded, nothing in the child is written twice."""
    out = []
    children = {k.name: k for k in order.child_cases(case, _is_project(case))}
    for p in todo.phases:
        for name in ([] if p.done else p.waits):
            child = children.get(name)
            if child is None or order.child_status(child)[0] != "closed":
                continue
            words = _closed_words(store.read(child, "README.md"))
            path = child.relative_to(store.find_root(case)).as_posix()  # a path: one name may live under two parents
            out.append(f"phase {p.n} waits for {name}, and {name} is closed — its close never reached this case (cut off "
                       f"midway?) → el --case {path} done {_sh(words)} delivers its outcome here")
    return out


def todo_after(case: Path, ref: str, refs: str) -> Outcome:
    """Set (or clear with `none`) what item N.M waits for: `el todo after 2.5 "2.3, 1.7, case-name"`."""
    out = Outcome()
    todo = _todo(case, out)
    phase, item = _find_item(todo, ref, case)
    if refs.strip().lower() in ("", "none", "-", "clear"):
        item.after = []
        out.absorb(_write_todo(case, todo))
        out.say(f"after cleared: {ref} waits for nothing")
        return out
    _set_after(case, todo, item, [x.strip() for x in refs.split(",") if x.strip()])
    out.absorb(_write_todo(case, todo))
    out.say(f"after: {ref} waits for {', '.join(item.after)} → TODO.md")
    later = [r for r in item.after if phase.n and re.fullmatch(r"\d+\.\d+(?:\.\d+)?", r)
             and _runs_later(case, todo, phase, int(r.split(".")[0]))]
    if later:  # the owner's word, 2026-11-09: a check that comes later is an item of its phase, not a wait of this one
        q = int(later[0].split(".")[0])
        out.say(f"{later[0]} is in phase {q}, which has not run — {ref} cannot end before it, and phase {phase.n} cannot close "
                f"over it. The inspector rule: a check that comes later is an item of the phase where it happens — "
                f"el todo move {ref} {q} (its after stays), then phase {phase.n} closes on what it proved (el help phases)")
    return out


def _valid_date(due: str) -> str:
    if not grammar.DATE_RE.fullmatch(due):
        raise StoreError(f"`due:` must be YYYY-MM-DD, got `{due}` — e.g. `— due: 2026-09-13`", 2)
    try:
        dt.date.fromisoformat(due)
    except ValueError:
        raise StoreError(f"`{due}` is not a calendar date", 2)
    return due


@contextlib.contextmanager
def _nothing_added(what: str):
    """A pocket refused at `todo add` refuses the item with it — and says so first (the polygon, 2026-10-10: forty adds
    refused on a 164-char note; the agent's recipe recorded «todo add silently creates no items»: the first line named
    the note, not the item that was not added)."""
    try:
        yield
    except StoreError as e:
        raise StoreError(f"nothing added — the item {what} is refused with its pocket: {e}", e.code, recovery=e.recovery) from None


def _pocket_text(label: str, text: str, ref: str) -> str:
    """A pocket line (F22) at the write door: one line, non-empty, within the pointer limit."""
    text = " ".join(text.split())
    if not text:
        raise StoreError(f"{label} needs a text: el todo {label} {ref} \"…\"", 2)
    if grammar.visible_len(text) > grammar.POCKET_CHARS:
        raise StoreError(f"{_too_long(label + ':', text, grammar.POCKET_CHARS, 'F22')}\n"
                         f"{_cut_loss(text, grammar.POCKET_CHARS)}\n{POCKET_HINT}", 3)
    return text


# each hint is the last line of its refusal — the door a `tail -1` reader meets — so it carries the limit it asks for (a live
# wall report, 2026-10-27: «the refusal did not name the rule»; it did, on the first line, and the agent read the last one)
REPHRASE_HINT = (f"  {grammar.TODO_ITEM_CHARS} visible chars or fewer — rephrase, do not truncate: verb first, the path or flag stays, the filler goes — "
                 "«Trigger /v3/x, confirm FLAG=false in pod logs» is one action with its checkable outcome; "
                 "an opaque id (a hash, a generated entity id) is a trace, not words — name the thing, the id goes to a note")
POCKET_HINT = (f"  {grammar.POCKET_CHARS} visible chars or fewer — rephrase, do not truncate: a pocket is one line that points at the context — the context itself goes to a "
               "file in the case, linked by a short name [trace](docs/trace.json); an opaque id (a hash, a generated entity "
               "id) is a trace, not words — it lives in that file, or in a ref: proof at done")
INTENT_HINT = (f"  {grammar.TODO_ITEM_CHARS} visible chars or fewer — rephrase, do not truncate: the outcome first, the filler goes; the story goes into a phase note and the "
               "phase file once it opens")


def _item_context(it: grammar.Item) -> str:
    return " ".join([it.text, it.why, *it.notes, it.expect])


def _expect_text(text: str, ref: str) -> str:
    """`expect:` at the write door (F22): a pocket line whose bracketed placeholders name proofs from the
    closed list — `[file: docs/x.md] [run: k6 → p95] [owner]`; a fifth word in brackets is refused with the
    four, like a fifth kind at `done`."""
    text = _pocket_text("expect", text, ref)
    bad = grammar.unknown_slot(text) or next((m.group(1) for m in grammar.EXPECT_DOOR_SLOT_RE.finditer(text)
                                              if m.group(1) not in grammar.EVIDENCE_KINDS), None)
    if bad is not None:
        if f"[{bad}]" in text and grammar.unknown_slot(text) is None:  # a bracketed word, no colon: text everywhere but here
            raise StoreError(f"`[{bad}]` in expect reads as a proof slot to every el before 1.89.0 (F22), and a TODO it cannot "
                             f"read refuses their writes — keep brackets out of expect: the path or word into a note: el todo "
                             f"note {ref} \"…\" · expect keeps the promise: [file: what] · [ref: what] · [run: what] · [owner]", 2)
        raise StoreError(_slot_refusal(bad, "expect", ref), 2)
    return text


def _slot_key(kind: str, what: str) -> Tuple[str, str]:
    return kind, " ".join(what.lower().split())


def _goal_coverage(phase: grammar.Phase, goal: str) -> List[Tuple[Tuple[str, str], str, str]]:
    """Each proof the phase promised in its `goal:` (F12), against the items (feedback 2026-09-16: a phase closed
    on a baseline — HTTP 200 with benefits — while its goal was a discount applied; `check` said 0 violations
    because four criteria of one kind were satisfied by one run). A promise with words is covered by an ITEM
    whose `expect:` carries the same slot — the phase's statement decomposes into its items' statements — and
    is proved when that item's own proof for that slot arrived (L5: one run no longer proves the item's two run
    slots, so it no longer proves two of the goal's). A bare kind (`[owner]`) is proved by a done proof of that kind
    the named promises did not use. A fork `[a] | [b]` (2026-10-09) is allocated after the promises that stand alone and
    takes ONE side: the first side with a free proof wins, the others reserve nothing (Codex, 2026-10-09: an unused side
    took the proof an independent promise needed); a bare side names its carriers and the item whose proof it took.
    Returns [(slot, status, ref)]: status ∈ proved · promised (item open) · uncovered."""
    ms = list(grammar.EXPECT_SLOT_RE.finditer(goal))
    slots = [(m.group(1), (m.group(2) or "").strip()) for m in ms]
    forks = [g for g in grammar.fork_groups(goal, ms) if len(g) > 1]
    in_fork = {i for g in forks for i in g}
    status: Dict[int, Tuple[str, str]] = {}
    nodes = grammar.flat(phase.items)  # F25: a sub-item carries a criterion like an item — the beacon may sit one level down
    pairs = {it.ref: _gate_pairs(grammar.expected_kinds(it.expect), it.evidence if it.done else []) for it in nodes}
    # a proof is a thing — (item, kind, its n-th proof of that kind) — so a bare promise and a named one never count one twice
    proofs: Dict[str, List[Tuple[str, str, int]]] = {}
    for it in nodes:
        n_of: Dict[str, int] = {}
        for k, _ in (it.evidence if it.done else []):
            proofs.setdefault(k, []).append((f"{it.ref}", k, n_of.get(k, 0)))
            n_of[k] = n_of.get(k, 0) + 1
    pair_of: Dict[Tuple[str, int], Tuple[str, str, int]] = {}  # an expect slot of an item → the proof _pair_slots gave it
    for it in nodes:
        n_of = {}
        for j, (k, _, pr) in enumerate(pairs[it.ref]):
            if pr is not None:
                pair_of[(it.ref, j)] = (f"{it.ref}", k, n_of.get(k, 0))
                n_of[k] = n_of.get(k, 0) + 1
    used = set()  # one proof serves one goal slot — `[run: tests] [run: tests]` needs two (Codex, 2026-10-05)

    def carriers(key):
        return [it for it in nodes if key in {_slot_key(k, w) for k, w in grammar.expected_kinds(it.expect)}]

    def held(key) -> Tuple[str, str]:  # who works towards it, without taking a proof
        its = carriers(key)
        return ("promised", ", ".join(f"{it.ref}" for it in its)) if its else ("uncovered", "")

    def take(i) -> Tuple[str, str]:
        key = _slot_key(*slots[i])
        free = next(((it, j) for it in carriers(key) for j, (k, w, pr) in enumerate(pairs[it.ref])
                     if _slot_key(k, w) == key and pr is not None and pair_of[(it.ref, j)] not in used), None)
        if free:
            used.add(pair_of[(free[0].ref, free[1])])
            return "proved", f"{free[0].ref}"
        return held(key)

    def bare(kind: str) -> str:  # any proof of the kind no promise took yet — the item it came from
        pid = next((p for p in proofs.get(kind, []) if p not in used), None)
        if pid is None:
            return ""
        used.add(pid)
        return pid[0]

    for i, (kind, what) in enumerate(slots):  # the promises that stand alone, named first, in their order — as before forks
        if what and i not in in_fork:
            status[i] = take(i)
    for i, (kind, what) in enumerate(slots):  # a bare kind (L5) by a proof the named ones left
        if not what and i not in in_fork:
            status[i] = ("proved", "") if bare(kind) else ("uncovered", "")
    for g in forks:  # each fork whole, in order, after every promise that stands alone: ONE side takes a proof
        won = False
        for i in [i for i in g if slots[i][1]] + [i for i in g if not slots[i][1]]:
            kind, what = slots[i]
            if won:
                status[i] = held(_slot_key(kind, what))
            elif what:
                status[i] = take(i)
            else:
                by = bare(kind)
                status[i] = ("proved", by) if by else held((kind, ""))
            won = won or status[i][0] == "proved"
    return [((kind, what), *status[i]) for i, (kind, what) in enumerate(slots)]


def _slot(kind: str, what: str) -> str:
    return f"[{kind}: {what}]" if what else f"[{kind}]"


def _near_item_slots(phase: grammar.Phase, goal: str, kind: str, what: str) -> List[Tuple[grammar.Item, str, str]]:
    """Items of the phase whose `expect:` carries a slot of the same kind in other words, sharing a word with the goal's
    (feedback 2026-10-08: the goal promised [file: photo], the item expected [file: photo of the parcel in hand], and el said «0
    have an item» — the agent learned «the same words» from el help). Most shared words first: (item, its slot, its expect
    with the goal's slot in that place — "" when that line would not pass the expect door)."""
    goal_keys = {_slot_key(k, w) for k, w in grammar.expected_kinds(goal)}
    words = set(re.findall(r"\w+", what.casefold()))
    found = []
    for it in grammar.flat(phase.items):
        if it.cancelled or not it.expect:
            continue
        for m in grammar.EXPECT_SLOT_RE.finditer(it.expect):
            k, w = m.group(1), (m.group(2) or "").strip()
            shared = len(words & set(re.findall(r"\w+", w.casefold())))
            if k != kind or not w or not shared or _slot_key(k, w) in goal_keys:
                continue
            fixed = it.expect[:m.start()] + _slot(kind, what) + it.expect[m.end():]
            found.append((shared, it, _slot(k, w), fixed if grammar.visible_len(fixed) <= grammar.POCKET_CHARS else ""))
    found.sort(key=lambda t: -t[0])
    return [(it, slot, fixed) for _, it, slot, fixed in found]


def _near_words(phase: grammar.Phase, goal: str, kind: str, what: str, goal_door: str = "") -> str:
    """` — 1.1 expects [file: photo of the parcel]: one promise in other words? the same words make it count: el todo expect 1.1 '…'`,
    or "" when no item says it in other words. `goal_door` — where the goal is corrected, named after «the goal in the item's
    words» (a live wall report, 2026-10-11: the close named no item, the agent found the goal line by itself)."""
    near = _near_item_slots(phase, goal, kind, what)
    if not near:
        return _file_carrier(phase, kind, what, goal_door)
    it, slot, fixed = near[0]
    goal = "the goal in the item's words" + (f": {goal_door}" if goal_door else "")
    if not fixed:
        # the door is the item's whole line or none: «… [slot] …» fitted, and run as printed it wiped the item's words and
        # its other promises (feedback 2026-12-21)
        return f" — {it.ref} expects {slot}: one promise in other words? its expect has no room for them: {goal}"
    return (f" — {it.ref} expects {slot}: one promise in other words? the same words make it count: "
            f"el todo expect {it.ref} {_sh(fixed)} · or {goal}")


PROOF_TARGET_RE = re.compile(r"\]\((" + grammar.LINK_DEST + r")\)")


def _file_carrier(phase: grammar.Phase, kind: str, what: str, goal_door: str = "") -> str:
    """` — 1.5 proves report.md by its file proof and does not promise it: …`, or "". A promise of a file is matched to a
    done item's file proof by its path — structure, not meaning (a live wall report, 2026-10-21: the close said «name the
    criterion as an item» over 1.5, done with file:report.md; the new item 1.7 was then named a duplicate of 1.5 — two
    voices, and the door printed led to the second). The path or its file name, as the promise words it."""
    want = what.strip().strip("`").removeprefix("./")
    if kind != "file" or not want:
        return ""
    for it in grammar.flat(phase.items):
        if not it.done or it.cancelled or (kind, what) in grammar.expected_kinds(it.expect):
            continue
        for k, pr in it.evidence:
            m = PROOF_TARGET_RE.search(grammar.split_fingerprint(pr)[0]) if k == "file" else None
            target = (_dest_path(m.group(1)) if m else grammar.split_fingerprint(pr)[0].split(" ")[0]).strip() if k == "file" else ""
            if target and (target == want or target.endswith("/" + want) or posixpath.basename(target) == want):
                words = f"{it.expect} {_slot(kind, what)}".strip()
                goal = "the goal in the item's words" + (f": {goal_door}" if goal_door else "")
                head = f" — {it.ref} proves {target} by its file proof and does not promise it"
                if grammar.visible_len(words) > grammar.POCKET_CHARS:  # a door is printed only when it passes as printed
                    return f"{head}, and its expect has no room for the promise: {goal}"
                return f"{head}: the promise in its expect makes it count: el todo expect {it.ref} {_sh(words)} · or {goal}"
    return ""


def _add_door(n: int, slot: str, tail: str = "") -> str:
    """`el todo add N "…" --expect '<slot>'` — only when the slot fits an item's expect as printed (Codex, 2026-10-12: a
    151-char goal slot printed an add that the expect door refused); "" otherwise, and the goal line is the door."""
    if grammar.visible_len(slot) > grammar.POCKET_CHARS:
        return ""
    return f"el todo add {n} \"…\" --expect {_q(slot)}{tail}"


def _near_fork(phase: grammar.Phase, goal: str, slots, goal_door: str = "") -> str:
    """The first side of a fork an item promises in other words — `_near_words` for that side, or "" (Codex, 2026-10-12: a fork
    whose side a done item carried in other words was not named at the close)."""
    return next((t for t in (_near_words(phase, goal, k, w, goal_door) for k, w in slots if w) if t), "")


def _fork_text(slots) -> str:
    return " | ".join(_slot(k, w) for k, w in slots)


def _goal_promises(phase: grammar.Phase, goal: str):
    """The goal's promises as written (F12): one slot, or a fork `[a] | [b]` kept by either side (the owner's word,
    2026-10-09: «A or B always has a point where it is decided — hold that point»; a live errand: «the parcel in hand or a
    claim filed», and el asked for both). [(slots, status, ref, members)]: a fork is proved by its first proved side (ref
    names that item), promised while a side has an item, uncovered when none has; members — each side as _goal_coverage
    reads it."""
    flat = _goal_coverage(phase, goal)
    found, i = [], 0
    for slots in grammar.promise_groups(goal):
        members, i = flat[i:i + len(slots)], i + len(slots)
        won = next((m for m in members if m[1] == "proved"), None)
        if won:
            found.append((slots, "proved", won[2], members))
        elif any(m[1] == "promised" for m in members):
            found.append((slots, "promised", ", ".join(m[2] for m in members if m[1] == "promised"), members))
        else:
            found.append((slots, "uncovered", "", members))
    return found


def _fork_left(phase: grammar.Phase, promise, promises=()) -> Tuple[str, List[grammar.Item]]:
    """A fork decided by one side, and the other side's items still open: the point has passed and they have not ended.
    The winner is a position, not a value (`[ref: a] | [ref: a]` holds its second item too); an item that also carries
    a promise not yet proved is not the fork's to end (Codex, 2026-10-09: the advice cancelled the only carrier of a
    mandatory run). («[a] by 1.6», [items]) — ("", []) for anything else."""
    slots, status, _, members = promise
    if len(slots) < 2 or status != "proved":
        return "", []
    w = next(i for i, m in enumerate(members) if m[1] == "proved")
    won = members[w]
    others = {_slot_key(*members[i][0]) for i in range(len(members)) if i != w}
    needed = {_slot_key(*sl) for other in promises if other is not promise and other[1] != "proved" for sl in other[0]}
    left = []
    for it in grammar.flat(phase.items):
        tree = [it] + [x for x in it.subs if not x.cancelled]  # cancelling an item sweeps its sub-items with it
        keys = {_slot_key(k, w_) for k, w_ in grammar.expected_kinds(it.expect)}
        below = {_slot_key(k, w_) for x in tree for k, w_ in grammar.expected_kinds(x.expect)}
        if (not it.done and not it.cancelled and keys & others and not below & needed
                and won[2] not in {f"{x.ref}" for x in tree}):
            left.append(it)
    return _slot(*won[0]) + (f" by {won[2]}" if won[2] else ""), left


def _fork_point(n: int, promise, won: str, left: List[grammar.Item]) -> str:
    """The moment of a fork, said where it is read: decided, and what of the other side is still open."""
    return (f"phase {n}: the fork {_fork_text(promise[0])} is decided — {won}; the other side's {', '.join(it.ref for it in left)} "
            f"still open: the point has passed → el todo cancel {left[0].ref} \"why it is no longer needed\" · or finish it, "
            f"if both are wanted after all")


def _real_phase(todo: grammar.Todo, phase: Optional[grammar.Phase]) -> bool:
    """A phase of the plan, not the general list's phase-shaped view — a real phase 0 is one (Codex, 2026-10-09)."""
    return phase is not None and any(p is phase for p in todo.phases)


def _q(text: str) -> str:
    """An argument as printed in a command: in double quotes when the shell keeps it whole there, else single-quoted."""
    return f'"{text}"' if not re.search(r'["$`\\!]', text) else _sh(text)


def _fork_lines(case: Path, todo: grammar.Todo) -> List[str]:
    """Order: a fork of a running phase decided by one side while the other side's items are still open."""
    lines = []
    for p in todo.phases:
        if p.done or not _phase_file(case, p.n, p.name).exists():
            continue
        promises = _goal_promises(p, _phase_goal(case, p))
        for promise in promises:
            won, left = _fork_left(p, promise, promises)
            if left:
                lines.append(_fork_point(p.n, promise, won, left))
    return lines


OR_WORDS_RE = re.compile(r"(?i)(?:^|[\s,(])(?:или|либо|or)(?=[\s,)]|$)")


def _say_fork_word(text: str, out: "Outcome", context: bool = False) -> None:
    word = _fork_word_hint(text, context) if text else ""
    if word:
        out.say(f"fork? {word}")


def _fork_word_hint(text: str, context: bool = False) -> str:
    """Two promises joined by «or» in words are two promises to el — said at the moment the goal is written (the live
    errand, 2026-10-08: «[file: photo] or a claim [ref: number]», and the close asked for both). In Context only what el
    reads as a promise: not a rule line, not a slot quoted in a code span or a link's name (Codex, 2026-10-09)."""
    if context and text.strip().lstrip("- ").startswith("rule:"):
        return ""
    ms = _promise_slots(text, grammar.EXPECT_SLOT_RE) if context else list(grammar.EXPECT_SLOT_RE.finditer(text))
    for a, b in zip(ms, ms[1:]):
        gap = text[a.end():b.start()]
        if ";" not in gap and "|" not in gap and OR_WORDS_RE.search(gap):
            return (f"{a.group(0)} … or … {b.group(0)}: el holds both as promises — if either one is enough, write them side "
                    f"by side as a fork, {a.group(0)} | {b.group(0)} (the words go before): either side proves it, and when one "
                    f"is proved el names the other side's items to end — el help phases")
    for m in ms:
        if OR_WORDS_RE.search(m.group(2) or ""):
            return (f"{m.group(0)} says «or» inside one proof — two things? a fork of two proofs: [{m.group(1)}: …] | [kind: …] "
                    f"— el help phases")
    return ""


def _cancelled(p: grammar.Phase) -> bool:
    """A phase ended by `phase cancel` — its line says «снято: <why>»; a result that merely begins with the word is not one."""
    return p.done and (p.summary or "").startswith("снято: ")


def _sh(text: str) -> str:
    """A value as the shell gets it back intact: single quotes, a `'` inside kept as typed."""
    return "'" + text.replace("'", "'\\''") + "'"


def _context_text(text: str) -> str:
    """A Context line at the write door (L6): free text, but a `[word: …]` in it is a promise and names a kind from the closed
    list — `[test: …]` or `[RUN: …]` would read as a promise el never counts. Links, code spans and a bracketed word without
    a colon (`[docs](…)`, `Status [ready]`) are text (Codex, 2026-10-05: the goal door refused them)."""
    text = " ".join(text.split())
    bad = grammar.unknown_slot(text)
    if bad is not None:
        raise StoreError(_slot_refusal(bad, "Context"), 2)
    return text


def _into_missing_phase(todo: grammar.Todo, to: str, ref: str) -> str:
    """A move into a phase that is not there names the whole way at once (feedback 2026-10-05: three refusals, one rule each);
    a closed phase takes nothing, and its number is taken — the way goes through the next free one (Codex, 2026-10-05)."""
    dest = todo.phase(int(to))
    n = max((p.n for p in todo.phases), default=0) + 1 if dest is not None else int(to)
    head = (f"phase {to} is closed — it takes no more work; into an open or planned phase, or a new one, the way in one go:"
            if dest is not None else f"phase {to} is not planned — the way in one go:")
    return (f"{head} el phase plan {n} '<English, 1–3 words>' --goal '<what it delivers, any language>' → el todo move {ref} {n} "
            f"→ el phase open {n} before the work on it")


def _could_open(case: Path, todo: grammar.Todo, phase: grammar.Phase) -> bool:
    """A planned phase (no file yet, not ended) whose previous phase has ended — `el phase open` would let it in now. The one
    test for both doors: `done` refuses work there and `phase close` refuses to close it from the plan; a planned phase
    behind a phase still running is out of turn, and its finished work closes from the plan (the owner's exit, 2026-09-14)."""
    if phase.done or _phase_file(case, phase.n, phase.name).exists():
        return False
    return not _open_blockers(case, todo, phase.n)


def _goal_line_index(lines: List[str]) -> Optional[int]:
    """Where the case goal sits in Context: the first line that is not blank and not a case rule (what `_context_goal` reads)."""
    return next((i for i, ln in enumerate(lines) if ln.strip() and not ln.strip().startswith("- rule:")), None)


CODE_SPAN_RE = grammar.CODE_SPAN_RE  # one reader of promises lives in grammar: every door that holds one reads it so
REF_LINK_RE = grammar.REF_LINK_RE
_promise_slots = grammar.promise_slots


def _case_promises(readme_body: str) -> List[Tuple[Tuple[str, str], str]]:
    """The proofs the case promised in its Context (L6) — `[run: …] [file: …] [ref: …] [owner]` in the owner's goal or in
    any Context line but a case rule: [((kind, what), where)], `where` is how `el readme edit context` names the line —
    `goal`, a bullet's position, or "" for a plain line only a whole rewrite reaches."""
    parsed = grammar.parse_readme(readme_body)
    if parsed.errors:
        return []
    lines = parsed.sections.get("Context", [])
    gi = _goal_line_index(lines)
    bullets = [i for i, ln in enumerate(lines) if ln.startswith("- ")]
    out = []
    for i, ln in enumerate(lines):
        if ln.strip().startswith("- rule:"):
            continue
        where = "goal" if i == gi else (str(bullets.index(i) + 1) if i in bullets else "")
        out += [((m.group(1), (m.group(2) or "").strip()), where) for m in _promise_slots(ln, grammar.EXPECT_SLOT_RE)]
    return out


def _case_forks(readme_body: str) -> List[List[int]]:
    """Indices into _case_promises grouped into promises: a fork `[a] | [b]` on one Context line is one promise, kept by
    either side — the same form as a phase goal's, one size up (the owner's word, 2026-10-09)."""
    parsed = grammar.parse_readme(readme_body)
    if parsed.errors:
        return []
    groups: List[List[int]] = []
    base = 0
    for ln in parsed.sections.get("Context", []):
        if ln.strip().startswith("- rule:"):
            continue
        ms = _promise_slots(ln, grammar.EXPECT_SLOT_RE)
        groups += [[base + i for i in g] for g in grammar.fork_groups(ln, ms)]
        base += len(ms)
    return groups


def _case_promise_groups(case: Path, todo: grammar.Todo, readme_body: str):
    """[(members, status)] — members are _case_coverage rows; a fork is proved by either side, promised while a phase
    carries a side, uncovered when none does."""
    cov = _case_coverage(case, todo, readme_body)
    found = []
    for g in _case_forks(readme_body):
        members = [cov[i] for i in g if i < len(cov)]
        if not members:
            continue
        sts = {m[2] for m in members}
        found.append((members, "proved" if "proved" in sts else "promised" if "promised" in sts else "uncovered"))
    return found


def _case_coverage(case: Path, todo: grammar.Todo, readme_body: str):
    """Each proof the case promised (L6) against its phases — the phase-level check (F12) one size up, the owner's word
    2026-10-05 («the expectation lives at every size of the node» was taught and checked by nothing): a promise with words
    is covered by a PHASE whose goal carries the same slot, and proved when that slot is proved inside the phase — by its
    items, the F12 count — not by the phase being closed (a goal edited after the close, a phase from before F12); a bare
    kind (`[owner]`) is proved by a done proof of that kind anywhere in the case. One carrier serves one promise; a
    cancelled phase carries nothing. Returns [(slot, where, status, phases)]: status ∈ proved · promised · uncovered."""
    promises = _case_promises(readme_body)
    if not promises:
        return []
    phases = [p for p in todo.phases if not _cancelled(p)]
    carriers: List[Tuple[Tuple[str, str], grammar.Phase, bool]] = []  # (key, phase, the slot proved in it)
    left: Dict[str, int] = {}
    for p in phases:
        items = _closed_phase_items(case, p) if p.done else p.items
        for it in grammar.flat(items):
            for k, _ in (it.evidence if it.done else []):
                left[k] = left.get(k, 0) + 1
        whole = grammar.Phase(p.n, p.name, p.done, p.line, p.summary, items)
        for (k, w), st, _ in _goal_coverage(whole, _phase_goal(case, p)):
            carriers.append((_slot_key(k, w), p, st == "proved"))
    results: Dict[int, tuple] = {}
    taken = set()
    forks = [g for g in _case_forks(readme_body) if len(g) > 1]
    in_fork = {i for g in forks for i in g}
    alone = [e for e in enumerate(promises) if e[0] not in in_fork]
    for idx, ((kind, what), where) in sorted(alone, key=lambda e: not e[1][0][1]):  # named first (Codex, 2026-10-05)
        key = _slot_key(kind, what)
        mine = [(i, p, ok) for i, (k, p, ok) in enumerate(carriers) if k == key and i not in taken]
        if not key[1] and not any(ok for _, _, ok in mine):  # a bare kind: any free proof of it, carried or not (Codex, 2026-10-05)
            ok = left.get(kind, 0) > 0
            if ok:
                left[kind] -= 1
            results[idx] = ((kind, what), where, "proved" if ok else "uncovered", "")
            continue
        pick = next(((i, p, ok) for i, p, ok in mine if ok), mine[0] if mine else None)
        if pick is None:
            results[idx] = ((kind, what), where, "uncovered", "")
            continue
        taken.add(pick[0])
        if pick[2]:
            left[kind] = left.get(kind, 0) - 1  # the proof under that carrier serves this promise and no other
        results[idx] = ((kind, what), where, "proved" if pick[2] else "promised", str(pick[1].n))
    for g in forks:  # a fork, after the promises that stand alone: ONE side takes a proved carrier, the rest reserve nothing
        win = next(((idx, i, p) for idx in sorted(g, key=lambda x: not promises[x][0][1])
                    for i, (k, p, ok) in enumerate(carriers)
                    if ok and i not in taken and k == _slot_key(*promises[idx][0])
                    and left.get(promises[idx][0][0], 0) > 0), None)  # a proof a bare promise already counted is spent (Codex, 2026-10-09)
        if win:
            taken.add(win[1])
            left[promises[win[0]][0][0]] = left.get(promises[win[0]][0][0], 0) - 1
        bare = None
        if not win:  # a bare side: any free proof of its kind (as a bare promise that stands alone)
            bare = next((idx for idx in g if not promises[idx][0][1] and left.get(promises[idx][0][0], 0) > 0), None)
            if bare is not None:
                left[promises[bare][0][0]] -= 1
        for idx in g:
            (kind, what), where = promises[idx]
            if win and idx == win[0]:
                results[idx] = ((kind, what), where, "proved", str(win[2].n))
            elif idx == bare:
                results[idx] = ((kind, what), where, "proved", "")
            else:
                held = next((p for i, (k, p, _) in enumerate(carriers) if i not in taken and k == _slot_key(kind, what)), None)
                results[idx] = ((kind, what), where, "promised" if held else "uncovered", str(held.n) if held else "")
    return [results[i] for i in range(len(promises))]


def _near_promises(case: Path, todo: grammar.Todo, kind: str, what: str) -> str:
    """The slots of the same kind the phases did promise — the same promise in other words is the common case (a live case:
    «deploy green after each phase push» above, «deploy green» in every phase): shown side by side, the reader decides."""
    key = _slot_key(kind, what)
    seen = []
    for p in todo.phases:
        if _cancelled(p):
            continue
        for k, w in grammar.expected_kinds(_phase_goal(case, p)):
            if k == kind and _slot_key(k, w) != key and _slot(k, w) not in seen:
                seen.append(_slot(k, w))
    return " ".join(seen[:3])


def _promise_fix(where: str) -> str:
    if where:
        return f"el readme edit context {where} '…'"
    return "the line is plain text — rewrite README with it corrected: el readme --file <your edited copy>"


def _carry_command(n: int, slot: str) -> str:
    """The command that names a phase carrying a case promise — runnable as printed (Codex, 2026-10-05): shell-quoted, and a
    plan only while «… [slot]» fits a plan line; a longer slot goes in when the phase opens (its goal lives in its file)."""
    goal = f"… {slot}"
    if grammar.visible_len(goal) <= grammar.TODO_ITEM_CHARS:
        return f"el phase plan {n} 'Name' --goal {_sh(goal)}"
    return f"el phase open {n} 'Name' --goal {_sh(goal)} (longer than a plan line: it goes in at the opening)"


def _case_promise_lines(case: Path, todo: grammar.Todo, readme_body: str) -> List[str]:
    """Order (L6): a proof the case promised that no phase promises — the goal nobody works towards, shown while the case is
    open; `el done` refuses over it. The fix is a phase that carries the slot, or the promise corrected in the owner's words."""
    if grammar.is_closed(readme_body):
        return []
    lines = []
    free = max((p.n for p in todo.phases), default=0) + 1
    for members, status in _case_promise_groups(case, todo, readme_body):
        if status != "uncovered":
            continue
        if len(members) > 1:  # a fork: a phase that proves either side
            fork = _fork_text([m[0] for m in members])
            lines.append(f"the case promises the fork {fork} and no phase promises either side — name the phase that proves "
                         f"one, {_carry_command(free, fork)} · or correct the promise: {_promise_fix(members[0][1])}")
            continue
        (kind, what), where, _, _ = members[0]
        near = _near_promises(case, todo, kind, what)
        lines.append(f"the case promises {_slot(kind, what)} and no phase promises it — the goal nobody works towards: name the "
                     f"phase that proves it, {_carry_command(free, _slot(kind, what))} · or correct the promise: {_promise_fix(where)}"
                     + (f" (phases promise {near} — the same in other words? say it in theirs)" if near else ""))
    return lines


def _case_promise_hint(case: Path, todo: grammar.Todo, n: int, out: Outcome) -> None:
    """At the moment a phase gets its goal: the case's promises no phase carries yet, ready to copy — copied, the words match
    (L6: the case and its phases said the same thing in different words, and a word-for-word check could not see it)."""
    phase = todo.phase(n)
    carried = {_slot_key(k, w) for k, w in grammar.expected_kinds(_phase_goal(case, phase))} if phase else set()
    left = [_fork_text([m[0] for m in members]) for members, st in _case_promise_groups(case, todo, _readme_text(case))
            if st == "uncovered" and not any(_slot_key(*m[0]) in carried for m in members)]
    if left:
        out.say(f"the case promises {' '.join(left)} and no phase carries it yet — is it this one? copy the slot into its goal, "
                f"in the same words: the case closes when each of its promises is proved inside a phase")


def _phase_goal(case: Path, phase: grammar.Phase) -> str:
    """The goal of a phase where it lives: the phase file once open, the TODO intent while planned."""
    pf = _phase_file(case, phase.n, phase.name)
    if pf.exists():
        parsed = grammar.parse_phase_file(pf.read_text(encoding="utf-8"))
        if not parsed.errors:
            return parsed.goal
    return phase.summary or ""


def _running_phases(case: Path, todo: grammar.Todo) -> List[grammar.Phase]:
    """The phases in flight: open, with a phase file. The owner's word, 2026-09-17: a legacy case and its closed
    phases stay as they are — history is read, never nagged — but the phase you WORK in is not history: it is the
    write door itself, and it is held to the current form (goal with its promise, expect on every item, a kind on
    every tick). Nothing here touches closed phases."""
    return [p for p in todo.phases if not p.done and _phase_file(case, p.n, p.name).exists()]


def _untyped_running(case: Path, todo: grammar.Todo) -> List[Tuple[str, grammar.Item]]:
    return [(f"{it.ref}", it) for p in _running_phases(case, todo) for it in grammar.flat(p.items) if it.done and not it.evidence]


def _running_order_lines(case: Path, todo: grammar.Todo) -> List[str]:
    """Order for the phase in flight (the strict form applies where the work is): a goal that promises nothing,
    ticks without a kind. Closed phases are never listed here."""
    lines = []
    for p in _running_phases(case, todo):
        goal = _phase_goal(case, p)
        ended = all(it.done for it in p.items)  # a promise written after the work is not a promise: the line asked for one, and
        # the close then refused the [owner] added on its advice (a live report, 2026-11-06) — an ended phase is closed by
        # its items' proofs; what it owes is said by the «every item ended» line
        if p.items and goal and not ended and not grammar.expected_kinds(goal):  # work has started under a goal promising nothing
            lines.append(f"phase {p.n} {p.name} (running): its goal promises no proof — what must be true when it closes? add "
                         f"[run: …] [file: …] [owner] to the goal line in phases/{_phase_file(case, p.n, p.name).name} (el help phases)")
    untyped = _untyped_running(case, todo)
    if untyped:
        shown = ", ".join(r for r, _ in untyped[:4]) + (f" … +{len(untyped) - 4}" if len(untyped) > 4 else "")
        lines.append(f"{len(untyped)} tick(s) without a kind of evidence in the running phase — {shown} → el todo done N.M <kind> "
                     f"attaches it — words kept, no journal event (F20: the running phase holds the current form; closed phases stay as they are)")
    lines += [line for _, line in _changed_group_lines(case, _changed_proofs(case, todo),  # L8: done against other bytes
                                                       lambda c: _changed_line(*c, case=case))]
    lines += [line for _, line in _not_a_file_lines(case, todo)]
    return lines


def _expect_gap_lines(case: Path, todo: grammar.Todo) -> List[str]:
    """F22 (the owner's word, 2026-09-17): every item of a RUNNING phase says what work is expected and how it will
    be proved. Content, so shown: one line per phase, until every open item carries `expect:`."""
    lines = []
    for p in todo.phases:
        if p.done or not _phase_file(case, p.n, p.name).exists():
            continue
        gaps = [f"{it.ref}" for it in grammar.flat(p.items) if not it.done and not it.expect]
        if gaps:
            shown = ", ".join(gaps[:4]) + (f" … +{len(gaps) - 4}" if len(gaps) > 4 else "")
            lines.append(f"phase {p.n} {p.name}: {len(gaps)} open item(s) without expect: — {shown} → "
                         f"el todo expect N.M \"what work is expected [run: …] [file: …] [owner]\" (every item of a running phase says it, F22)")
    return lines


def _refuted_lines(todo: grammar.Todo) -> List[str]:
    """The fact chain (the owner's word, 2026-09-17): a done item resting (`after`) on an item that is open again
    or cancelled stands on a refuted fact — under question, never reopened by el: three exits."""
    by_ref = {f"{it.ref}": it for it in _all_items(todo)}
    lines = []
    for it in _all_items(todo):
        if not it.done or not it.after:
            continue
        shaky = [r for r in it.after if r in by_ref and not by_ref[r].done]
        if shaky:
            ref = f"{it.ref}"
            lines.append(f"{ref} «{order._short(it.fact or it.result or it.text, 50)}» rests on {', '.join(shaky)}, open again — a fact on a "
                         f"refuted one is under question: finish {shaky[0]} · or el todo reopen {ref} \"…\" · or el todo after {ref} <refs|none>")
    return lines


def _promise_lines(case: Path, todo: grammar.Todo) -> List[str]:
    """Order (F12): a proof the open phase promised in its goal that no item promises — the acceptance criterion
    nobody is working towards. Shown while the phase runs; the close refuses over it."""
    lines = []
    for p in todo.phases:
        if p.done or not _phase_file(case, p.n, p.name).exists():
            continue
        for slots, status, ref, _ in _goal_promises(p, _phase_goal(case, p)):
            if status == "uncovered" and len(slots) > 1 and any(w for _, w in slots):
                pf_fork = _phase_file(case, p.n, p.name)
                near = _near_fork(p, _phase_goal(case, p), slots, f"the goal line in phases/{pf_fork.name}")
                if near:
                    lines.append(f"phase {p.n} {p.name} promises the fork {_fork_text(slots)} and no item promises either side "
                                 f"in these words{near}")
                    continue
                adds = [d for d in (_add_door(p.n, _slot(*sl)) for sl in slots[:2]) if d]  # only doors that pass (Codex)
                lines.append(f"phase {p.n} {p.name} promises the fork {_fork_text(slots)} and no item promises either side — "
                             + (f"name each branch as an item: {' · '.join(adds)}; when one is proved, the other ends with its "
                                f"reason · or " if adds else f"no side fits an item's expect (≤ {grammar.POCKET_CHARS} chars) — ")
                             + f"correct the goal line in phases/{_phase_file(case, p.n, p.name).name}")
                continue
            (kind, what) = slots[0]
            if status == "uncovered" and what and len(slots) == 1:
                pf_near = _phase_file(case, p.n, p.name)
                near = _near_words(p, _phase_goal(case, p), kind, what,
                                   goal_door=f"the goal line in phases/{pf_near.name}" if pf_near.exists() else "")
                if near:  # the item is there, in other words: the fix is one command, not a new item (feedback 2026-10-08)
                    lines.append(f"phase {p.n} {p.name} promises {_slot(kind, what)} and no item promises it in these words{near}")
                    continue
                # the criterion is the beacon at the end; the way to it grows before it (feedback 2026-09-30: read as
                # «decompose everything now», while the steps to the probe were still to be found)
                add = _add_door(p.n, _slot(kind, what))  # printed only when it passes the expect door (Codex, 2026-10-12)
                lines.append(f"phase {p.n} {p.name} promises {_slot(kind, what)} and no item promises it — the criterion nobody works towards: "
                             + (f"name it as the phase's last item now, {add}; the steps to it come as you find them, before it: "
                                f"el todo add {p.n} \"…\" --before {p.n}.K · or " if add else
                                f"longer than an item's expect holds ({grammar.visible_len(_slot(kind, what))} > {grammar.POCKET_CHARS}) — ")
                             + f"correct the goal line in phases/{_phase_file(case, p.n, p.name).name}")
    return lines


FACT_NONE = ("-", "—", "no", "none")
FACT_FROM_RESULT = "="  # `el todo fact N.M =` — the result's words, kept as the fact


def todo_fact(case: Path, ref: str, text: str) -> Outcome:
    """`el todo fact N.M "…"` — what this item is expected to establish (open) or has established (done): the
    line the fact chain is made of (the owner's word, 2026-09-17: a result is the work — «servers up, no errors»;
    a fact is what is now known and later work builds on — «in 3 DEV traces of checkout, no outbound
    pricing call» — bounded by what was observed). Not every item yields a fact: `-` says none. One per item; the journal keeps the old words."""
    out = Outcome()
    todo = _todo(case, out)
    phase, item = _find_item(todo, ref, case)
    text = " ".join(text.split())
    if text == FACT_FROM_RESULT:  # the words of the result are the fact (2026-10-08): the cheapest honest answer at done
        if not item.done or not item.result:
            raise StoreError(f"`=` takes the words of {ref}'s result as its fact — {ref} has no result yet; "
                             f"say the fact: el todo fact {ref} '…'", 4)
        text = item.result
    old = item.fact
    item.fact = "" if text in FACT_NONE or not text else _pocket_text("fact", text, ref)
    out.absorb(_write_todo(case, todo))
    state = "established" if item.done else "expected"
    if item.fact:
        out.say(f"fact {ref} ({state}): «{item.fact}»" + (f" (was: «{old}»)" if old else "") + " → TODO.md")
        if item.done:
            out.lines += log(case, "RESULT", f"{ref}: fact — {item.fact}", f"p{phase.n}").lines
            # feedback 2026-10-05 asked the anchor to stay put; kept as the owner decided 2026-09-17 — a fact is a RESULT,
            # and said here, at the moment, instead of surprising the agent on the next `check`
            out.say("State: a fact is knowledge the next step stands on — read State again: still true → el readme touch "
                    "· changed → el readme set next \"…\" (at done, --fact rides the same RESULT)")
    else:
        out.say(f"fact {ref}: none" + (f" (was: «{old}»)" if old else "") + " → TODO.md")
    return out


def _goal_text(goal: str) -> str:
    """A phase `goal:` may promise what the phase leaves behind, in the same brackets as an item's `expect:` —
    `[file: research/answer.md] [run: curl → 200]` — and the Digest holds the phase to it at close (the owner's
    word, 2026-09-16: the expectation lives at every size of the node). Unknown kinds are refused like at done."""
    goal = " ".join(goal.split())
    bad = grammar.unknown_slot(goal)
    if bad is not None:
        raise StoreError(_slot_refusal(bad, "a goal"), 2)
    return goal


def _slot_refusal(word: str, where: str, ref: str = "") -> str:
    """One voice for a promise of no kind, at every door that holds a promise (goal · expect · Context). In expect, brackets
    are never text (every el before 1.89.0 reads them as slots there): a path in brackets goes into a note."""
    low = word.lower()
    hint = f" — kinds are lowercase: [{low}: …]" if low in grammar.EVIDENCE_KINDS and low != word else ""
    text = (f"a path or a word in brackets goes into a note: el todo note {ref} \"…\"" if where == "expect" else
            f"brackets that are text — a path like `studies/[id]/page.tsx`, a word like [draft] — pass as they are; a "
            f"colon inside them reads as a promise: put that text in backticks")
    return (f"`[{word}: …]` is not a kind of proof{hint} — a promise in {where} is [file: what] · [ref: what] · "
            f"[run: what] · [owner]; {text} · a kind that is missing: el feedback \"…\" · el help evidence")


def todo_show_all(case: Path) -> Outcome:
    """A bare `el todo` shows the plan of the case in hand (the live runs of 2026-10-07: three agents and the maintainer
    typed it to read the TODO and met a usage refusal, while a bare `el readme` shows the README). The last line is the
    door to write — the line a `tail -1` reader keeps."""
    out = Outcome()
    body, _ = stamp.split(store.read(case, "TODO.md"))
    body = _drawn_todo_view(case, body)  # a phase line follows its file's goal here too, written or not (F18, 2026-11-25)
    focus = _open_focus(case)  # names stored words and no door: printed as stored (Codex: nested «» exposed an item's text)
    out.say(*([Stored(focus), ""] if focus else []), *_stored(body.rstrip("\n")), "",
            'write: el todo add N "…" · el todo done N.M <kind> "what came out" · one item\'s card: el todo show N.M — el help todo')
    return out


def journal_show(case: Path) -> Outcome:
    """A bare `el log` shows the journal's newest entries, as a bare `el todo` shows the plan and a bare `el readme` the
    README (a wall report, 2026-11-29: «wanted to read the last entries, typed el log — got argparse's `required: type,
    text`»). The headlines the entry prints, then the door to write — the line a `tail -1` reader keeps."""
    out = Outcome()
    journal = grammar.parse_journal(store.read(case, "JOURNAL.md"))
    path = _shown_path(case / "JOURNAL.md")
    if journal.entries:
        out.say(*_stored(*_journal_headlines(journal, ENTRY_LIMIT, path)), "")
    else:
        out.say(f"the journal is empty — {path}", "")
    out.say(f'write: el log DECISION "what · instead of what · why" · el log PROBLEM "…" · el log RESULT "…" · the whole '
            f'journal: {shlex.quote(path)} — el help journal')
    return out


def _drawn_todo_view(case: Path, body: str) -> str:
    """TODO as a view prints it: the lines el draws drawn now from their sources — a phase line from its file's `goal:`
    (F18) — whether or not this command may write (a look never writes; the file follows at the next write door)."""
    try:
        todo = grammar.parse_todo(body)
        if todo.errors or not _derive_todo(case, todo):
            return body
        return render_todo(todo, _case_two_hands(case), _is_project(case))
    except Exception:  # noqa: BLE001 — a view shows the file as stored rather than fail over a drawn line
        return body


def _open_focus(case: Path) -> str:
    """The first line of a bare `el todo`: what is left in each running phase — open items, then held ones (a live report,
    2026-10-12: one open item stood between done ones of 7–12 lines each, results and proofs, and the reader hunted for
    it). The file keeps every block — results and proof versions live there; the line only says where to look. "" when
    nothing is open or the TODO does not parse."""
    try:  # read, never load: a look does not rebuild the file
        todo = grammar.parse_todo(stamp.split(store.read(case, "TODO.md"))[0])
    except Exception:
        return ""
    if todo.errors:
        return ""
    parts = []
    for p in sorted(todo.phases, key=lambda x: x.n):
        if p.done or p.held or not _phase_file(case, p.n, p.name).exists():  # a paused phase is not now (Codex)
            continue
        live = [it for it in grammar.flat(p.items) if not it.done and not it.cancelled]  # sub-items too (Codex)
        opens = [it for it in live if not it.held]
        held = [it for it in live if it.held]
        if not live:
            continue
        named = lambda its: ", ".join(f"{it.ref} «{order._short(it.text, 40)}»" for it in its[:5]) + (
            f" +{len(its) - 5} more" if len(its) > 5 else "")
        parts.append(f"phase {p.n}: " + (named(opens) if opens else "nothing open")
                     + (f" · on hold: {named(held)}" if held else ""))
    return ("open now — " + " · ".join(parts)) if parts else ""


def phase_show(case: Path, n: int) -> Outcome:
    """`el todo show N` · `el phase show N` — one phase, the way a bare `el todo` shows the plan (the polygon, 2026-10-08:
    eighteen refusals «use N.M» on `el todo show 1`, and the maintainer typed `el phase show 18`). An open or planned
    phase: its lines of TODO; a closed or cancelled one: its folded line and its file, where its items and Digest live.
    Read-only; the last line is the door to one item."""
    out = Outcome()
    todo = _todo(case, out)
    phase = todo.phase(n)
    if phase is None:
        if not todo.phases:
            raise StoreError(f"no phase yet — open the first: el phase open 1 \"Name\" --goal \"…\"", 4)
        have = ", ".join(str(p.n) for p in sorted(todo.phases, key=lambda x: x.n))
        raise StoreError(f"no phase {n} in TODO.md (phases: {have}) — the whole plan: el todo", 4)
    # the phase line drawn now from its file's goal, written or not (F18 — the report of 2026-11-25)
    body = _drawn_todo_view(case, stamp.split(store.read(case, "TODO.md"))[0]).rstrip("\n").split("\n")
    # the line in the body shown — a redrawn TODO is rendered anew, and blank lines may move it (Codex, round 3)
    start = next((i for i, ln in enumerate(body) if grammar.PHASE_LINE_RE.match(ln)
                  and grammar.PHASE_LINE_RE.match(ln).group(2) == str(phase.n)), phase.line - 1)
    end = next((i for i in range(start + 1, len(body)) if body[i].startswith(("- [", "## ", "# "))), len(body))
    out.say(*_stored(*body[start:end]))
    pf = _phase_file(case, phase.n, phase.name)
    if phase.done and not pf.exists():  # history without its file: say so, never the door of an open phase (Codex)
        journal = _sh_path(_from_here(store.file_path(case, "JOURNAL.md")))
        out.say("", f"{pf.relative_to(case).as_posix()} is missing — the items of this closed phase lived there; its "
                    f"events stay in the journal: grep -n -A3 '· p{phase.n}$' {journal}")
        return out
    if phase.done:
        out.say("", f"— {pf.relative_to(case).as_posix()} —", *_stored(*pf.read_text(encoding="utf-8").rstrip("\n").split("\n")))
        out.say("", "the whole plan: el todo · this phase is history — a step now goes to an open phase: el todo add N \"…\"")
    else:
        items = grammar.flat(list(phase.items))
        first = next((it for it in items if not it.done), items[0] if items else None)
        card = f"one item's card: el todo show {first.ref}" if first else f'its first item: el todo add {phase.n} "…"'
        out.say("", f"{card} · the whole plan: el todo — el help todo")
    return out


def todo_show(case: Path, ref: str) -> Outcome:
    """`el todo show N.M` — the item's card at the moment of picking it up: its pockets, and the inputs a chain
    hands it — the proofs of the items it comes after (F19) — and what it feeds in turn (the owner's sketch,
    2026-09-16: «сделал одно, пошёл к следующему»; Prove2Me: a proof imports the proved statements). Read-only."""
    out = Outcome()
    todo = _todo(case, out)
    mm = re.fullmatch(r"(\d+)\.(\d+)(?:\.(\d+))?", ref.strip())
    closed = todo.phase(int(mm.group(1))) if mm else None
    if closed is not None and closed.done:  # showing is reading: a closed phase's item is history, and history is shown
        # (the live map, 2026-10-08: a second hand asked `todo show 1.1` in a finished child and met the write refusal)
        want = tuple(int(g) for g in mm.groups() if g is not None)  # `01.01` is 1.1 (Codex)
        hist = next((it for it in grammar.flat(_closed_phase_items(case, closed), cancelled=True)
                     if tuple(int(x) for x in f"{it.ref}".split(".")) == want), None)
        if hist is not None:
            rel = _phase_file(case, closed.n, closed.name).relative_to(case).as_posix()
            out.say(Stored(f"phase {closed.n} {closed.name} (closed — history, kept in {rel})"),  # the name as stored (Codex)
                    *_stored(*_item_block(hist, _case_two_hands(case))))
            out.say("", f"the whole phase: el todo show {closed.n} · new work on it is new work: el todo add later "
                        f"\"re-check {ref.strip()}: …\"")
            return out
    phase, item = _find_item(todo, ref, case)
    if phase.n == 0:
        out.say(f"general list (Later) · since {item.since or '—'} — the next phase boundary decides: el todo move {ref} N", *_stored(*_later_block(item)))
        return out
    state = "planned" if not _phase_file(case, phase.n, phase.name).exists() else "open"
    parent = _parent_of(phase, item)
    out.say(Stored(f"phase {phase.n} {phase.name} ({state})" + (f" · under {parent.ref} «{order._short(parent.text, 60)}»" if parent else "")),
            *_stored(*_item_block(item, _case_two_hands(case), depth=1 if parent else 0)))  # names and words as stored (Codex)
    out.say(*(f"  {_changed_line(*c, case=case)}" for c in _changed_proofs(case, todo, [phase]) if c[1] is item))  # L8
    by_ref = {f"{it.ref}": it for it in _all_items(todo)}
    by_ref.update(_done_in_closed(case, todo, [r for r in item.after if r not in by_ref]))
    kids = {k.name for k in order.child_cases(case, _is_project(case))}
    for r in item.after:
        pre = by_ref.get(r)
        if pre is None:
            what = "nested case" if r in kids else "gone"
            out.say(f"  ← {r} ({what})" + (f" — its README is the input: el --case {r} status" if r in kids else " — el todo after " + ref + " <refs|none>"))
            continue
        proofs = " · ".join(f"{k} {pr}".strip() for k, pr in pre.evidence) or (pre.result or "")
        mark = "✓" if pre.done else "open"
        out.say(Stored(f"  ← {r} {mark} «{order._short(pre.text, 50)}»"  # the inputs are stored proofs: no door on this line
                       + (f" — {proofs}" if proofs else ("" if pre.done else " — nothing to hand over yet"))))
    feeds = [f"{it.ref}" for it in _all_items(todo) if ref in it.after]
    if feeds:
        out.say(f"  → feeds {', '.join(feeds)}")
    back = _returns(_journal(case, out)).get(ref, [])
    if back:  # F23: every return is a reason in the journal — the next attempt starts from them
        out.say(f"  returned {len(back)} time(s), newest first: " + " · ".join(f"«{order._short(w, 60)}»" for w in back[:3]))
    if not item.after and not feeds:
        out.say("  no after-edges: el todo after N.M \"…\" links a chain (el help todo)")
    return out


def todo_expect(case: Path, ref: str, text: str) -> Outcome:
    """`el todo expect N.M "…"` — what done will look like, written BEFORE the work (the owner's word, 2026-09-16:
    «пиши placeholder, куда потом заполнишь»): the proofs it will take stand in brackets, and `done` holds the
    record to them — pre-registration, or Lean's type of a theorem. One per item; "" removes it."""
    out = Outcome()
    todo = _todo(case, out)
    phase, item = _find_item(todo, ref, case)
    text = " ".join(text.split())
    old = item.expect
    item.expect = _expect_text(text, ref) if text else ""
    out.absorb(_write_todo(case, todo))
    slots = grammar.expected_kinds(item.expect)
    if item.expect:
        named = " · ".join(k for k, _ in slots) or "no proof placeholders — add [file: …] [run: …] [owner] so done can check"
        out.say(f"expect {ref}: «{item.expect}»" + (f" (was: «{old}»)" if old else "") + f" → {_home_of(case, phase, [item])} · proofs promised: {named}")
        was = grammar.expected_kinds(old)
        if item.done and len(slots) < len(was):
            # a done item promises less than it was judged by: said, with the line as it was — not a guess of what was meant
            # (feedback 2026-12-21: two promises went, and the output showed only `was:`)
            gone = Counter(_slot(*sl) for sl in was) - Counter(_slot(*sl) for sl in slots)
            out.say(Stored(f"  {ref} is done, and it promised {len(was)} proofs, now {len(slots)} — not in the new line: "
                           f"{' '.join(gone.elements())}; expect replaces the whole line"),
                    f"  not meant? el todo expect {ref} {_sh(old)} puts it back")
        hints.attach(out, "todo_expect", item=item, phase=phase, case=case)
    else:
        out.say(f"expect {ref} removed" + (f" (was: «{old}»)" if old else " — there was none") + f" → {_home_of(case, phase, [item])}")
    return out


def _refused_phase_calls(case: Path, n: int) -> List[dict]:
    """The `el phase open N` and `el phase plan N` el refused this session for this case — what makes a later «phase N does
    not exist» a consequence, not a new wall: the case and the number are the ones el resolved and parsed when it refused,
    kept with the wall (as `_refused_adds` reads the adds). A wall of an older el carries no number and is not counted."""
    found = []
    for w in store.session_walls():
        if w.get("cmd") != "phase" or w.get("action") not in ("open", "plan") or w.get("target") != str(n):
            continue
        try:
            if not w.get("case") or Path(str(w.get("case"))).resolve() != case.resolve():
                continue
        except (OSError, ValueError):
            continue
        found.append(w)
    return found


def _refused_phase_cause(case: Optional[Path], n: int) -> str:
    """Why phase N is not there when this session tried to make it — the cause, named at every door that answers «no phase
    N» (a wall report, 2026-11-29; on this machine 44 of 176 refusals were such consequences, 44 of 44 after a refused
    open or plan of the same phase in the same session). Said only while the phase is absent, so the old refusal is the
    cause now, not a guess. The batch went out before the first answer was read — the door says how to keep the next
    batch from running past it: `&&` stops at the first refusal, and a `|` between hides el's exit code."""
    if case is None:
        return ""
    found = _refused_phase_calls(case, n)
    caseless = [w for w in store.session_walls() if w.get("cmd") == "phase" and w.get("action") in ("open", "plan")
                and w.get("target") == str(n) and not w.get("case")  # refused before its case was read (a `$` trace) —
                and not w.get("case_named")]  # a call that named a case el could not find is not this one's (Codex, r5)
    if not found and caseless:
        last = caseless[-1]
        when = str(last.get("ts", ""))[-5:]
        return (f"this session el refused a `phase {last.get('action')} {n}` call{' at ' + when if when else ''} before it read "
                f"the case — «{order._short(_wall_head(last), 100)}» — if it was this case's, phase {n} was never made: fix "
                f"that call, then this one; calls that depend on each other chained with && — no | between them — stop at "
                f"the first refusal")
    if not found:
        unread = _unread_walls()  # a call el refused before it could read it (`--goal` with no value): its phase unknown,
        return (f"el refused {unread} call(s) this session before it could read them — a `phase open` or `plan` among "  # never
                f"them? el feedback --wall lists them" if unread else "")  # guessed (Codex, acceptance of 1.89.0)
    last = found[-1]
    when = str(last.get("ts", ""))[-5:]
    return (f"this session el refused a `phase {last.get('action')} {n}` call{' at ' + when if when else ''} — "
            f"«{order._short(_wall_head(last), 100)}» — so phase {n} was never made: fix that call (its door is in its "
            f"refusal), then this one; calls that depend on each other chained with && — no | between them — stop at the "
            f"first refusal")


def _no_phase_error(todo: grammar.Todo, n: int, case: Optional[Path] = None) -> StoreError:
    """«phase N does not exist» for `todo add N` — the cause first where this session's refused open or plan of N is it."""
    cause = _refused_phase_cause(case, n) if todo.phase(n) is None else ""
    if cause.startswith("el refused"):  # calls el could not read: said beside the old door, not as the cause
        return StoreError(f"{_no_phase_for_add(todo, n, case)} · {cause}", 4)
    if cause:
        e = StoreError(f"phase {n} does not exist — {cause} · not for a phase yet: el todo add later \"…\"", 4)
        e.consequence = True  # not circling: named once, the batch behind it is the same miss
        return e
    return StoreError(_no_phase_for_add(todo, n, case), 4)


def _no_phase_in_todo(case: Path, n: int, then: str = "", then_refused: str = "") -> StoreError:
    """«no phase N» for agree and note — with the cause where this session's refused open or plan of N is it. `then` — the
    refused call itself, chained after the plan with its words kept (a wall report, 2026-12-02: `phase agree 5 '<the owner's
    words>'` read «plan it first» and nothing of the agree: the words and the order — plan, agree, then open — were lost);
    `then_refused` — why that call would be refused as given, and then no chain is printed (Codex, acceptance of 71.3: the
    plan ran, the note over its limit was refused, the phase stood planned without it)."""
    cause = _refused_phase_cause(case, n)
    named = bool(cause) and not cause.startswith("el refused")
    verb = then.split()[2] if then else ""
    if then and then_refused:
        first = (f"plan it first: el phase plan {n} \"Name\" --goal \"…\" — then {verb} again, but as given it would be refused "
                 f"too: {then_refused}")
    elif then:
        first = f"plan it, then {verb} again — the words wait for it: el phase plan {n} \"Name\" --goal \"…\" && {then}"
    else:
        first = f"plan it first: el phase plan {n} \"Name\" --goal \"…\""
    if named and then and not then_refused:  # «fix that call, then this one» — this one with its words (Codex, 71.3)
        cause = (cause.replace("then this one;", f"then this one: {then};", 1) if "then this one;" in cause
                 else f"{cause} — then this one: {then}")
    e = StoreError(f"no phase {n} in TODO.md — " + (cause if named else first + (f" · {cause}" if cause else "")), 4)
    e.consequence = named
    return e


def _pocket_refusal(label: str, text: str, ref: str) -> str:
    """Why a pocket line would be refused at its door — the first line of that door's refusal, "" when it passes."""
    try:
        _pocket_text(label, text, ref)
    except StoreError as e:
        return str(e).split("\n")[0]
    return ""


def _event_refusal(typ: str, text: str) -> str:
    """Why an event would be refused at the journal door (F7) — the first line of that refusal, "" when it fits."""
    try:
        _render_event(typ, text)
    except StoreError as e:
        return str(e).split("\n")[0]
    return ""


def _no_phase_for_add(todo: grammar.Todo, n: int, case: Optional[Path] = None) -> str:
    """Why `todo add N` has nowhere to go, and the door from each state (the polygon, 2026-10-07: Haiku and Sonnet sent
    items into phases they meant to plan next, read «phase 2 is missing or closed» and retried it three times — one line
    named two states and no way out). A missing phase is planned first; a closed one is history, the work goes on elsewhere.
    In a closed case a phase is planned only after the case is opened again — the door says so first (2026-10-15)."""
    free = max((p.n for p in todo.phases), default=0) + 1
    flight = todo.current()
    elsewhere = (f"el todo add {flight.n} \"…\" (phase {flight.n} {flight.name} is the one in flight)" if flight else "")
    later = "not for a phase yet: el todo add later \"…\""
    reopen = ("el case reopen \"why it goes on\", then " if case is not None and _closed_words(_readme_text(case)) else "")
    phase = todo.phase(n)
    if phase is not None:  # closed: its items are history
        doors = " · ".join(d for d in (elsewhere, f"a new phase: {reopen}el phase plan {free} \"Name\" --goal \"…\"", later) if d)
        return f"phase {n} {phase.name} is closed — its items are history, nothing is added to it: {doors}"
    plan = (f"{reopen}el phase plan {n} \"Name\" --goal \"…\", then this add" if n == free
            else f"phases are numbered in order and the next free number is {free}: {reopen}el phase plan {free} \"Name\" "
                 f"--goal \"…\", then el todo add {free} \"…\"")
    return f"phase {n} does not exist yet — plan it first: {plan} (a planned phase takes items before it opens) · {later}"


def todo_add(case: Path, ref: str, text: str, before: Optional[str] = None, why: str = "", notes: Optional[List[str]] = None,
             expect: str = "", fact: str = "") -> Outcome:
    """Add item N.M (M = next free) to an open or planned phase N; `ref` is the phase number.
    The text may end with `— due: YYYY-MM-DD`. `before` = N.K puts it in place instead of at the
    end (feedback 2026-09-08: an item refused for length and re-added later landed last, and a
    batch of four cost four `move`s — the number is for life, the position is not)."""
    out = Outcome()
    if ref.strip().lower() in LATER_WORDS:
        return _add_later(case, text, before, why, notes, expect, fact)
    target = add_target(ref)
    if target is not None and "." in target:
        return _add_sub(case, ref.strip(), text, before, why, notes, expect, fact)
    if LATER_REF_RE.fullmatch(ref.strip()):
        raise StoreError(f"{ref.strip()} waits in the general list — it holds single thoughts, sub-items live under an item of a phase: "
                         f"el todo move {ref.strip()} N, then el todo add N.M \"…\" (F25)", 4)
    if target is None:
        raise StoreError("use `el todo add N \"text\"` — N is the phase number; a sub-item under item N.M: el todo add N.M \"text\"; "
                         "not for this phase: el todo add later \"text\"", 2)
    todo = _todo(case, out)
    phase = todo.phase(int(target))
    if phase is None or phase.done:
        raise _no_phase_error(todo, int(ref), case)
    text, due, after = _split_suffixes(text)
    at = len(phase.items)
    if before:
        bm = re.fullmatch(r"(\d+)\.(\d+)", before.strip())
        target = next((it for it in phase.items if it.m == int(bm.group(2))), None) if bm and int(bm.group(1)) == phase.n else None
        if target is None:
            raise StoreError(f"--before {before}: no such item in phase {phase.n} (items: {_number_ranges(phase)})"
                             f"{_no_item_cause(case, phase.n)} — drop --before to add at the end", 4)
        at = phase.items.index(target)
    if grammar.visible_len(text) > grammar.TODO_ITEM_CHARS:
        raise StoreError(f"{_too_long('nothing added to phase ' + ref + ': the item text', text, grammar.TODO_ITEM_CHARS, 'F13')}\n"
                         f"{_split_suggestion(text, 'el todo add ' + ref + ' «head»', '--note «rest»')}\n"
                         f"  (a re-added item takes the next free number at the END of the list"
                         + (f" — `el todo add {ref} \"…\" --before {phase.items[-1].ref}` puts it before {phase.items[-1].ref}, "
                            f"or before any item you name)" if phase.items else ")")  # a real number: printed doors run as
                         + f"\n{REPHRASE_HINT}", 3)  # printed — `1.K` was refused when typed (the second hand, 2026-11-12)
        # the limit is the last line, as at every length door (a wall report, 2026-11-11: the aside ended the refusal,
        # the agent read it by `tail -1`, took the item for added and ticked a number that was never given)
    m = _next_number(case, todo, phase)
    item = grammar.Item(phase.n, m, False, text, 0, due=due)
    with _nothing_added(f"«{order._short(text, 50)}»"):
        if why:
            item.why = _pocket_text("why", why, f"{phase.n}.{m}")
        item.notes = [_pocket_text("note", n, f"{phase.n}.{m}") for n in (notes or [])]
        if expect:
            item.expect = _expect_text(expect, f"{phase.n}.{m}")
        if fact and fact.strip() not in ("-", "—", "no", "none"):
            item.fact = _pocket_text("fact", fact, f"{phase.n}.{m}")
    phase.items.insert(at, item)
    if after:
        _set_after(case, todo, item, after)
    out.absorb(_write_todo(case, todo))
    pockets = ((" · why" if item.why else "") + (f" · {len(item.notes)} note(s)" if item.notes else "") + (" · expect" if item.expect else "")
               + (" · expected fact" if item.fact else ""))
    out.say(Stored(f"added: {phase.n}.{m} {text}{f' — after: {chr(44).join(item.after)}' if item.after else ''}"  # the words as
                   f"{f' — due: {due}' if due else ''}{f' (before {before})' if before else ''}{pockets} → TODO.md"))  # stored
    shift = _shift_line(case, str(phase.n), f"{phase.n}.{m}")
    if shift:
        out.say(shift)
    _remind_link(case, f"{phase.n}.{m}", _item_context(item), out)
    if not item.expect and _phase_file(case, phase.n, phase.name).exists():
        # the owner's word, 2026-09-17: every item of a running phase says what work is expected and how it will
        # be proved — content, so shown, not refused: a warning here, an Order line until it is there
        out.warn(f"{phase.n}.{m} has no expect: — every item of a running phase says what is expected and how it will be proved: "
                 f"el todo expect {phase.n}.{m} \"… [run: …] [file: …] [owner]\"")
    if item.expect:
        hints.attach(out, "todo_expect", item=item, phase=phase, case=case)
    else:
        hints.attach(out, "todo_add", item=item)
    return out


def _next_sub_number(case: Path, todo: grammar.Todo, parent: grammar.Item) -> int:
    """The next free K under item N.M (F25), by the rule of item numbers: above every sub-item present (a cancelled one
    too — it stays in sight), every `after` and every journal line that speaks of N.M.K — a number in use is never reused."""
    used = {s.k for s in parent.subs}
    pat = re.compile(rf"(?<![\d.]){parent.n}\.{parent.m}\.(\d+)(?![\d.]*\d)")
    for it in _all_items(todo):
        for r in it.after:
            m = pat.fullmatch(r)
            if m:
                used.add(int(m.group(1)))
    try:
        journal = grammar.parse_journal(store.read(case, "JOURNAL.md"))
    except StoreError:
        journal = None
    if journal is not None:
        for e in journal.entries:
            for ev in e.events:
                used |= {int(m.group(1)) for m in pat.finditer(ev.text)}
    return max(used, default=0) + 1


def _no_parent_refusal(case: Path, todo: grammar.Todo, ref: str, text: str, why: str, notes: Optional[List[str]],
                       expect: str, fact: str, before: Optional[str] = None) -> None:
    """`el todo add 4.6 "…"` where phase 4 has no item 4.6: the agent typed the number it wanted the new item to take (a
    wall report, 2026-12-01: «no item 4.6 … el refused `el todo add 4` 1 time(s)» named an add refused long before and
    redone since; the agent tried 4.7 next). The form is the cause: N.M takes a sub-item under item N.M, a new item takes
    its number by itself — the refusal says so and prints the add for the phase with the same arguments, when they pass
    the doors that hold each rule (Codex, acceptance of 71.2: a pocket over its limit, a dead `after`, a lost `--before`,
    a value starting with `-` printed adds that were refused as printed). A refused add of this session is named only
    where the number skips past the next free one; a number below it was given before and is never reused."""
    target = add_target(ref)
    parts = target.split(".") if target else []
    if len(parts) != 2:
        return
    n, m = int(parts[0]), int(parts[1])
    phase = todo.phase(n)
    form = (f"no item {n}.{m} to put a sub-item under — `el todo add N.M` adds a sub-item to item N.M, and a new item "
            f"takes its number by itself")
    door = _phase_add_door(case, todo, n, phase, text, why, notes, expect, fact, before)
    if phase is None:  # no phase to add to: plan the phase it names, then the add for it — not another phase's number
        cause = _refused_phase_cause(case, n)  # (Codex, round 10: «the next free number is 2» sent 3.2's words to 2.1)
        if cause and not cause.startswith("el refused"):
            e2 = StoreError(f"{form}; phase {n} does not exist — " + (cause.replace("then this one;", f"then: {door};", 1)
                                                                       if "then this one;" in cause else f"{cause} — then: {door}"), 4)
            e2.consequence = True
            raise e2
        reopen = "el case reopen \"why it goes on\", then " if _closed_words(_readme_text(case)) else ""
        chain = (f"{reopen}el phase plan {n} \"Name\" --goal \"…\" && {door}" if "\"…\" — as given" not in door
                 else f"{reopen}el phase plan {n} \"Name\" --goal \"…\", then {door}")
        raise StoreError(f"{form}; phase {n} does not exist yet — plan it, then the add: {chain}"
                         + (f" · {cause}" if cause else ""), 4)
    if phase.done or any(it.m == m for it in phase.items):
        return  # a closed phase, or the item is there: the doors below say their own
    nxt = _next_number(case, todo, phase)
    held = f"items: {_number_ranges(phase)}" if phase.items else "no items yet"
    told = (_no_item_cause(case, n) if m > nxt else
            f" — {n}.{m} was given before and is gone, a number is never reused" if 0 < m < nxt else "")
    raise StoreError(f"{form} ({held}); the next free number of phase {n} is {n}.{nxt}{told}: {door}", 4)


_PARSERS: Dict[str, object] = {}


def _reads_as_option(command: str, word: str) -> bool:
    """Would el's own parser read this word as an option of `el <command>`? Asked of argparse, the owner of that rule, and
    not guessed (Codex, acceptance of 71.2, rounds 2–5: `-dry run` and `-5` are words to it, `--expect=ship now` is an
    option — each guess by the look of the word printed a door the parser read otherwise)."""
    if not word.startswith("-"):
        return False
    try:
        if command not in _PARSERS:
            from . import main  # late: main imports this module
            sub = next(a for a in main.build_parser()._actions if a.__class__.__name__ == "_SubParsersAction")
            _PARSERS[command] = sub.choices[command]
        return _PARSERS[command]._parse_optional(word) is not None  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001 — a parser that cannot be asked: the cautious reading
        return " " not in word


def _phase_add_door(case: Path, todo: grammar.Todo, n: int, phase: Optional[grammar.Phase], text: str, why: str,
                    notes: Optional[List[str]], expect: str, fact: str, before: Optional[str]) -> str:
    """`el todo add N` with the same arguments, printed only in a form that runs as printed on every Python el supports —
    the words first, then the options; an option whose value starts with `-` as `--opt=value`; words that read as an option
    (`-x`, no space) as `-- -x` and only with no option at all (Python 3.9 refuses `--why=x -- -text`) — and only when the
    arguments pass the doors that hold each rule; else a template and the reason."""
    # the words as the add stores them — spaces and line breaks run together (Codex, round 6: a line break printed the
    # refusal's next line inside the quotes; `Publish '' notes` printed a double space, refused as a trace of `$`)
    one = lambda v: " ".join((v or "").split())
    text, why, expect, fact, notes = one(text), one(why), one(expect), one(fact), [one(x) for x in (notes or [])]
    bm = re.fullmatch(r"\s*(\d+)\.(\d+)\s*", before or "")
    keep = f"{n}.{int(bm.group(2))}" if bm and int(bm.group(1)) == n else None  # `03.02` is 3.2, as the add reads it
    why_not = (f"--before {before.strip()} names no item of phase {n}" if before and not keep else
               _add_refusal(case, todo, phase, n, text, why, notes, expect, fact, keep))
    opt = lambda name, v: f" --{name}={_q(v)}" if v.startswith("-") else f" --{name} {_q(v)}"
    opts = ((opt("why", why) if why else "") + "".join(opt("note", x) for x in (notes or []))
            + (opt("expect", expect) if expect else "") + (opt("fact", fact) if fact else "")
            + (f" --before {keep}" if keep else ""))
    dashed = _reads_as_option("todo", text)  # argparse decides: `-x` and `--expect=…` are options, `-5` and `-dry run` words
    if why_not:
        return f"el todo add {n} \"…\" — as given it would be refused too: {why_not}"
    # the words first, as in `el --help`: Python 3.9 reads no text that starts with `-` after an option (Codex, round 4);
    # words that read as an option go after `--`, and the options before the action (Codex, round 7: it runs on 3.9 too)
    return f"el todo{opts} add {n} -- {_q(text)}" if dashed else f"el todo add {n} {_q(text)}{opts}"


def _add_refusal(case: Path, todo: grammar.Todo, phase: Optional[grammar.Phase], n: int, text: str, why: str,
                 notes: Optional[List[str]], expect: str, fact: str, before: Optional[str]) -> str:
    """Why `el todo add N` with these arguments would be refused now — asked of the doors that hold each rule (the text
    limit, the pockets, `after`, `--before`), nothing written; "" when it would pass. No phase yet: what its plan
    leaves open is asked once it is there — the words are asked now."""
    try:
        words, _, after = _split_suffixes(text)
        ref = f"{n}.{_next_number(case, todo, phase) if phase is not None else 1}"
        if not words.strip():
            return "the item has no words — say what is to be done"  # (Codex, round 3: an add with only --expect)
        if pocket_word_refusal("add", str(n), [text]) is not None:  # the add's own reader of a pocket, on what it reads —
            return "the words begin as a pocket line (`note: …`) — say them in other words"  # the whole text (round 8)
        if grammar.visible_len(words) > grammar.TODO_ITEM_CHARS:
            return f"the text is {grammar.visible_len(words)} visible chars, limit {grammar.TODO_ITEM_CHARS} (F13) — rephrase it first"
        if before and not any(f"{it.ref}" == before.strip() for it in (phase.items if phase is not None else [])):
            return f"--before {before.strip()}: no such item in phase {n}"
        if why:
            _pocket_text("why", why, ref)
        for x in notes or []:
            _pocket_text("note", x, ref)
        if expect:
            _expect_text(expect, ref)
        if fact and fact.strip() not in ("-", "—", "no", "none"):
            _pocket_text("fact", fact, ref)
        if after:
            _set_after(case, todo, grammar.Item(n, int(ref.split(".")[1]), False, words, 0), after)
    except StoreError as e:
        return str(e).split("\n")[0]
    return ""


def _add_sub(case: Path, ref: str, text: str, before: Optional[str], why: str, notes: Optional[List[str]],
             expect: str, fact: str) -> Outcome:
    """`el todo add N.M "text"` → sub-item N.M.K under item N.M (F25; feedback and the owner's word, 2026-10-06): the
    probes of a question, the steps of a long item — each a node of the item's own shape, with its pockets, its proof
    and its end, shown under the item in the order taken. One level only: deeper is a nested case."""
    out = Outcome()
    todo = _todo(case, out)
    _no_parent_refusal(case, todo, ref, text, why, notes, expect, fact, before)
    phase, parent = _find_item(todo, ref, case)
    if parent.k:
        raise StoreError(f"{ref} is a sub-item — sub-items stop one level down (F25): a step under it goes beside it "
                         f"(el todo add {parent.n}.{parent.m} \"…\"), work this deep is a nested case (el spawn \"name\" --goal \"…\")", 4)
    if parent.done:
        raise StoreError(f"{ref} is done — a new sub-item reopens the question: el todo reopen {ref} \"why the answer no longer "
                         f"holds\", then el todo add {ref} \"…\"", 4)
    text, due, after = _split_suffixes(text)
    at = len(parent.subs)
    if before:
        target = next((s for s in parent.subs if s.ref == before.strip()), None)
        if target is None:
            raise StoreError(f"--before {before}: no such sub-item under {ref} (sub-items: {', '.join(s.ref for s in parent.subs) or 'none'})"
                             f"{_no_item_cause(case, parent.ref)} — "
                             f"drop --before to add at the end", 4)
        at = parent.subs.index(target)
    if grammar.visible_len(text) > grammar.TODO_ITEM_CHARS:
        raise StoreError(f"{_too_long('item text', text, grammar.TODO_ITEM_CHARS, 'F13')}\n"
                         f"{_split_suggestion(text, 'el todo add ' + ref + ' «head»', '--note «rest»')}\n{REPHRASE_HINT}", 3)
    k = _next_sub_number(case, todo, parent)
    sub = grammar.Item(parent.n, parent.m, False, text, 0, due=due)
    sub.k = k
    me = sub.ref
    with _nothing_added(f"«{order._short(text, 50)}»"):
        if why:
            sub.why = _pocket_text("why", why, me)
        sub.notes = [_pocket_text("note", n, me) for n in (notes or [])]
        if expect:
            sub.expect = _expect_text(expect, me)
        if fact and fact.strip() not in ("-", "—", "no", "none"):
            sub.fact = _pocket_text("fact", fact, me)
    parent.subs.insert(at, sub)
    if after:
        _set_after(case, todo, sub, after)
    out.absorb(_write_todo(case, todo))
    pockets = ((" · why" if sub.why else "") + (f" · {len(sub.notes)} note(s)" if sub.notes else "") + (" · expect" if sub.expect else "")
               + (" · expected fact" if sub.fact else ""))
    out.say(Stored(f"added: {me} «{text}» — under {ref} «{parent.text}»{f' (before {before})' if before else ''}{pockets} → "
                   f"TODO.md · {ref} ends when every sub-item has (done · cancel)"))  # the words as stored, «» inside them too
    shift = _shift_line(case, parent.ref, me)
    if shift:
        out.say(shift)
    _remind_link(case, me, _item_context(sub), out)
    if not sub.expect and _phase_file(case, phase.n, phase.name).exists():
        out.warn(f"{me} has no expect: — every item of a running phase says what is expected and how it will be proved: "
                 f"el todo expect {me} \"… [run: …] [file: …] [owner]\"")
    hints.attach(out, "todo_expect" if sub.expect else "todo_add", item=sub, phase=phase, case=case)
    return out


def _next_later(case: Path, todo: grammar.Todo) -> int:
    """The next free number of the general list: above every line present and every `Lk` the journal speaks of."""
    used = {it.m for it in todo.later}
    try:
        journal = grammar.parse_journal(store.read(case, "JOURNAL.md"))
    except StoreError:
        journal = None
    for e in (journal.entries if journal is not None else []):
        for ev in e.events:
            # only the forms el writes — `снято L3 «…»`, `1.2 → L3` — not any `L<digits>` (found live, 2026-09-25: the
            # rule class L10 in this case's journal made the first line L11; a GPU «L4» would do the same)
            for a, b in re.findall(r"→ L(\d+)\b|\bL(\d+) «", ev.text):
                used.add(int(a or b))
    return max(used, default=0) + 1


def _later_refuse_suffixes(ref: str, due: str, after: List[str]):
    if due or after:
        raise StoreError(f"{ref}: a line of the general list waits for a phase — a date or a dependency belongs to an item of a phase: "
                         f"take it into one first (el todo move {ref} N), or plan the phase it needs (el phase plan N \"Name\")", 2)


def _add_later(case: Path, text: str, before: Optional[str], why: str, notes: Optional[List[str]], expect: str, fact: str) -> Outcome:
    """`el todo add later "…"` — a thought not for the running phase goes to the general list (F24; the owner's word,
    2026-09-25): one line with its number for life and the date, formed into a phase at the next boundary."""
    out = Outcome()
    todo = _todo(case, out)
    text, due, after = _split_suffixes(text)
    k = _next_later(case, todo)
    _later_refuse_suffixes(f"L{k}", due, after)
    if before:
        raise StoreError("--before is for items of a phase; the general list keeps the order thoughts came in", 2)
    if grammar.visible_len(text) > grammar.TODO_ITEM_CHARS:
        raise StoreError(f"{_too_long('line text', text, grammar.TODO_ITEM_CHARS, 'F13')}\n"
                         f"{_split_suggestion(text, 'el todo add later «head»', '--note «rest»')}\n{REPHRASE_HINT}", 3)
    item = grammar.Item(0, k, False, text, 0)
    item.since = _now()[0]
    ref = f"L{k}"
    if why:
        item.why = _pocket_text("why", why, ref)
    item.notes = [_pocket_text("note", n, ref) for n in (notes or [])]
    if expect:
        item.expect = _expect_text(expect, ref)
    if fact and fact.strip() not in FACT_NONE:
        item.fact = _pocket_text("fact", fact, ref)
    todo.later.append(item)
    out.absorb(_write_todo(case, todo))
    pockets = (" · why" if item.why else "") + (f" · {len(item.notes)} note(s)" if item.notes else "") + (" · expect" if item.expect else "")
    out.say(Stored(f"added: {ref} «{text}»{pockets} → TODO.md, the general list (Later)"),  # the words as stored; the doors
            f"the next phase boundary decides: el todo move {ref} N takes it into a phase · "  # el composed carry the case
            f"el todo cancel {ref} \"why\" lets it go")
    shift = _shift_line(case, "later", ref)
    if shift:
        out.say(shift)
    return out


def todo_why(case: Path, ref: str, text: str) -> Outcome:
    """`el todo why N.M "…"` — what the item is for, in the owner's words (F22): the line the agent reads
    before going, so it knows what to ask when it gets there (the owner's word, 2026-09-15: went to the
    court, read the item, did not understand why). One per item; "" removes it."""
    out = Outcome()
    todo = _todo(case, out)
    phase, item = _find_item(todo, ref, case)
    text = " ".join(text.split())
    old = item.why
    item.why = _pocket_text("why", text, ref) if text else ""
    out.absorb(_write_todo(case, todo))
    if item.why:
        out.say(f"why {ref}: «{item.why}»" + (f" (was: «{old}»)" if old else "") + f" → {_home_of(case, phase, [item])}")
    else:
        out.say(f"why {ref} removed" + (f" (was: «{old}»)" if old else " — there was none") + f" → {_home_of(case, phase, [item])}")
    _remind_link(case, ref, _item_context(item), out)
    return out


def todo_note(case: Path, ref: str, text: str, edit: Optional[int] = None, drop: Optional[int] = None) -> Outcome:
    """`el todo note N.M "…"` adds a note under the item — a constraint, who to call, what to bring, a link
    to the document (F22); a list `N.M, N.K` puts the same note under several items (a problem seen in one
    environment is expected at the same step of the next ones). `--edit k "…"` rewrites note k in place,
    `--drop k` removes it: every list has add · edit · drop."""
    out = Outcome()
    todo = _todo(case, out)
    phase, items = _select_items(todo, ref, case)
    if drop is not None or edit is not None:
        if len(items) != 1:
            raise StoreError("--edit / --drop work on one item: el todo note N.M --drop k", 2)
        it, k = items[0], (drop if drop is not None else edit)
        if not 1 <= k <= len(it.notes):
            raise StoreError(f"{ref} has {len(it.notes)} note(s) — k is 1..{len(it.notes)}" if it.notes else f"{ref} has no notes", 4)
        if drop is not None:
            gone = it.notes.pop(k - 1)
            out.absorb(_write_todo(case, todo))
            out.say(f"note {k} dropped from {ref}: «{gone}» → {_home_of(case, phase, [it])}")
            return out
        new = _pocket_text("note", text, ref)
        old, it.notes[k - 1] = it.notes[k - 1], new
        out.absorb(_write_todo(case, todo))
        out.say(f"note {k} of {ref}: «{new}» (was: «{old}») → {_home_of(case, phase, [it])}")
        return out
    text = _pocket_text("note", text, ref)
    for it in items:
        it.notes.append(text)
        if it.done and _note_repeats_proof(text, it.evidence):
            out.warn(f"{it.ref}: this note only points at the item's proof file — a note carries a constraint or context; "
                     f"the proof line already carries the file: el todo note {it.ref} --drop {len(it.notes)}")
    out.absorb(_write_todo(case, todo))
    refs = _refs(phase, items)
    out.say(f"note added under {refs}: «{text}» → {_home_of(case, phase, items)}" + (f" (note {len(items[0].notes)} of {ref})" if len(items) == 1 else ""))
    for it in items:
        _remind_link(case, f"{it.ref}", _item_context(it), out)
    return out


def _remind_link(case: Path, ref: str, text: str, out: Outcome):
    """At the moment of writing, not at the next entry: the rule was forgotten twenty times in one
    session while every item looked fine on its own line (feedback 2026-09-03)."""
    try:
        body = _readme_text(case)
    except StoreError:
        return
    if _items_link_rule(body) and "](" not in text:
        out.warn(f"{ref} has no link to its material — this case's rule: items link their material; "
                 f"el todo edit {ref} \"{text} — [name](docs/file.md)\"")


LATER_REF_RE = re.compile(r"[Ll](\d+)")
LATER_WORDS = ("later", "backlog", "pool", "general")
# what a line of the general list takes before it is in a phase: its words and its pockets — the rest (done, dates,
# dependencies, acceptance) belongs to items of a phase, so the refusal names the one move that makes it an item
LATER_ACTIONS = ("edit", "why", "note", "cancel", "drop", "move", "show")


POCKET_DOORS = ("why", "note", "expect", "fact")  # the pockets the agent writes; `result:` is done's
POCKET_COLON_RE = re.compile(r"(why|note|expect|fact):\s*(.+)", re.I | re.S)


def pocket_word_refusal(action: str, ref: str, parts: List[str]) -> Optional[StoreError]:
    """`el todo edit 1.6 note '…'` (feedback 2026-10-10): the agent meant the item's note, el took «note …» as the item's
    new words — a short one replaced the item text with exit 0, a long one was refused on length with a suggestion that
    kept the mistake. A pocket's name standing as a word of its own before the text (or alone), or `note: …` as the
    pocket line reads in TODO, is the pocket: refused before anything is written, with the pocket's own command — printed
    only where it works for this ref, as the Codex rounds of the same day showed (Later lines, lists, a text the shell
    would hand el as an option). The item's words that happen to begin with such a word pass as one quoted text."""
    if action not in ("edit", "add") or not parts:
        return None
    word = parts[0].rstrip(":").lower()
    m = POCKET_COLON_RE.fullmatch(parts[0])
    if word in POCKET_DOORS:
        rest, colon = " ".join(parts[1:]).strip(), parts[0].endswith(":") or len(parts) == 1
    elif m:  # `note: hello` — alone, or followed by more words (Codex, 2026-10-10)
        word, rest, colon = m.group(1).lower(), " ".join([m.group(2).strip(), *parts[1:]]).strip(), True
    else:
        return None
    # `1.1 , 1.2` and `1.1 – 1.2` printed back in the one spelling main gathers and every list door takes (Codex, 2026-10-10)
    refs = [re.sub(r"\s*[-–]\s*", "-", r.strip()) for r in ref.split(",") if r.strip()]
    ref = ", ".join(refs) or ref.strip()
    item_like = refs and all(re.fullmatch(r"\d+\.\d+(?:\.\d+)?(?:-\d+(?:\.\d+){0,2})?|[Ll]\d+", r) for r in refs)
    many = len(refs) > 1 or any("-" in r for r in refs)  # a list or a range N.A-N.B
    dash = rest.startswith("-")  # argparse takes a quoted `--drop=1` for an option: no printed command may carry it
    text = '"…"' if dash or not rest else _q(rest)
    one = refs[0].split("-")[0] if refs else ref
    # the item's own words go back through the same action only where that action takes this ref: edit takes one item,
    # add takes a phase, `later` or an item to put a sub-item under (not a sub-item: one level down, F25)
    takes = (re.fullmatch(r"\d+\.\d+(?:\.\d+)?|[Ll]\d+", one) if action == "edit" else
             re.fullmatch(r"\d+|later|\d+\.\d+", one, re.I))
    own = ("the item's own words that begin so: write them in other words" if colon else
           f"the item's own words that begin so: el todo {action} {one} {_q(' '.join(parts))} — one quoted text"
           if takes and not many and not parts[0].startswith("-") else "")
    own = f" · {own}" if own else ""
    begin = f" · the {word} starts with `-`, which the shell hands el as an option: begin it with a word" if dash else ""
    if item_like:
        later = [r for r in refs if r[0] in "Ll"]
        phases = {r.split(".")[0] for r in refs if r[0] not in "Ll"}
        if later and word in ("expect", "fact"):  # a Later line takes words, why and note (F24)
            door = f"a Later line takes no {word}: el todo move {later[0]} N, then el todo {word} N.M {text}"
        elif many and (word != "note" or later or len(phases) > 1):  # one note under items of ONE phase at once
            door = f"el todo {word} {one} {text} — one item at a time"
        else:
            door = f"el todo {word} {ref} {text}" + (" (a new note line; rewrite note K: --edit K)" if word == "note" else "")
        what = "edit replaces the item's text" if action == "edit" else f"add {ref} makes a sub-item under it"
        return StoreError(f"`{word}` is a pocket under {ref}, not the item's words — {what}, so nothing was written{own}{begin} · "
                          f"the {word}: {door}", 2)  # the door last: an agent reading one end gets the way through
    if re.fullmatch(r"\d+", ref):
        doors = f"a new item with its {word}: el todo add {ref} \"…\" --{word} {text}"
        if word == "note":
            doors = f"the phase's note: el phase note {ref} {text} · {doors}"
    elif word in ("why", "note"):
        doors = f"a new line with its {word}: el todo add {ref} \"…\" --{word} {text}"
    else:
        doors = f"a Later line takes no {word} — it comes when the line moves into a phase"
    return StoreError(f"`{word}` is a pocket, not an item's words, so nothing was written{own}{begin} · {doors}", 2)


def later_refusal(ref: str, action: str) -> Optional[StoreError]:
    """`el todo <action> Lk` for an action a Later line does not take: the refusal with the move that makes it an item."""
    if LATER_REF_RE.fullmatch(ref.strip()) and action not in LATER_ACTIONS:
        k = ref.strip()[1:]
        return StoreError(f"L{k} waits in the general list (Later, F24) — `{action}` is for items of a phase: take it into one first: "
                          f"el todo move L{k} N (then el todo {action} N.M …)", 4)
    return None


def _later_phase(todo: grammar.Todo) -> grammar.Phase:
    """The general list as a phase-shaped view (n = 0): the same list object, so removing from it removes from TODO."""
    return grammar.Phase(0, "Later", False, 0, items=todo.later)


def _closed_item_refusal(todo: grammar.Todo, phase: grammar.Phase, ref: str) -> str:
    """An item of a closed phase is history, and the refusal says so — not «no item» (an agent's report through
    `el feedback --wall`, the polygon, 2026-10-07: it re-checked 2.5 of a closed phase, wanted to add the proof, read
    «no item 2.5 in TODO.md» about an item it could see in the phase file, and tried twice). New work on old work is new
    work: an item where work runs now, naming the old one."""
    flight = todo.current()
    doors = ([f"el todo add {flight.n} \"re-check {ref}: …\" (phase {flight.n} {flight.name} is the one in flight; its "
              f"done carries the new proof)"] if flight else [])
    doors.append(f"not for a phase yet: el todo add later \"re-check {ref}: …\"")
    kind = "cancelled" if _cancelled(phase) else "closed"
    return (f"{ref} points into phase {phase.n} {phase.name}, {kind} — the items of a {kind} phase are history, kept in its "
            f"file under phases/; they take no new proof or tick. New work on one is new work: " + " · ".join(doors))


def _digits(s: str) -> bool:
    """A number as el reads one: ASCII digits only. `str.isdigit` takes `²` and other digits int() refuses — `el todo add
    ² …` and `el readme edit links ² …` ended in a traceback (the second hand, round 5, 2026-11-12)."""
    return bool(re.fullmatch(r"[0-9]+", s))  # its length is main's door: int() of a long number is allowed there


def add_target(ref: str) -> Optional[str]:
    """What `el todo add REF` adds to, read the way the add reads it — one reader for the add and for the wall el keeps of
    its refusal (the second hand, round 9, 2026-11-12: `' 1.1'` and `١.١` were item 1.1 to the add and not to my copy of
    the rule): an item `N.M` (a sub-item goes under it) — spaces around and any decimal digits, as `_find_item` reads it —
    or a phase `N` — ASCII digits as typed (`' 1'` is no phase number to the add); None — neither (later, a line, words)."""
    r = (ref or "").strip()
    if re.fullmatch(r"\d+\.\d+(?:\.\d+)?", r):
        return ".".join(str(int(x)) for x in r.split("."))
    return str(int(ref)) if _digits(ref or "") else None


def add_would_take(case: Path, target: str) -> Optional[str]:
    """The number `el todo add <target>` gives now — N.M for a phase, N.M.K under an item; None where it would give none (no
    such phase or item, a closed phase, a broken TODO). Never raises: it is asked beside a refusal."""
    try:
        todo = grammar.parse_todo(stamp.split(store.read(case, "TODO.md"))[0])
        if target == "later":  # the general list numbers its lines for life too (Codex, acceptance of 71.5)
            return f"L{_next_later(case, todo)}"
        parts = [int(x) for x in str(target).split(".")]
        phase = todo.phase(parts[0])
        if phase is None or phase.done:
            return None
        if len(parts) == 1:
            return f"{phase.n}.{_next_number(case, todo, phase)}"
        parent = next((it for it in phase.items if it.m == parts[1]), None) if len(parts) == 2 else None
        if parent is None or parent.done:
            return None
        return f"{parent.ref}.{_next_sub_number(case, todo, parent)}"
    except Exception:  # noqa: BLE001 — the refusal comes first
        return None


def _shift_line(case: Path, target: str, ref: str) -> Optional[str]:
    """Said by the add that takes the number an add refused this session would have taken — once, since a number is given
    once (a wall report, 2026-12-02: the first of five adds was refused by length, the four after it took 2.1–2.4, the agent
    had numbered them 2.2–2.5 and closed 2.2 with another item's result). True whichever item this is: the refused one again,
    or the next of a list numbered before the refusal."""
    refused = [w for w in _refused_adds(case, target) if w.get("took") == ref]
    if not refused:
        return None
    w = refused[-1]
    when = str(w.get("ts", ""))[-5:]
    said = f" «{order._short(str(w.get('said', '')), 50)}»" if w.get("said") else ""
    return (f"  {ref} is the number the add el refused{' at ' + when if when else ''}{said} would have taken — it took none: "
            f"this is that item again? then nothing moved; if not, a list numbered before that refusal runs one lower from "
            f"here ({'el todo' if ref.startswith('L') else 'el todo show ' + ref.split('.')[0]})")


def _refused_adds(case: Path, target: str) -> List[dict]:
    """The `el todo add N` calls el refused this session for this case — what an agent ticking a number that was never
    given did not see (a wall report, 2026-11-11: three adds refused by length, the output read by `tail -1`, then
    `done 4.4` met «no item 4.4»). The case and the call are the ones el resolved and parsed when it refused, kept with
    the wall — never read back from argv, where a suffix, `--case` after the command and `01` each fooled a copy of the
    rules (Codex, the second hand, 2026-11-12). A wall kept by an older el carries neither and is not counted."""
    found = []
    for w in store.session_walls():
        if w.get("cmd") != "todo" or w.get("action") != "add" or w.get("target") != str(target):  # as the add read it
            continue
        try:
            if Path(str(w.get("case", ""))).resolve() != case.resolve() or not w.get("case"):
                continue
        except (OSError, ValueError):
            continue
        found.append(w)
    return found


def _unread_walls() -> int:
    """The refusals of this session el kept before it could read the call (a usage error: no command, no case, no phase
    known) — counted by the mark el wrote with them; a wall of an older el, without the mark, is not one of them."""
    return sum(1 for w in store.session_walls() if w.get("parsed") == "no")


def _no_item_cause(case: Optional[Path], target) -> str:
    """Why a number the agent typed in phase N is not there — said at every door that answers «no item» (done, a range,
    move, after; the second hand, round 7, 2026-11-12: three doors had none of it): the adds el refused this session for
    this case and phase, and the calls el could not read, whose case and phase are unknown and never guessed."""
    if case is None:
        return ""
    target = str(target)
    refused, unread = _refused_adds(case, target), _unread_walls()
    cause = (f" — this session el refused `el todo add {target}` {len(refused)} time(s), and nothing of it was added (the last: "
             f"«{order._short(_wall_head(refused[-1]), 90)}»)" if refused else "")
    return cause + (f" · el refused {unread} call(s) this session before it could read them — el feedback --wall lists them"
                    if unread else "")


def _find_item(todo: grammar.Todo, ref: str, case: Optional[Path] = None):
    ml = LATER_REF_RE.fullmatch(ref.strip())
    if ml:
        item = next((it for it in todo.later if it.m == int(ml.group(1))), None)
        if item is None:
            have = ", ".join(f"L{it.m}" for it in todo.later) or "none"
            raise StoreError(f"no L{ml.group(1)} in the general list (lines: {have})", 4)
        return _later_phase(todo), item
    m = re.fullmatch(r"(\d+)\.(\d+)(?:\.(\d+))?", ref.strip())
    if not m:
        later_range = re.fullmatch(r"\s*[Ll](\d+)\s*[-–]\s*[Ll]?(\d+)\s*", ref)
        several = (f"; several Later lines are a list: '{', '.join(f'L{k}' for k in range(int(later_range.group(1)), int(later_range.group(2)) + 1))}'"
                   if later_range and 0 < int(later_range.group(2)) - int(later_range.group(1)) < 20 else "")
        raise StoreError(f"`{ref}` — use N.M, e.g. 2.3 (a sub-item: N.M.K; a line of the general list: Lk; "
                         f"a whole phase: el todo show N){several}", 2)
    phase = todo.phase(int(m.group(1)))
    if phase is not None and phase.done:  # before «no item»: a closed phase folds to one line, its items are in its file
        raise StoreError(_closed_item_refusal(todo, phase, ref.strip()), 4)
    item = next((it for it in phase.items if it.m == int(m.group(2))), None) if phase else None
    if item is None:  # the numbers the phase holds — an agent that guessed the next number reads them, not guesses again
        # (the polygon, 2026-10-10: `todo add 2 …` gave 2.7 — 2.1–2.6 were taken before — and `done 2.1` said only «no item»)
        # the cause, not the symptom: el kept the refusals of this session (a wall report, 2026-11-11) — said in one place
        # for every «no item» below: the adds refused for this case and phase, and the calls el could not read, whose case
        # and phase are unknown and never guessed (the second hand, rounds 2–4, 2026-11-12: each branch had its own copy)
        n = int(m.group(1))
        refused = bool(_refused_adds(case, str(n))) if case is not None else False
        why = _no_item_cause(case, n)
        if phase is None:
            have = ", ".join(str(p.n) for p in todo.phases) or "none"
            raise StoreError(f"no item {m.group(1)}.{m.group(2)}: there is no phase {n} (phases: {have}){why} — el todo", 4)
        held = (f"in phase {phase.n} (items: {_number_ranges(phase)})" if phase.items else
                f"— phase {phase.n} has no items yet")
        if refused:
            raise StoreError(f"no item {m.group(1)}.{m.group(2)} {held}{why}: add it again — `todo add` prints the "
                             f"number it takes: el todo show {phase.n}", 4)
        if not phase.items:  # an empty phase: the door is the item, not a look at nothing (the polygon, 2026-11-06)
            raise StoreError(f"no item {m.group(1)}.{m.group(2)} — phase {phase.n} has no items yet{why}; work is ticked against "
                             f"an item: el todo add {phase.n} \"what to do\" --expect \"[run: …]\" (it prints the number)", 4)
        raise StoreError(f"no item {m.group(1)}.{m.group(2)} in phase {phase.n} (items: {_number_ranges(phase)}){why} — an item's "
                         f"number is for life, a new one takes the next free number and `todo add` prints it: el todo show {phase.n}", 4)
    if m.group(3):  # F25: a sub-item under its item
        sub = next((s for s in item.subs if s.k == int(m.group(3))), None)
        if sub is None:
            have = ", ".join(s.ref for s in item.subs) or "none yet"
            raise StoreError(f"no sub-item {ref.strip()} in TODO.md (under {item.ref}: {have}){_no_item_cause(case, item.ref)} — a new "
                             f"one: el todo add {item.ref} \"…\"", 4)
        return phase, sub
    return phase, item


def _parent_of(phase: grammar.Phase, it: grammar.Item) -> Optional[grammar.Item]:
    """The item a sub-item sits under (F25); None for an item."""
    return next((p for p in phase.items if p.m == it.m), None) if it.k else None


def _done_parent_refusal(phase: grammar.Phase, it: grammar.Item, action: str) -> None:
    """F25: a done item is assembled from its sub-items — none of them changes its end under it. The way back first."""
    parent = _parent_of(phase, it)
    if parent is not None and parent.done:
        raise StoreError(f"{parent.ref} is done over its sub-items — {action} {it.ref} reopens the question: "
                         f"el todo reopen {parent.ref} \"why the answer no longer holds\", then {action} {it.ref}", 4)


def _select_items(todo: grammar.Todo, ref: str, case: Optional[Path] = None):
    """`N.M` · a range `N.A-N.B` (or `N.A-B`) · a list `N.A, N.B, …` → (phase, items in list order),
    one phase per call. A range takes the items that exist between A and B — numbers have gaps.
    Feedback 2026-09-09: rolling back a Pre-flight block meant six identical shell calls."""
    ref = ref.strip()
    ms = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)\s*[-–]\s*(?:(\d+)\.(\d+)\.)?(\d+)", ref)
    if ms:  # F25: a range of sub-items stays under one item
        n, mm, a, b = int(ms.group(1)), int(ms.group(2)), int(ms.group(3)), int(ms.group(6))
        if ms.group(4) is not None and (int(ms.group(4)), int(ms.group(5))) != (n, mm):
            raise StoreError(f"a range of sub-items stays under one item: `{n}.{mm}.{a}-{n}.{mm}.{b}`, not `{ref}`", 2)
        phase, parent = _find_item(todo, f"{n}.{mm}", case)
        subs = [s for s in parent.subs if a <= s.k <= b]
        if not subs:
            raise StoreError(f"no sub-items {n}.{mm}.{a}–{n}.{mm}.{b} under {parent.ref}{_no_item_cause(case, parent.ref)} "
                             f"(sub-items: {', '.join(s.ref for s in parent.subs) or 'none'})", 4)
        return phase, subs
    m = re.fullmatch(r"(\d+)\.(\d+)\s*[-–]\s*(?:(\d+)\.)?(\d+)", ref)
    if m:
        n, a, n2, b = int(m.group(1)), int(m.group(2)), m.group(3), int(m.group(4))
        if n2 is not None and int(n2) != n:
            raise StoreError(f"a range stays inside one phase: `{n}.{a}-{n}.{b}`, not `{ref}`", 2)
        phase = todo.phase(n)
        if phase is None:
            raise StoreError(f"no phase {n} in TODO.md{_no_item_cause(case, n)}", 4)
        if phase.done:
            raise StoreError(f"phase {n} is closed — its items live in the phase file now", 4)
        items = [it for it in phase.items if a <= it.m <= b]
        if not items:
            raise StoreError(f"no items {n}.{a}–{n}.{b} in phase {n} (items: {_number_ranges(phase)}){_no_item_cause(case, n)}", 4)
        return phase, items
    if "," in ref:  # each part a number or a range (the maintainer, 2026-11-06: `49.1-49.4,49.6` was refused — a range
        # passed, a list passed, their mix did not)
        groups = [_select_items(todo, r.strip(), case) for r in ref.split(",") if r.strip()]
        if not groups:  # `,,` names nothing (the second hand: IndexError)
            raise StoreError(f"`{ref}` names no item — use N.M, a range N.A-N.B or a list N.A, N.B", 2)
        if len({p.n for p, _ in groups}) > 1:
            raise StoreError("one phase per call: `el todo done 3.1, 3.4, 3.5` — items of another phase go in a second call", 2)
        seen, items = set(), []
        for _, its in groups:
            for it in its:
                if it.ref not in seen:
                    seen.add(it.ref)
                    items.append(it)
        return groups[0][0], items
    phase, item = _find_item(todo, ref, case)
    return phase, [item]


def _refs(phase: grammar.Phase, items) -> str:
    return ", ".join(_ref(phase, it) for it in items)


def _ref(phase: grammar.Phase, it: grammar.Item) -> str:
    """`N.M` for an item of a phase, `Lm` for a line of the general list (F24)."""
    return f"L{it.m}" if phase.n == 0 else it.ref


def todo_edit(case: Path, ref: str, text: str) -> Outcome:
    out = Outcome()
    todo = _todo(case, out)
    phase, item = _find_item(todo, ref, case)
    text, due, after = _split_suffixes(text)  # a date or dependency kept in the item stays unless the new text carries one
    if phase.n == 0:
        _later_refuse_suffixes(ref, due, after)
    if after:
        _set_after(case, todo, item, after)
    if grammar.visible_len(text) > grammar.TODO_ITEM_CHARS:
        raise StoreError(f"{_too_long(ref + ' not changed: the new text', text, grammar.TODO_ITEM_CHARS, 'F13')}\n"
                         f"{_split_suggestion(text, 'el todo edit ' + ref + ' «head»', '&& el todo note ' + ref + ' «rest»')}\n{REPHRASE_HINT}", 3)
    old_text, item.text = item.text, text
    if due:
        item.due = due
    out.absorb(_write_todo(case, todo))
    out.say(f"edited: {ref} → «{item.text}» (was: «{old_text}») → TODO.md")  # the new text is shown: an edit aimed at the wrong number is seen at once (feedback 2026-09-08)
    _remind_link(case, ref, _item_context(item), out)
    return out


def _list_lines(phase: grammar.Phase) -> List[str]:
    """The phase as TODO renders it — every item in its place, a held one too (the owner's word, 2026-10-12)."""
    return [ln for it in phase.items for ln in _item_block(it)]


def _number_ranges(phase: grammar.Phase) -> str:
    """`2.1–2.6, 2.8, 2.17` — which numbers the phase holds now (gaps are normal: numbers are kept)."""
    ms = sorted(it.m for it in phase.items)
    pre = "L" if phase.n == 0 else f"{phase.n}."
    parts, i = [], 0
    while i < len(ms):
        j = i
        while j + 1 < len(ms) and ms[j + 1] == ms[j] + 1:
            j += 1
        parts.append(f"{pre}{ms[i]}" if i == j else f"{pre}{ms[i]}–{pre}{ms[j]}")
        i = j + 1
    return ", ".join(parts) or "(empty)"


def todo_move(case: Path, ref: str, to: str) -> Outcome:
    """Put item N.M before item N.K, or `last`. Numbers never change: N.M is the item's number for
    life and the list order is a separate thing, so a batch aimed at numbers read a moment ago stays
    correct (feedback 2026-09-03: move renumbered while drop did not — two rules for one list, and
    an edit landed on the wrong item). No clamping either: an unknown target is refused."""
    out = Outcome()
    todo = _todo(case, out)
    phase, item = _find_item(todo, ref, case)
    if phase.n == 0:
        return _take_from_later(case, todo, item, to, out)
    if item.k:
        return _move_sub(case, todo, phase, item, to, out)
    if to.strip().lower() in LATER_WORDS:
        if item.subs:
            raise StoreError(f"{ref} carries sub-items ({', '.join(s.ref for s in item.subs)}) — the general list holds single "
                             f"thoughts: end or cancel them first, or move {ref} to another phase (el todo move {ref} K)", 4)
        return _put_to_later(case, todo, phase, item, out)
    if _digits(to.strip()):
        # to another phase: the item joins its end under the next free number there — the one time a
        # number changes, said aloud (feedback 2026-09-03: re-cutting a phase meant drop + add × 15)
        dest = todo.phase(int(to))
        if dest is None or dest.done:
            raise StoreError(_into_missing_phase(todo, to, ref), 4)
        if dest is phase:
            out.say(f"{ref} is already in phase {to} — nothing changed")
            return out
        phase.items.remove(item)
        old_subs = [s.ref for s in item.subs]
        item.n, item.m = dest.n, _next_number(case, todo, dest)
        for s in item.subs:  # F25: the sub-items go with their item and take its new number
            s.n, s.m = item.n, item.m
        dest.items.append(item)
        new = f"{item.ref}"
        renamed = {ref: new, **{o: s.ref for o, s in zip(old_subs, item.subs)}}
        followers = []
        for it in _all_items(todo):  # references follow the item, like links follow a moved file (F19)
            if set(it.after) & set(renamed):
                it.after = [renamed.get(r, r) for r in it.after]
                followers.append(f"{it.ref}")
        out.absorb(_write_todo(case, todo))
        out.say(f"moved: {ref} → {new} «{item.text}» (end of phase {dest.n}; the number changes with the phase)"
                + (f" · after-references rewritten in {', '.join(followers)}" if followers else ""))
        return out
    if to.strip().lower() in ("last", "end"):
        target = None
    else:
        m = re.fullmatch(r"(\d+)\.(\d+)", to)
        if not m or int(m.group(1)) != phase.n:
            raise StoreError(f"move works inside one phase: `el todo move {phase.n}.M {phase.n}.K` (before K) "
                             f"or `el todo move {phase.n}.M last`; to another phase — drop and add", 2)
        target = next((it for it in phase.items if it.m == int(m.group(2))), None)
        if target is None:
            raise StoreError(f"no item {to} in phase {phase.n} (items: {_number_ranges(phase)}){_no_item_cause(case, phase.n)}; "
                             f"to put it last: el todo move {ref} last", 4)
        if target is item:
            out.say(f"{ref} is already there — nothing changed")
            return out
    phase.items.remove(item)
    phase.items.insert(len(phase.items) if target is None else phase.items.index(target), item)
    out.absorb(_write_todo(case, todo))
    where = "last" if target is None else f"before {target.ref}"
    out.say(f"moved: {ref} now {where} — numbers never change; the phase list:", *_list_lines(phase))
    return out


def _move_sub(case: Path, todo: grammar.Todo, phase: grammar.Phase, sub: grammar.Item, to: str, out: Outcome) -> Outcome:
    """F25: a sub-item moves among its siblings (`before N.M.J` · `last`), or out from under its item — into a phase as an
    item of its own (`K`: the probe that grew), or to the general list (`later`). Its number is for life under its item;
    leaving the item is the one time it changes, said aloud, and every `after` pointing at it follows."""
    ref, parent, dest_word = sub.ref, _parent_of(phase, sub), to.strip().lower()
    _done_parent_refusal(phase, sub, "move")
    if sub.cancelled:
        raise StoreError(f"{ref} is cancelled ({sub.cancel_reason}) — it stays where it ended, as part of how {parent.ref} went; "
                         f"the path came back? el todo reopen {ref} \"why\", then move it", 4)
    if dest_word in ("last", "end") or re.fullmatch(r"\d+\.\d+\.\d+", to.strip()):
        target = None
        if dest_word not in ("last", "end"):
            target = next((s for s in parent.subs if s.ref == to.strip()), None)
            if target is None:
                raise StoreError(f"no sub-item {to.strip()} under {parent.ref} (sub-items: {', '.join(s.ref for s in parent.subs)})"
                                 f"{_no_item_cause(case, parent.ref)}; to put it last: el todo move {ref} last", 4)
            if target is sub:
                out.say(f"{ref} is already there — nothing changed")
                return out
        parent.subs.remove(sub)
        parent.subs.insert(len(parent.subs) if target is None else parent.subs.index(target), sub)
        out.absorb(_write_todo(case, todo))
        where = "last" if target is None else f"before {target.ref}"
        out.say(f"moved: {ref} now {where} under {parent.ref} — numbers never change:", *_item_block(parent)[0:1],
                *[_item_block(s, depth=1)[0] for s in parent.subs])
        return out
    if dest_word in LATER_WORDS or _digits(to.strip()):
        if dest_word in LATER_WORDS and sub.done:
            raise StoreError(f"{ref} is done — a done step stays under its item (its RESULT is the record); the general list "
                             f"holds what is still to do", 4)
        dest = None if dest_word in LATER_WORDS else todo.phase(int(to))
        if dest_word not in LATER_WORDS and (dest is None or dest.done):
            raise StoreError(_into_missing_phase(todo, to, ref), 4)
        parent.subs.remove(sub)
        sub.k = 0
        if dest is None:
            phase.items.append(sub)  # a moment's stop: _put_to_later takes it out of the phase into the general list
            return _put_to_later(case, todo, phase, sub, out, was=ref)
        sub.n, sub.m = dest.n, _next_number(case, todo, dest)
        dest.items.append(sub)
        new = sub.ref
        followers = []
        for it in _all_items(todo):
            if ref in it.after:
                it.after = [new if r == ref else r for r in it.after]
                followers.append(it.ref)
        out.absorb(_write_todo(case, todo))
        out.say(f"moved: {ref} → {new} «{sub.text}» (out from under {parent.ref}: an item of phase {dest.n} now, with its pockets"
                f"{' and its result' if sub.done else ''}; the number changes with the move)"
                + (f" · after-references rewritten in {', '.join(followers)}" if followers else ""))
        return out
    raise StoreError(f"a sub-item moves among its siblings — el todo move {ref} {parent.ref}.J (before J) · el todo move {ref} last — "
                     f"or out from under {parent.ref}: el todo move {ref} K (an item of phase K) · el todo move {ref} later", 2)


def _take_from_later(case: Path, todo: grammar.Todo, item: grammar.Item, to: str, out: Outcome) -> Outcome:
    """`el todo move Lk N` — a line of the general list becomes an item of phase N (planned or open) at the boundary."""
    ref = f"L{item.m}"
    if to.strip().lower() in LATER_WORDS:
        out.say(f"{ref} is already in the general list — nothing changed")
        return out
    if not _digits(to.strip()):
        raise StoreError(f"a line of the general list moves into a phase: el todo move {ref} N (N — a planned or open phase)", 2)
    dest = todo.phase(int(to))
    if dest is None or dest.done:
        raise StoreError(_into_missing_phase(todo, to, ref), 4)
    todo.later.remove(item)
    item.n, item.m, item.since = dest.n, _next_number(case, todo, dest), ""
    dest.items.append(item)
    out.absorb(_write_todo(case, todo))
    new = f"{item.ref}"
    out.say(f"taken: {ref} → {new} «{item.text}» (from the general list into phase {dest.n} {dest.name}; the number is its own now)")
    if not item.expect and _phase_file(case, dest.n, dest.name).exists():
        out.warn(f"{new} has no expect: — every item of a running phase says what is expected and how it will be proved: "
                 f"el todo expect {new} \"… [run: …] [file: …] [owner]\"")
    return out


def _put_to_later(case: Path, todo: grammar.Todo, phase: grammar.Phase, item: grammar.Item, out: Outcome, was: str = "") -> Outcome:
    """`el todo move N.M later` — an open item that is not for this phase goes to the general list with its pockets
    (a sub-item too, out from under its item — `was` is then its N.M.K)."""
    ref = was or f"{item.ref}"
    if item.done:
        raise StoreError(f"{ref} is done — a done item stays in its phase (its RESULT is the record); the general list holds what is "
                         f"still to do", 4)
    waiting = [f"{it.ref}" for it in _all_items(todo) if ref in it.after]
    if waiting:
        raise StoreError(f"{ref} is a dependency of {', '.join(waiting)} — rewire them first (el todo after N.M <refs|none>), "
                         f"then move it", 4)
    dropped = ([f"due {item.due}"] if item.due else []) + ([f"after {', '.join(item.after)}"] if item.after else []) \
        + (["hold"] if item.held else [])
    phase.items.remove(item)
    k = _next_later(case, todo)
    item.n, item.m, item.since = 0, k, _now()[0]
    item.due, item.after, item.held, item.hold_reason = "", [], False, ""
    todo.later.append(item)
    out.absorb(_write_todo(case, todo))
    out.say(f"moved: {ref} → L{k} «{item.text}» (to the general list; the next phase boundary decides: el todo move L{k} N)"
            + (f" · left behind: {', '.join(dropped)} — they belong to an item of a phase" if dropped else ""))
    return out


def todo_hold(case: Path, ref: str, reason: str, check: Optional[str] = None) -> Outcome:
    """An item that cannot be done now, and why: most often it waits for the outside — a ticket in another team's
    queue, an approval, a reply (feedback 2026-09-30: `[ ]` read «do me now», and a hold with no reason read «broken»).
    The reason is required, like cancel's and reopen's: a silent hold is the lie; the thread names it on entry.
    `--check "<command>"` (L4, a live wall 2026-09-30): the command that tells whether the wait is over — the next
    agent comes without memory and must be able to test the wall, not guess or ask. el never runs it; the entry names
    it. A hold again without `--check` keeps the command; `--check none` takes it away."""
    out = Outcome()
    reason = " ".join(reason.split())
    if not reason:
        raise StoreError(f"hold needs what the item waits for: el todo hold {ref} \"waiting for: ticket REQ-1 in the network "
                         f"team's queue\" — the thread names it on entry; it came → el todo resume {ref}", 2)
    todo = _todo(case, out)
    phase, item = _find_item(todo, ref, case)
    if item.done:
        raise StoreError(f"item {ref} is done — nothing to hold", 4)
    if item.cancelled:
        raise StoreError(f"{ref} is cancelled ({item.cancel_reason}) — the path came back? el todo reopen {ref} \"why\", then hold", 4)
    if check is not None:
        check = " ".join(check.split())
        if not check:
            raise StoreError(f"--check takes the command that tells the wait is over, or `none` to take it away: "
                             f"el todo hold {ref} \"…\" --check './check-port.sh'", 2)
        item.hold_check = "" if check.lower() in ("none", "-", "—") else check
    item.held, item.hold_reason = True, reason
    out.absorb(_write_todo(case, todo))
    test = (f"; is it over? «{item.hold_check}» — el never runs it, you do" if item.hold_check
            else f"; a command that tells it is over: el todo hold {ref} \"…\" --check '…'")
    out.say(f"on hold: {ref} — «{reason}»{test}; the entry's thread names the wait; it came → el todo resume {ref}")
    line = None if item.k else _inspector_line(case, todo, phase)
    if line:  # the whole phase now only waits: the hold is legal, and so is closing on what it proved
        out.say(line)
    return out


def todo_reopen(case: Path, ref: str, why: str, by: Optional[str] = None, runs: Optional[List[str]] = None) -> Outcome:
    """A tick taken back with a reason (feedback 2026-09-09: a database drift found at 22.2 sent
    22.1–22.6 back to open; `resume` only lifts a hold, so the agent edited the file and met the
    stamp). The RESULT logged at `done` stays — it is history — and a DECISION says it no longer
    holds. The item is open again: the phase cannot close over it, its dependents are blocked again.
    `--by <who>` — the return of an acceptor (F23): named in the DECISION with its session; every return counts
    towards «stuck» (three and Order says so). `--run` — what the acceptor's re-run came out now: a body line of the
    DECISION, as at accept (three Codex acceptors, 2026-10-11: reopen took --run, answered exit 0 and dropped it — a
    re-run that came out otherwise is the very proof of a return)."""
    out = Outcome()
    why = " ".join(why.split())
    if not why:
        raise StoreError(f"reopen needs the reason: el todo reopen {ref} \"why the result no longer holds\"", 2)
    who = _acceptor(by, ref, "reopen") if by is not None else ""
    todo = _todo(case, out)
    phase, items = _select_items(todo, ref, case)  # a closed phase refuses: its items live in the phase file
    reruns = _rerun_forms(runs or [], [pr for it in items for k, pr in it.evidence if k == "run"])
    for it in items:  # F25: a sub-item comes back only under an item that is open — the answer above rested on it
        if it.k and it.ended:
            _done_parent_refusal(phase, it, "reopen")
    back = [it for it in items if it.cancelled]  # F25: a cancelled sub-item stays in sight, and so it can come back
    open_ = [it for it in items if not it.done and not it.cancelled]
    items = [it for it in items if it.done or it.cancelled]
    if open_:
        out.say(f"open already, nothing changed: {_refs(phase, open_)}"
                + (" (on hold — el todo resume)" if any(it.held for it in open_) else ""))
    if not items:
        return out
    tag, own = "", False
    if who:
        journal = _journal(case, out)
        status = _session_status(journal, phase, items[0], who)
        # the doer taking its own tick back is a correction, not a second hand's return (feedback 2026-10-08: a proof swapped
        # by its doer read «returned by an acceptor 1» on entry — no second hand had found a defect)
        own = status == "same"
        tag = " (исполнитель: та же сессия)" if own else f" (приёмка: {who} · {_session_word(status, 'ru')})"
    refs = _refs(phase, items)
    verb = "возвращён" if len(items) == 1 else "возвращены"
    event = f"{refs} {verb} в работу — {why}{tag}" + _rerun_body(reruns)
    _verdict_fits(event, why, reruns)  # before the tick moves: a refusal writes nothing
    for it in items:
        # the result, its proofs and its acceptance go with the tick; why/notes stay; the RESULT stays in the journal
        it.done, it.result, it.evidence, it.accepted, it.done_by = False, "", [], "", ""
        it.cancelled, it.cancel_reason = False, ""  # the reason it was cancelled stays in the journal
    out.absorb(_write_todo(case, todo))
    out.lines += log(case, "DECISION", event, f"p{phase.n}").lines
    far = [it for it in items if it.folded]
    if far:  # TODO is full: the return stands, its words wait where they are
        out.say(f"  TODO has no room for why, notes and expect of {_refs(phase, far)} yet: they stay in {_home_of(case, phase, far)} and "
                f"come back with the first write that finds room · whole now: el todo show {far[0].ref}")
    refuted = {f"{it.ref}" for it in items}
    resting = [it for it in _all_items(todo) if it.done and set(it.after) & refuted]
    if resting:  # the fact chain: what stands on the refuted item is under question — shown, never reopened by el
        out.say("  standing on it, done: " + ", ".join(f"{it.ref}" for it in resting)
                + " — a fact resting on a refuted one is under question; Order names them until you confirm, rewire or reopen (el facts)")
    what = f"{items[0].text}" if len(items) == 1 else f"({len(items)} items)"
    out.say(Stored(f"reopened: {refs} {what} → TODO.md · DECISION in the journal (the RESULTs stay as history"
                   + (f"; re-run{'s' if len(reruns) > 1 else ''}: {len(reruns)} kept in it" if reruns else "") + ")"
                   + (f" · {', '.join(it.ref for it in back)} was cancelled — open again, the reason stays in the journal" if back else "")
                   + (" · the doer's own session: a correction, not an acceptor's return" if own else "")))
    return out


# ---- acceptance (F23) ----------------------------------------------------------------------------
# The owner's word, 2026-09-25 (synchronization over Anthropic's ART harness, 2026-09-23: 949 sessions, and no worker
# ever accepted its own task — a supervisor did): done by one hand, accepted by another. The other hand is a FRESH
# session — another chat, another agent, the same model with a clean context (ART ran one model throughout: the
# independence came from the clean context and the brief, not from another vendor). el launches nobody (the owner's
# word, 2026-09-22): it prints the brief (`el todo brief N.M`) and records the verdict — who, and whether the session was
# another. A self-acceptance passes only as the owner's word. Two errors, two guards (research/work-machine.md): the
# acceptor catches «done is not what was expected»; «expected is not what the owner meant» only the owner catches.
SESSION_ENVS = store.SESSION_ENVS
SESSION_WORDS = {"another": ("another session", "другая сессия"), "same": ("same session", "та же сессия"),
                 "subagent": ("clean-context subagent", "субагент с чистым контекстом"),
                 "mixed": ("sessions differ by item — see accepted: lines", "по-разному по пунктам — см. accepted:"),
                 "unknown": ("session not given", "сессия не указана"), "owner": ("the owner's word", "слово владельца")}
ACCEPTOR_RE = re.compile(r"[A-Za-z][\w.-]{0,23}")
RETURN_RE = re.compile(r"^(.+?) возвращ(?:ён|ены) в работу — ")
# three returns and the item is stuck — Order says so. ART stalled a task after ten revisions with no human in the loop;
# a case the owner leads sees the pattern sooner, and the line is shown, never refused (the number is a first guess,
# to be moved by a live case, like every limit here)
STALL_RETURNS = 3
RULE_TWO_HANDS_RE = grammar.RULE_TWO_HANDS_RE
RULE_TWO_HANDS = "rule: two hands — the owner agrees each phase's scope, a fresh session accepts each done item"


session_id = store.session_id  # one reader of the harness's session id: the hand (store) and acceptance (F23)


def _sign_fields(case: Path) -> Tuple[str, str, str]:
    """(«Provider Tool», model, session) of the hand writing now — the harness's words and the agent's `el sign`."""
    return store.signature()


def _sign_text(case: Path) -> str:
    """`Anthropic Claude Code · Opus 5.5 · session 70cc2077` — the hand as a line; what nothing says is `?`, never guessed."""
    who, model, sid = _sign_fields(case)
    return f"{who or 'harness ?'} · {model or 'model ?'} · session {sid or '?'}"


def _subagent_sign(case: Path) -> Tuple[str, str]:
    """A subagent shares its parent's session, and with it the model the session signed (feedback 2026-10-08: a Sonnet
    subagent's acceptance read «same model: … Opus 5.5»). Its own mind only as said on the call — EL_MODEL='…' el todo
    accept … — else `model ?`, never the parent's. (sign, text) like _sign_fields and _sign_text."""
    who, _, sid = _sign_fields(case)
    model = _known_model(store.clean_part(os.environ.get("EL_MODEL", "")))  # «not exposed» is no model: `model ?`
    return (who, model, sid), f"{who or 'harness ?'} · {model or 'model ?'} · session {sid or '?'}"


SUBAGENT_MODEL = ("a subagent shares the doer's session and its signature — it names its own model on the verdict: "
                  "EL_MODEL='<your model>' el todo accept …")


def _sign_parse(line: str) -> Tuple[str, str, str]:
    """A signature line back into (who, model, session) — "" where it says `?`; a line el did not write gives ("", "", "")."""
    m = grammar.SIGN_LINE_RE.match(line or "")  # the same form the TODO door checks: what passes is what is read
    if not m:
        return "", "", ""
    clean = lambda v, q: "" if v in (q, "?") else v
    return clean(m.group("who"), "harness ?"), clean(m.group("model"), "model ?"), clean(m.group("sid"), "?")


ENGINE_WORDS = ("another engine", "another model", "same model", "model not given", "doer's model not given",
                "acceptor's model not given", "doer not signed", "harness not given")  # every word el ever wrote stays readable
# words that say «I do not know my model» — a placeholder is no model: two of them differ as strings, not as minds (three
# reports, 2026-10-18…19: EL_MODEL='model not exposed by harness' and 'inherited-default' were recorded «another model»)
UNKNOWN_WORDS = {"unknown", "unspecified", "inherited", "inherit", "default", "none", "na", "given", "exposed", "known",
                 "available", "named", "stated", "said", "provided", "specified", "set", "unset", "unnamed", "hidden", "same",
                 "неизвестно", "неизвестна", "неизвестная", "неизвестный", "неизвестен", "знаю", "указана", "указан",
                 "названа", "назван", "известна", "известно", "задана", "задан", "та", "же", "что", "disclosed", "revealed",
                 "reported", "visible", "shown", "accessible", "sure", "certain", "unclear", "unavailable", "undisclosed",
                 "pending", "identity", "tbd", "unspecified"}
UNKNOWN_FILLER = {"model", "models", "the", "a", "an", "is", "not", "no", "by", "of", "my", "own", "from", "via", "harness",
                  "agent", "subagent", "parent", "parents", "session", "env", "environment", "as", "at", "to", "in", "name",
                  "this", "that", "me", "i", "it", "s", "its", "we", "us", "here", "for", "with", "which", "what", "am", "was",
                  "модель", "не", "в", "у", "среда", "среды", "сессии", "родителя", "по", "умолчанию", "мне", "моя", "эта"}


UNKNOWN_CORE_RE = re.compile(r"\bunknown\b|(?:\bnot|n['’]t|\bnever) (?:yet |currently |really |been )?(?:given|exposed|known|"
                             r"disclosed|specified|provided|available|named|stated|set|revealed|reported|visible|shown|"
                             r"accessible|know|tell|say|sure|determined)\b|\bcannot (?:know|tell|say)\b|неизвестн|"
                             r"\bне (?:указан|назван|раскрыт|известн|знаю|задан|сообщ|определ)")
# a model's name: a word of its own and its version beside it — «Opus 5.5», «gpt-6.1-sol», «o4-mini», «Llama 3.3 70B»
# (Codex, round 6: a bare number, a date, a session id, «v2» passed as names once «has a digit» was the rule)
MODEL_SHAPE_RE = re.compile(r"(?:^|[\s(\-])([^\W\d_]+)[\s-]?\d", re.I)  # the family word and the first digit of its version


MODEL_NAME_WORDS = 6  # «Meta Llama 3.3 70B Instruct», «Sonnet 5.5 (default thinking)»: a name is short; a sentence is not


def _known_model(model: str) -> str:
    """The model as said, or "" when the text does not read as a model's name — by its form, not by guessing its meaning
    (Codex, rounds 1–4, 2026-10-20: each word list lost to the next sentence — «not exposed by this runtime (Python 3.9)»,
    «I do not know which model is running»; a digit in the sentence is no name). A name: up to MODEL_NAME_WORDS words, none
    of them saying it is not known, not all filler, with its version number. A name without a version or longer than that reads
    as not given — el says less, never more."""
    text = (model or "").lower().replace("n/a", "na")
    words = re.findall(r"[^\W_]+", text)
    if not words or all(w in UNKNOWN_WORDS or w in UNKNOWN_FILLER for w in words):
        return ""
    # a name carries its version — Opus 5.5, gpt-6.1-sol, o4-mini, Llama 3.3: recognized by what it has, not by what a
    # sentence about not knowing might say (Codex, round 5: «I don't know», «not yet disclosed» passed every word list)
    if len(text.split()) > MODEL_NAME_WORDS or UNKNOWN_CORE_RE.search(text):
        return ""
    # `v2` is a version of nothing; the family word may be one letter (o3, o4-mini)
    family = [m.group(1) for m in MODEL_SHAPE_RE.finditer(text) if m.group(1) not in UNKNOWN_WORDS | UNKNOWN_FILLER | {"v"}]
    return model if family else ""


def _engine_word(doer: str, acceptor: Tuple[str, str, str], lang: str = "en") -> str:
    """How independent the second hand is, by mind (the owner's word, 2026-10-05): another engine (another provider) ·
    another model · the same model — or why el cannot tell. The hand is the session; the mind is the model."""
    d_who, d_model, _ = _sign_parse(doer)
    a_who, a_model, _ = acceptor
    d_model, a_model = _known_model(d_model), _known_model(a_model)
    if not doer:
        word = ("doer not signed", "автор без подписи")
    elif not d_who or not a_who:  # independence el cannot see is not independence (Codex, 2026-10-05)
        word = ("harness not given", "среда не названа")
    elif not d_model and not a_model:
        word = ("model not given", "модель не названа")
    elif not d_model:  # whose, said (feedback 2026-10-19: «model not given» beside the acceptor's named model read as a lie)
        word = ("doer's model not given", "модель автора не названа")
    elif not a_model:
        word = ("acceptor's model not given", "модель приёмщика не названа")
    elif d_who.split()[0].casefold() != a_who.split()[0].casefold():
        word = ("another engine", "другой движок")
    elif d_model.casefold() != a_model.casefold():
        word = ("another model", "другая модель")
    else:
        word = ("same model", "та же модель")
    return word[0 if lang == "en" else 1]


def _sign_command(model: str = "<your model>", who: str = "") -> str:
    """The command that signs this session: `el sign '<model>'` — or, where the harness gives el no session id (VS Code
    Copilot, a terminal by hand), the same with a session named first. The signature is kept by the session, and a variable
    set for one command (`EL_SESSION=x el sign …`, the advice el printed until 1.40.1) is gone by the next `done` — the
    agent in Copilot followed el's advice into a refusal (the owner's word, 2026-10-06)."""
    as_ = f" --as {_sh(who)}" if who else ""  # a `'` or `$` in a name breaks a hand-quoted word (Codex, 2026-10-20)
    said = _sh(model) if model != "<your model>" else f"'{model}'"
    if store.session_id():
        return f"el sign {said}{as_}"
    return f"export EL_SESSION={secrets.token_hex(4)} && el sign {said}{as_}"


NO_SESSION = ("this harness gives el no session id: the export names one, and it holds while this terminal does — VS Code "
              "Copilot keeps its terminal between commands; where each command opens a new shell, choose one name and put it "
              "before every el command — EL_SESSION=<the same name> el todo done … — or done says `session ?` as it is")


SIGN_ASKS = 3  # the owner's word, 2026-10-20: «ask two, three times, show what is left; it signs — good, it does not — no»


def _sign_ask(case: Path) -> List[str]:
    """Soft power, not a wall (the owner's word, 2026-10-20, on a report that asked done to refuse an unknown hand): el
    names what it does not know of the hand writing now — the harness, the model, the session — with the command that
    says it, SIGN_ASKS times a case for this exact signature, once per command; then it writes `?` without asking. The
    asks are counted where el keeps a session's memory (store.take_ask), not read back from the record."""
    sign = _sign_fields(case)
    who, model, sid = sign
    gaps = [part for part, have in (("harness", who), ("model", model), ("session", sid)) if not have]
    if not gaps or not hints.enabled():
        return []
    n = store.take_ask(case, sign, SIGN_ASKS)
    if not n:
        return []
    left = SIGN_ASKS - n
    how = _sign_command("<your model>" if not model else model, "<Provider Tool>" if not who else "")
    tail = (f"el asks {left} more time{'s' if left != 1 else ''} in this case, then writes `?` without asking" if left
            else "the last ask in this case: from now on el writes `?` without asking")
    return [f"el does not know this hand's {' · '.join(gaps)} — the line says `?` for it; say it once per session: {how}"
            + ("" if sid else f" · {NO_SESSION}") + f" · {tail}"]


def _sign_hint() -> str:
    return (f"el does not know your model — say it once per session: {_sign_command()} (provider, tool and session el takes "
            f"from the harness; the model goes into the done: and accepted: lines, this session's earlier ones too)" + ("" if store.session_id() else f" · {NO_SESSION}"))


def sign(model: Optional[str], who: Optional[str] = None) -> Outcome:
    """`el sign "Opus 5.5"` — this session says its model once (L8, the owner's word 2026-10-05: «provider, model and
    number»); the harness gives provider, tool and session. `--as "Provider Tool"` names a harness el does not know. Bare
    `el sign` shows the signature el would write now. Provenance, not proof: el records what it was told."""
    out = Outcome()
    if model is not None:
        model = " ".join(model.split())
        who = " ".join((who or "").split())
        if not model or "·" in model or "·" in who:  # the parts are el's to join: a `·` inside one would split it on reading
            raise StoreError("el sign \"<your model>\" — the model's name as your instructions give it, e.g. el sign \"Opus 5.5\"; "
                             "provider, tool and session el takes from the harness; no `·` inside a part", 2)
        if not _known_model(model):  # a placeholder signed would sit on every line as if it were a model
            had = store.signature()[1]  # what this session said before stays — said as such (Codex, 2026-10-20)
            stays = (f"this session's signature stays «{had}»" if had else "done: and accepted: lines say `model ?` as it is")
            raise StoreError(f"«{model}» does not read as a model's name (with its version, up to {MODEL_NAME_WORDS} words, none "
                             f"saying it is not known: el sign 'Opus 5.5') — nothing signed: {stays}, and el compares only named "
                             f"models; your instructions name it? el sign '<that name with its version>'", 2)
        if not store.session_id():  # the refusal carries the one command that works here, whole (2026-10-06)
            raise StoreError(f"{store.harness() or 'this harness'} gives el no session id, and el keeps the signature by the session — "
                             f"name this session once, in the terminal you keep working in: {_sign_command(model, who)} — the commands "
                             f"after it in that terminal carry the name; a variable set for one command (EL_SESSION=x el sign …) is "
                             f"gone by the next done — where each command opens a new shell, the same name goes before every el "
                             f"command: EL_SESSION=<the same name> el sign {_sh(model)}" + (f" --as {_sh(who)}" if who else "")
                             + ", then EL_SESSION=<the same name> el todo done …", 4)
        store.sign(model, who)
    w, m, sid = store.signature()
    line = f"{w or 'harness ?'} · {m or 'model ?'} · session {sid or '?'}"
    out.say((f"signed: {line} — done: and accepted: lines carry it from now on" if model is not None
             else f"signature: {line} — what done: and accepted: lines would carry now"))
    filled = _fill_session_model(m, out) if model is not None and m else []
    if filled:
        out.say(f"  filled: {sum(n for _, n in filled)} line(s) this session wrote before it named its model — "
                + " · ".join(f"{rel} {n}" for rel, n in filled))
    if not m and hints.enabled():
        out.say("  " + _sign_hint())
    if not w:
        out.say(f"  el does not know this harness — name it: {_sign_command(m or '<model>', '<Provider Tool>')}")
    return out


def _fill_session_model(model: str, out: Outcome) -> List[Tuple[str, int]]:
    """A session whose first done came before `el sign` kept `model ?` on that line for good (feedback 2026-10-10; on
    disk: 21 sessions named their model after 62 such lines, half of them in closed phases' files) — the model said one
    call later, and the only fix a hand edit the stamp refuses. The session is one hand and one mind: `el sign` fills
    this session's `model ?` (and `harness ?`, when `--as` names it) in the done: and accepted: lines of every case in
    the space — TODO through its door, the items of the closed phases' files — and says the engine word of an
    acceptance again. A subagent's acceptance keeps its own line: its mind is what it said on the call, never the
    session's (1.52.0). A file without this session's hole is not opened through the door at all (Codex, 2026-10-10:
    loading a TODO that needed nothing rebuilt someone's hand edit); other sessions' lines are never touched. A session
    is told apart by its id as written on the line — eight characters, as everywhere el compares hands: two sessions
    sharing that prefix are one hand to el here as in acceptance (a random harness id makes it rare; accepted, not fixed)."""
    who, _, sid = store.signature()
    if not sid:
        return []
    try:
        root = store.find_root()
    except StoreError:
        return []
    sid_ = re.escape(sid)
    # `--as` names the harness: a `harness ?` of this session is filled too, with the model or after it (Codex, 2026-10-10)
    blank = re.compile(rf"(?<![^\s·])harness \? · (?=[^·]+ · session {sid_}(?: · |$))")
    hole = re.compile(rf" · model \? · session {sid_}(?= · |$)")
    acc_tail = re.compile(rf" · (?:{'|'.join(ENGINE_WORDS)}): (?P<hw>[^·]+?) · (?P<model>[^·]+?) · session (?P<sid>[^\s·]+)$")
    subagent = SESSION_WORDS["subagent"][0]
    named = f"{model} · session {sid}"  # the agent's words, put in literally — never read as a pattern (Codex, 2026-10-10)

    def fill_done(val: str) -> str:
        val = blank.sub(lambda _: f"{who} · ", val) if who else val
        return hole.sub(lambda _: f" · {named}", val)

    def fill_accepted(val: str, doer: str, doer_filled: bool) -> str:
        """The acceptor's own `model ?` is filled when it is this session's and not a subagent's; the engine word is said
        again whenever either side changed — a doer filled now against a model said on the call is `same model` too."""
        m = acc_tail.search(val)
        if not m:
            return val
        parts = val.split(" · ")
        mine = (m.group("sid") == sid and not (len(parts) > 1 and parts[1] == subagent)
                and (m.group("model") == "model ?" or (m.group("hw") == "harness ?" and bool(who))))
        if not mine and not doer_filled:
            return val
        hw, a_model = m.group("hw"), m.group("model")
        if mine:
            hw, a_model = (who if hw == "harness ?" and who else hw), (model if a_model == "model ?" else a_model)
        word = _engine_word(doer, ("" if hw == "harness ?" else hw, "" if a_model == "model ?" else a_model, m.group("sid")))
        return f"{val[:m.start()]} · {word}: {hw} · {a_model} · session {m.group('sid')}"

    holes = rf"model \? · session {sid_}" + (rf"|harness \? · [^·]+ · session {sid_}" if who else "")
    hole_line = re.compile(rf"^\s*- (?:done: |accepted: (?!.* · {re.escape(subagent)} · )).*(?:{holes})(?= · |$)", re.M)

    def holds(path: Path) -> bool:
        """Only a signature line of this session that el fills counts — the same words in a note are the agent's text, and
        a subagent's hole is its own (Codex, 2026-10-10); a file el cannot read is not this command's to repair."""
        try:
            return bool(hole_line.search(path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            return False

    filled: List[Tuple[str, int]] = []
    for case in store.all_cases(root):
        todo: Optional[grammar.Todo] = None
        if holds(store.file_path(case, "TODO.md")):  # this session's hole: through the door, which says what it repaired
            try:
                todo = _todo(case, out)
            except StoreError:
                todo = None
            n = 0
            for node in (x for p in (todo.phases if todo else []) for it in p.items for x in (it, *it.subs)):
                done_by = fill_done(node.done_by) if node.done_by else ""
                accepted = fill_accepted(node.accepted, done_by, done_by != node.done_by) if node.accepted else ""
                n += (done_by != node.done_by) + (accepted != node.accepted)
                node.done_by, node.accepted = done_by, accepted
            if n:
                out.absorb(_write_todo(case, todo))
                filled.append((f"{case.name}/TODO.md", n))
        if todo is None:  # nothing of this session in TODO: read it without the door, only to know which phases closed
            try:
                todo = grammar.parse_todo(stamp.split(store.read(case, "TODO.md"))[0])
            except (StoreError, OSError, ValueError):  # unreadable bytes are the case's own trouble: el check names it
                todo = None
            todo = todo if todo is not None and not todo.errors else None
        if todo is not None:
            files = [_phase_file(case, p.n, p.name) for p in todo.phases if p.done]
        else:  # TODO does not parse (a stray line, not this command's to repair): a closed phase's file says so itself —
            # el writes `## Items at close` (or `at cancel`) only when it closes one (Codex, 2026-10-10)
            files = [f for f in sorted((case / "phases").glob("*.md")) if (case / "phases").is_dir()
                     and re.search(r"^## Items at (?:close|cancel)$", f.read_text(encoding="utf-8", errors="replace"), re.M)]
        for pf in files:  # a closed phase's file keeps its items; an open one is the agent's page, not el's record
            if not holds(pf):
                continue
            try:
                lines, doer, doer_filled, section, n = pf.read_text(encoding="utf-8").split("\n"), "", False, "", 0
            except (OSError, ValueError):
                continue
            for i, ln in enumerate(lines):
                if ln.startswith("## "):
                    section = ln[3:].strip()
                    continue
                m = re.fullmatch(r"(\s*- )(done|accepted): (.*)", ln)
                if section not in ("Items at close", "Items at cancel") or not m:
                    if re.match(r"\s*- \d+\.\d+", ln):
                        doer, doer_filled = "", False  # the next item: its own doer
                    continue
                if m.group(2) == "done":
                    val = fill_done(m.group(3))
                    doer, doer_filled = val, val != m.group(3)
                else:
                    val = fill_accepted(m.group(3), doer, doer_filled)
                if val != m.group(3):
                    lines[i], n = f"{m.group(1)}{m.group(2)}: {val}", n + 1
            if n:
                store.write_file(pf, "\n".join(lines))
                filled.append((f"{case.name}/phases/{pf.name}", n))
    return filled


def _session_word(status: str, lang: str = "en") -> str:
    return SESSION_WORDS[status][0 if lang == "en" else 1]


ROLE_WORDS = ("subagent", "codex", "claude", "gemini", "owner")


def _acceptor(by: Optional[str], ref: str, verb: str, runs: Optional[List[str]] = None, text: str = "",
              case: Optional[Path] = None) -> str:
    """The one word naming who checked — codex · claude · gemini · subagent · owner. `self` is refused at accept."""
    by = (by or "").strip()
    if not by:
        raise StoreError(f"{verb} by whom? name the session that checked: el todo {verb} {ref} --by codex \"…\" "
                         f"(codex · claude · gemini · subagent · owner)", 2)
    if verb == "accept" and by.lower() in ("self", "me", "myself", "doer"):
        raise StoreError(f"a self-acceptance is not an acceptance (F23): a fresh session accepts — el todo brief {ref} prints its "
                         f"prompt (a new chat, another agent, a subagent with a clean context) — or the owner's word: "
                         f"el todo accept {ref} --by owner \"the owner's words, as said\"", 2)
    if not ACCEPTOR_RE.fullmatch(by):
        # a hand that names itself by its task (six times in one live Codex session, 2026-10-15…21: `--by
        # cart_retry_42_final_acceptance`, `--by 'Codex fresh acceptance'`): the kind of hand is the role, the name belongs
        # to the verdict — printed whole, with the role the words carry or the subagent's (Codex subagents name themselves)
        found = [w for w in ROLE_WORDS if re.search(rf"(?<![a-z]){w}(?![a-z])", by.lower())]
        role = found[0] if len(found) == 1 else "subagent"
        # in the doer's own session a hand that names itself is not the doer — it is a subagent; `--by codex` there would be
        # the doer checking itself, which accept refuses (Codex on the radio, 2026-11-07: the printed `--by codex` was run
        # by the doer relaying its subagent's verdict, and el wrote «accepted: codex · same session»)
        here = verb == "accept" and role not in ("owner", "subagent") and case is not None and _done_here(case, ref)
        name = " ".join(re.sub(rf"(?i)(?<![a-z]){role}(?![a-z])", " ", by).split()).strip(" :-") or by
        if here:
            role, name = "subagent", by
        words = " ".join(text.split())
        call = (f"el todo {verb} {ref} --by {role}" + "".join(f" --run {_sh(r)}" for r in runs or [])
                + (f" {_sh(f'{name}: {words}')}" if words else ""))
        said = (f"`{by}` names a hand, and {ref} was done in this session — a hand of the doer's session that is not the doer "
                f"is a subagent" if here else f"`{by}` names {role}" if found else
                (f"`{by}` reads as a name — a subagent, say (another agent's main session: --by codex · claude · gemini)"))
        raise StoreError(f"--by names the kind of hand in one word — subagent (a clean context, from any session) · codex · "
                         f"claude · gemini · owner; a name of its own goes into the verdict's words. {said}: {call}", 2)
    return by.lower()


def _result_names(text: str, ref: str) -> bool:
    """Does `RESULT · 2.1, 2.3: …` speak of `ref`? Only the refs before the first colon count."""
    head = text.split(":", 1)[0]
    return ref in re.findall(grammar.ITEM_REF, head)


def _doer_session(journal: grammar.Journal, phase: grammar.Phase, item: grammar.Item) -> str:
    """The session under the newest `done` RESULT of the item (the `session:` body line), "" when none was given."""
    if item.done_by:  # L8: the signature done wrote on the item — provenance by construction, not a reading of the text
        return _sign_parse(item.done_by)[2]
    ref = f"{item.ref}"
    for e in journal.entries:  # newest first
        for ev in e.events:
            if ev.type != "RESULT" or not _result_names(ev.text, ref) or re.match(r"^[^:]+: fact — ", ev.text):
                continue
            return next((b[len("session: "):].strip() for b in ev.body if b.startswith("session: ")), "")
    return ""


def _done_here(case: Path, ref: str) -> bool:
    """Was any done item of `ref` done in the session reading it now? False when el cannot tell."""
    try:
        todo = _todo(case)
        phase, items = _select_items(todo, ref, case)
        journal = _journal(case)
    except StoreError:
        return False
    return any(it.done and _session_status(journal, phase, it, "") == "same" for it in items)


def _own_hand_refusal(case: Path, out: Outcome, phase: grammar.Phase, items: List[grammar.Item], ref: str, who: str,
                      runs: Optional[List[str]]) -> None:
    """A verdict from the doer's own session, not said to be a subagent, is the doer checking itself — and a
    self-acceptance is not an acceptance (F23), as `--by self` is not. el wrote it as `accepted: … · same session` and
    rendered `[x]`: the mark said two hands over one, and «accepted … by codex» read as an independent acceptance in a long
    case (Codex on the radio, 2026-11-07). Nothing is written; the refusal names the hands that can accept. A line written
    so before 1.83.0 reads as written — the rule lives on the door of the write."""
    if who in ("owner", "subagent") or any(not it.done or it.cancelled for it in items):
        return  # the owner's word and a clean hand pass; an open or cancelled item is refused for its own reason
    journal = _journal(case, out)
    own = [it for it in items if _session_status(journal, phase, it, who) == "same"]
    if not own:
        return
    first = own[0].ref
    rerun = "".join(_run_slot(pr) for k, pr in own[0].evidence if k == "run")  # the brief's slots: the doer's command
    others = [it for it in items if all(it is not o for o in own)]
    # the others' door carries only the re-runs that fell to them — accept lays the --run words on the items' run proofs
    # in order, one to one, when there are no more of them than proofs; else el does not know whose is which and prints
    # the brief's slot (the second hand, 2026-11-07: the door copied every --run of the range — refused, overflowed, or
    # recorded another item's re-run as this one's)
    given, total = list(runs or []), sum(1 for it in items for k, _ in it.evidence if k == "run")
    paired, slots = len(given) <= total, {}
    for it in items:
        proofs = [pr for k, pr in it.evidence if k == "run"]
        mine, given = (given[:len(proofs)], given[len(proofs):]) if paired else ([], given)
        slots[id(it)] = "".join(f" --run {_sh(r)}" for r in mine) + "".join(_run_slot(pr) for pr in proofs[len(mine):])
    rest = (f" · the others are yours to accept: el todo accept {_refs(phase, others)} --by {who}"
            + "".join(slots[id(it)] for it in others) + " \"what you checked\"" if others else "")
    raise StoreError(f"{_refs(phase, own)}: same session as the doer, and not said to be a subagent — the doer checking itself "
                     f"is not an acceptance (F23: one hand does, another accepts); nothing was written, the item still waits "
                     f"for a second hand{rest} · a second hand: a subagent with a clean context — hand it el todo brief {first}, "
                     f"it answers el todo accept {first} --by subagent{rerun} \"what it checked\" · the next session · or the "
                     f"owner's word: el todo accept {_refs(phase, own)} --by owner \"…\"", 4)


def _session_status(journal: grammar.Journal, phase: grammar.Phase, item: grammar.Item, who: str) -> str:
    if who == "owner":
        return "owner"
    mine, doer = session_id(), _doer_session(journal, phase, item)
    if not mine or not doer:
        return "unknown"
    if mine != doer:
        return "another"
    # the owner's word, 2026-10-07: «a subagent from the same session with a clean context, that knows nothing — that is a
    # clean hand». el cannot see the context, only the session: the kind is what the acceptor says, recorded as said
    return "subagent" if who == "subagent" else "same"


def todo_accept(case: Path, ref: str, text: str, by: Optional[str], runs: Optional[List[str]] = None) -> Outcome:
    """`el todo accept N.M --by codex "what was checked and how"` — the second hand (F23). Only a done item is accepted;
    the verdict goes under it as `accepted: <who> · <another session | clean-context subagent | session not given | the
    owner's word> · <date>` (el's line) and into the journal as `DECISION · принято N.M: …`; the doer's own session is
    refused (1.83.0 — a line «same session» written before reads as written). The return is `el todo reopen N.M
    --by <who> "…"`. A range or a list takes one verdict for all."""
    out = Outcome()
    who = _acceptor(by, ref, "accept", runs, text, case)
    text = " ".join(text.split())
    if who == "owner":  # the owner's word is recorded as the owner's words, quoted — not the agent's account of them
        text = _unwrap_quote(text)
    if not text:
        if who == "owner":
            raise StoreError(f"accept --by owner needs the owner's words, as said: el todo accept {ref} --by owner \"all good, close "
                             f"it\" — el writes them as a quote; one word for many items is one quote for them all (a range)", 2)
        raise StoreError(f"accept needs what was checked and how: el todo accept {ref} --by {who} \"re-ran the tests, opened the file: …\" — "
                         f"these words are what the owner reads instead of re-checking", 2)
    todo = _todo(case, out)
    phase, items = _select_items(todo, ref, case)
    _own_hand_refusal(case, out, phase, items, ref, who, runs)  # before the words are kept: the hand, not the version, is refused
    try:
        return _accept_selected(case, out, todo, phase, items, ref, text, who, runs)
    except _CarriedVerdict:  # the old words again: they were not given for this version, so it is not recorded as theirs
        raise
    except StoreError:  # a refused verdict is kept with the version each item stood on: the same words on another version
        for it in items:  # check nothing of it (the polygon, 2026-11-06; Codex, three rounds of acceptance of 1.76.0)
            store.record_refused_verdict(case, it.ref, text, _claim(it))
        raise


class _CarriedVerdict(StoreError):
    """The same words brought to an item that stands on another version than when they were refused."""


def _claim(it: grammar.Item) -> List[List[str]]:
    """What a verdict given now is given for: which file of the item holds which bytes — [[path, version], …]; [] when no
    proof is versioned."""
    out = []
    for k, pr in it.evidence:
        link, fp = grammar.split_fingerprint(pr) if k == "file" else ("", "")
        if fp:
            m = re.search(r"\]\((.+)\)\s*$", link)
            out.append([m.group(1) if m else link, fp])
    return out


def _same_claim(was, now) -> bool:
    """The same bytes, held by the same files: the set of versions is the same, and no file the two share holds other bytes.
    A copy of the version claimed and `el mv` keep the verdict; two files that swap contents, or one that changed, do not
    (Codex, four rounds of the acceptance of 1.76.0: a set of hashes passed a swap, a list in order broke the copy door)."""
    was = [p for p in (was or []) if isinstance(p, list) and len(p) == 2]
    if {fp for _, fp in was} != {fp for _, fp in now}:
        return False
    a, b = dict(map(tuple, was)), dict(map(tuple, now))
    return all(a[p] == b[p] for p in a.keys() & b.keys())


def _accept_selected(case: Path, out: Outcome, todo: grammar.Todo, phase: grammar.Phase, items: List[grammar.Item], ref: str,
                     text: str, who: str, runs: Optional[List[str]]) -> Outcome:
    # first of all: words already refused on another version are carried — any later refusal of them must not be kept as
    # words given for this version (Codex, round 5: A → B → C → B, the refusal over C kept the old words as B's)
    def carried_from(it):  # words refused on this very version were given for it (a file put back passes); else the oldest
        recs = store.refused_verdicts(case, it.ref, text)
        return None if any(_same_claim(r.get("claim"), _claim(it)) for r in recs) else (recs[0] if recs else None)
    all_carried = [(it, rec) for it in items for rec in [carried_from(it)] if rec]
    carried = all_carried[0] if all_carried else None
    if carried:
        fresh = [x for x in items if all(x is not c for c, _ in all_carried)]
        for x in fresh:  # the other items of the range: these words are new to them, so they are kept as given for their
            store.record_refused_verdict(case, x.ref, text, _claim(x))  # version now (Codex, round 6: 1.1-1.2, 1.2 fresh)  # el compares two records of its own: these words were refused while the item stood on another version
        it, rec = carried
        def versions(claim) -> str:  # [[path, version], …] → `path #version · …`
            pairs = [p for p in (claim or []) if isinstance(p, list) and len(p) == 2]
            return " · ".join(f"{p} #{fp}" for p, fp in pairs) or "no version"
        was, now = versions(rec.get("claim")), versions(_claim(it))
        raise _CarriedVerdict(f"{it.ref}: these words were refused at {rec.get('ts', '?')}, when it stood on {was} — it stands on "
                         f"{now} now; a verdict holds only for the version it was given for: the acceptor checks this version "
                         f"and says what it compared in it — el todo brief {it.ref}, then el todo accept {it.ref} --by {who} "
                         f"\"what was checked in this version\"", 4)
    _cancelled_refusal(items, "accept")
    open_ = [it for it in items if not it.done]
    if open_:
        raise StoreError(f"{_refs(phase, open_)} not done — nothing to accept yet; the doer ends it first: "
                         f"el todo done {open_[0].ref} <kind> \"what came out\"", 4)
    changed = [c for c in _changed_proofs(case, todo, [phase]) if c[1] in items]
    if changed:  # L8: the acceptor would sign bytes the doer never claimed — the doer records them first, or it goes back
        _, it, path, was, now = changed[0]
        door, found = _copy_door(case, it.ref, path, was, acceptor=True)
        record = (f"the doer records it: el todo done {it.ref} {_file_arg(path, case)} \"what this version is\", then the "
                  f"acceptor checks #{now} itself: el todo brief {it.ref}")
        raise StoreError(f"{it.ref} proof {path} changed since done (#{was} → now #{now}) — this is not the version the doer "
                         f"claimed, and a verdict holds only for the version it was given for — it does not carry to the next: "
                         f"{f'{door} · {record}' if found else f'{record} · {door}'} · "
                         f"or return it: el todo reopen {it.ref} --by {who} \"why\"", 4)
    gone = [c for c in _gone_proofs(case, todo, [phase]) if c[1] in items]
    if gone:  # L8: a proof that is gone is no version at all — nothing to sign
        _, it, path, was = gone[0]
        raise StoreError(f"{it.ref} proof {path} is gone (done against #{was}) — there is nothing to accept: "
                         f"{_gone_moves(case, it.ref, path, was, acceptor=True, who=who)}", 4)
    reruns = _reruns(ref, who, [pr for it in items for k, pr in it.evidence if k == "run"], runs or [])
    journal = _journal(case, out)
    date, _ = _now()
    statuses = [_session_status(journal, phase, it, who) for it in items]
    status = statuses[0] if len(set(statuses)) == 1 else "mixed"  # a range of two doers is said as such (Codex, 2026-10-05)
    mine_sign, mine_text = _sign_fields(case), _sign_text(case)
    sub_sign, sub_text = _subagent_sign(case)
    hands = [(sub_sign, sub_text) if st == "subagent" else (mine_sign, mine_text) for st in statuses]
    engines = {_engine_word(it.done_by, h[0]) for it, h in zip(items, hands)}
    engine_ru = "" if who == "owner" else " · " + (_engine_word(items[0].done_by, hands[0][0], "ru") if len(engines) == 1
                                                     else "по-разному по пунктам — см. accepted:")
    # Which re-run answers which proof (feedback 2026-10-12: a doer's one line «A · B · C» re-run as three --run A, B, C
    # printed «differs» — el had laid the first re-run against the whole line): el pairs them one to one, in order, only
    # when there are no more re-runs than proofs — the form the brief and the refusal ask; it compares word for word only
    # one command → one outcome on both sides. Anything else it says it did not compare and shows both records.
    all_proofs = [pr for it in items for k, pr in it.evidence if k == "run"]
    paired = len(reruns) <= len(all_proofs)
    not_run = sum(1 for r in reruns if _not_run(r))
    left, differs, aside, counted = list(reruns), [], [], []
    for it, (hand_sign, hand_text) in zip(items, hands):  # the --run words go to the item proofs in order: each item counts its own re-runs
        proofs = [pr for k, pr in it.evidence if k == "run"]
        if paired:
            mine, left = left[:len(proofs)], left[len(proofs):]
            ran = [r for r in mine if not _not_run(r)]
            tally = (f" · re-ran {len(ran)} of {len(mine)}" + (f" ({len(mine) - len(ran)} not run)" if len(ran) < len(mine) else "")
                     if mine else "")
            for pr, r in zip(proofs, mine):  # pairs as given — a «not run» between them shifts nothing
                if _not_run(r) or _words(pr) == _words(r):
                    continue
                if _one_run(pr) and _one_run(r):
                    if _outcome_key(pr) != _outcome_key(r):
                        differs.append((it, pr, r))
                else:
                    aside.append((it.ref, [pr], [r]))
        else:  # more re-runs than proofs: whose is which el does not know — counted by the proofs, a «not run» against each
            k = max(0, len(proofs) - not_run)
            tally = (f" · re-ran {k} of {len(proofs)}" + (f" ({len(proofs) - k} not run)" if k < len(proofs) else "")) if proofs else ""
        if tally:
            counted.append(f"{it.ref} {tally[3:]}")
        engine = "" if who == "owner" else f" · {_engine_word(it.done_by, hand_sign)}: {hand_text}"  # L8: the mind beside the hand
        it.accepted = f"{who} · {_session_word(_session_status(journal, phase, it, who))} · {date}{tally}{engine}"
    if not paired and all_proofs and _words(" · ".join(all_proofs)) != _words(" · ".join(reruns)):
        aside.append((ref, all_proofs, reruns))
    refs = _refs(phase, items)
    said = f": «{text}»" if who == "owner" else f" — {text}"
    event = f"принято {refs}: {who} · {_session_word(status, 'ru')}{engine_ru}{said}" + _rerun_body(reruns)
    _verdict_fits(event, text, reruns)  # before the TODO is written: a refusal writes nothing
    out.absorb(_write_todo(case, todo))
    # the acceptor's own signature — the model it said — goes to the journal and the receipt, not only to the accepted:
    # line a later reopen clears (feedback 2026-11-18: a subagent said EL_MODEL='Sonnet 5.5' inline; the receipt and the
    # DECISION said only «doer's model not given», and the agent read its model as dropped). A provenance line under the
    # event, as `session:` under a RESULT: outside the verdict's budget the brief prints, kept when the body has room.
    signs = [] if who == "owner" else list(dict.fromkeys(h[1] for h in hands if h[1] and _known_model(h[0][1])))
    trailer = f"приёмщик: {' | '.join(signs)}" if signs else ""
    if len(trailer) + 4 > grammar.EVENT_CHARS:
        trailer = ""
    out.lines += log(case, "DECISION", event, f"p{phase.n}", trailer=trailer).lines
    engine = "" if who == "owner" else " · " + (next(iter(engines)) if len(engines) == 1 else "differs by item — see accepted: lines")
    by = f" · acceptor: {' | '.join(signs)}" if signs else ""
    out.say(f"accepted: {refs} by {who} ({_session_word(status)}{engine}){by} → TODO.md (accepted: line) · DECISION in the journal")
    _say_folded(case, phase, items, out)
    if _awaits_hand(phase) and not _hand_due(phase, True):  # the hand it waited for came: the close is the next step
        out.say(f"phase {phase.n} {phase.name}: every item accepted — it waited for this; close it: "
                f"{_close_command(case, phase, _journal(case))}")
    if "subagent" in statuses and not sub_sign[1]:
        said = store.clean_part(os.environ.get("EL_MODEL", ""))
        out.say(f"  model not given: {SUBAGENT_MODEL}" + (f" — EL_MODEL «{said}» does not read as a model's name: a name carries "
                                                          f"its version (EL_MODEL='Sonnet 5.5', 'gpt-6.1-sol'); a family alone "
                                                          f"names no one model — recorded as `model ?`, compared with no one"
                                                          if said else ""))
    elif who != "owner":
        out.say(*_sign_ask(case))
    if "subagent" in statuses:
        out.say("  a subagent of the doer's session, recorded as you say: a clean context counts as a second hand (the owner's "
                "word, 2026-10-07) — the brief was all it knew")
    elif status == "unknown":
        out.say("  session not given — recorded as reported (EL_SESSION, or the harness's own session id, tells more)")
    if reruns:  # what went into the record, as kept — every one (feedback 2026-10-12: «could not tell which were stored»)
        out.say(f"  kept in the DECISION, every one — {len(reruns)} re-run(s):", *_stored(*(f"    {r}" for r in reruns)))
        if counted:
            out.say(f"  counted on the item(s): {' · '.join(counted)}")
    for where, theirs, yours in aside:  # a comparison el cannot make is said, with both records — the acceptor's eyes decide
        why = ("it pairs them one to one, in order, only when there are no more re-runs than proofs"
               if len(yours) > len(theirs) else "it compares one command → one outcome, and one of the two holds several runs")
        out.say(Stored(f"  {where}: not compared — the doer recorded {len(theirs)} run proof(s), you brought {len(yours)}; {why}. "
                       f"The doer's: {' · '.join(f'«{p}»' for p in theirs)}"
                       + (f" · yours: «{yours[0]}»" if len(yours) == 1 else " · yours: kept above")),
                f"    the same? the acceptance stands · it differs → a return: el todo reopen {where} --by {who} \"now: what differs\"")
    for it, pr, r in differs:  # two records compared word for word, the meaning is the acceptor's — shown, not refused
        out.warn(f"{it.ref}: the doer's run came out «{_outcome(pr)}», yours «{_outcome(r)}» — a result that differs "
                 f"is a return: el todo reopen {it.ref} --by {who} {_quoted('now: ' + _outcome(r))} (the same thing in other words? "
                 f"then the acceptance stands)")
    return out


def _cancelled_refusal(items: List[grammar.Item], action: str) -> None:
    """F25: a cancelled sub-item ended with its reason — nothing was done, so nothing is accepted or briefed."""
    gone = [it for it in items if it.cancelled]
    if gone:
        raise StoreError(f"{gone[0].ref} is cancelled ({gone[0].cancel_reason}) — nothing was done, nothing to {action}; "
                         f"its reason is the record", 4)


def _unwrap_quote(text: str) -> str:
    """One quote pair that wraps the WHOLE text is taken off — el adds its own. `«yes» and «no»` is two phrases, not a
    wrapper, and stays as typed (the Codex review, 2026-09-29)."""
    for a, b in (("«", "»"), ("“", "”"), ('"', '"'), ("'", "'")):
        if len(text) < 2 or not (text.startswith(a) and text.endswith(b)):
            continue
        inner = text[1:-1]
        if a == b:
            return text if a in inner else inner.strip()
        depth = 0
        for ch in inner:
            depth += (ch == a) - (ch == b)
            if depth < 0:  # the first quote closed before the end: separate phrases
                return text
        return inner.strip() if depth == 0 else text
    return text


def _outcome(run: str) -> str:
    """What came out, the part after the arrow of `command → outcome`."""
    return " ".join(run.split("→", 1)[1].split()) if "→" in run else ""


def _outcome_key(run: str) -> str:
    """The outcome as compared: case and spaces aside — «PASS, 12 checks» and «PASS,12checks» are one result (a report,
    2026-10-31: el called them different and the root reopened a passed item). Words and numbers still decide."""
    return "".join(_outcome(run).casefold().split())


def _not_run(run: str) -> bool:
    """`command → not run: why` — the acceptor's honest «could not run it here»."""
    return _outcome(run).startswith("not run")


def _one_run(run: str) -> bool:
    """One command → one outcome. A line with several arrows holds several runs (a fifth of the live run proofs,
    2026-10-12: «unittest → 1055 OK; py_compile → OK») — which outcome answers which command, el does not split."""
    return run.replace("->", "→").count("→") == 1


def _words(run: str) -> str:
    """A run as compared word for word: one arrow form, one space, one case."""
    return " ".join(run.replace("->", "→").split()).casefold()


def _rerun_forms(runs: List[str], proofs: List[str] = ()) -> List[str]:
    """`--run "command → what came out now"`, as accept and reopen both take it. Words without an arrow are either the
    command or what came out — el does not know which, but it knows the doer's commands (two live reports, 2026-10-17 and
    10-19, 24 such refusals in two sessions: acceptors wrote what came out — «25 suites/399 tests; compile 0» — and the
    refusal glued «→ <outcome now>» to it as if it were the command). Both readings are printed, the doer's command in
    the first; with several commands, one --run each."""
    runs = [" ".join(r.replace("->", "→").split()) for r in runs]
    cmds = list(dict.fromkeys(p.split("→")[0].strip() for p in proofs if _one_run(p)))
    for r in runs:
        if "→" in r:
            continue
        if len(cmds) == 1:
            reading = (f"«{r}» has no → — what came out? the doer's command goes before it: --run {_quoted(cmds[0] + ' → ' + r)} "
                       f"· the command? what came out goes after it: --run {_quoted(r + ' → <what came out now>')}")
        elif cmds:
            reading = (f"«{r}» has no → — the doer's run proofs hold {len(cmds)} commands, one --run each with what came out "
                       f"now: " + " ".join(f"--run {_quoted(c + ' → <what came out now>')}" for c in cmds))
        else:
            reading = f"--run {_quoted(r + ' → <what came out now>')}"
        raise StoreError(f"--run takes the command and what came out now, joined by → or ->: {reading} (could not run one: "
                         f"--run \"<command> → not run: why\")", 2)
    return runs


def _rerun_body(reruns: List[str]) -> str:
    """The re-runs as body lines of the verdict's DECISION, every one of them: short ones share a line (` · `), a long
    one wraps (Codex review, 2026-10-11: «four shown, +1 more» lost the fifth re-run's words — a kept count is not a kept
    re-run). What does not fit the event is refused by `_verdict_fits`, with a door."""
    lines, cur = [], ""
    for r in reruns:
        if cur and len(cur) + 3 + len(r) <= BODY_WRAP - len("re-run: "):
            cur += " · " + r
        else:
            if cur:
                lines.append(cur)
            cur = r
    if cur:
        lines.append(cur)
    return "".join(f"\nre-run: {ln}" for ln in lines)


def _quoted(s: str) -> str:
    """A shell word for `s` that a printed command carries as is: double quotes where nothing in it is special to the
    shell, else single quotes with a `'` kept as typed (the owner's rule: a ready command works as printed)."""
    if not any(c in s for c in '"$`\\!'):
        return f'"{s}"'
    return _sh(s)


def _case_opt(case: Path) -> str:
    """`--case <case>` for a printed command: the case's path under .cases/ — one name may live under two parents, and
    `.cases/<name>` names a top case exactly when a nested one shares its name; `.` for the project case itself; a word
    the shell and argparse take back intact (Codex review, 2026-10-11: a ready command printed `--case child` and met
    «names several cases»; a name with a space split in two)."""
    case = case.resolve()  # find_root resolves (/var is /private/var on macOS): compare like with like
    try:
        root = store.find_root(case)
    except StoreError:
        root = None
    if root is None:
        sel = case.name
    elif _is_project(case):
        sel = "."
    else:
        sel = case.relative_to(root).as_posix() if case.is_relative_to(root) else case.name
        if "/" not in sel and sum(c.name == case.name for c in store.all_cases(root)) > 1:
            sel = f".cases/{sel}"
    word = sel if re.fullmatch(r"[\w.@+/-]+", sel) else _quoted(sel)
    return f"--case={word}" if sel.startswith("-") else f"--case {word}"


def _run_slot(proof: str, outcome: str = "<what came out now>") -> str:
    """` --run "<command> → <outcome>"` for a run proof, quoted so the line works in a shell — or a placeholder that says
    which command, when the command's own quotes leave no safe quoting (Codex review, 2026-10-11: `python3 -c "print(1)"`
    printed inside double quotes broke the brief's verdict line)."""
    if not _one_run(proof):  # several runs in one line: its first command is not the proof (feedback 2026-10-12)
        return f" --run {_quoted(f'<each command it holds> → {outcome}')}"
    cmd = proof.split("→")[0].strip()
    return f" --run {_quoted(f'{cmd} → {outcome}')}"


def _body_lines(para: str) -> int:
    """How many body lines one paragraph of an event takes, wrapped as _render_event wraps it."""
    return max(1, len(_wrap(para)))


VERDICT_WORD = 24  # the longest word the budget holds for: a longer path or hash wraps sooner


def _verdict_budget(ref: str, n_runs: int) -> int:
    """How many chars of words a verdict on `ref` is sure to hold beside `n_runs` re-runs, each a body line of its own; -1
    when the re-runs alone take every body line. A lower bound, not a sample (Codex, rounds 1–2, 2026-10-20: a rendered
    sample plus a margin promised 196 where words of other widths fit 160): the longest head a verdict can carry, and each
    line counted as 160 less one long word — a line breaks at a space, so it holds at least that much of words no longer."""
    free = grammar.EVENT_BODY_LINES - n_runs
    if free < 0:
        return -1
    longest = lambda words: max((w[1] for w in words), key=len)
    head = f"принято {ref}: {'x' * 24} · {longest(SESSION_WORDS.values())} · модель приёмщика не названа — "
    headline = grammar.EVENT_WARN_CHARS - len("DECISION") - 5 - len(head) - VERDICT_WORD
    return max(0, headline) + free * (BODY_WRAP - VERDICT_WORD)


def _verdict_fits(event: str, words: str, reruns: List[str]) -> None:
    """A verdict too long for one event is refused with its budget in numbers, in the acceptor's own terms (feedback
    2026-10-11: «put the story into the phase file» sent a second hand, whose brief allows one verdict, to edit the doer's
    phase; then a «ready» command that still had to be rewritten, and a new file the acceptor may not write): how much of
    the words fits beside the re-runs — measured by rendering — and how many lines the re-runs take. No command is
    printed: the words are the acceptor's to shorten."""
    def fits(n: int) -> bool:
        try:
            _render_event("DECISION", event.replace(words, words[:n], 1))
            return True
        except TooLong:
            return False

    if fits(len(words)):
        return
    taken = sum(_body_lines(ln) for ln in _rerun_body(reruns).split("\n")[1:])
    if not fits(0):  # the re-runs alone overflow the event: no wording of the verdict can help
        raise StoreError(f"the verdict does not fit one journal event (F7): its {len(reruns)} re-run(s) take {taken} body "
                         f"lines of {grammar.EVENT_BODY_LINES} — nothing was written. Give each --run as the command and what "
                         f"came out in a few words: a line holds {BODY_WRAP - len('re-run: ')} chars, short re-runs share one; "
                         f"the full output stays where it lies (a log, a file) — name it in the words", 3)
    lo, hi = 0, len(words)
    while lo < hi:  # the longest prefix of the words that still renders
        mid = (lo + hi + 1) // 2
        lo, hi = (mid, hi) if fits(mid) else (lo, mid - 1)
    raise StoreError(f"the verdict does not fit one journal event (F7): {len(words)} chars of words, {lo} fit"
                     + (f" beside {len(reruns)} re-run(s) on {taken} body line(s)" if reruns else "")
                     + " — nothing was written. The same call with the words shortened: keep what decides it (what is "
                     "missing or what you compared, the counts); each re-run goes as its own --run, not into the words; a "
                     "longer comparison — a file of the case named in the words, where your brief lets you write one", 3)


def _reruns(ref: str, who: str, proofs: List[str], runs: List[str]) -> List[str]:
    """The second hand re-runs every `run:` proof and says what came out now (the owner's word, 2026-09-25: «the agent is
    the second hand — it runs the commands and says it worked»). el runs nothing itself (2026-09-22): it asks, one `--run`
    per proof, and records what was said — `→ not run: why` is an honest answer, counted as not re-run."""
    runs = _rerun_forms(runs, proofs)
    if who == "owner" or len(runs) >= len(proofs):
        return runs
    missing = proofs[len(runs):]  # the re-runs given stay in the command: printed without them, it met this refusal again
    shown = ("".join(f" --run {_quoted(r)}" for r in runs) + "".join(_run_slot(p) for p in missing)).strip()
    raise StoreError(f"{ref} stands on {len(proofs)} run proof(s): {' · '.join(f'«{p}»' for p in proofs)} — the second hand re-runs each and says what "
                     f"came out now: el todo accept {ref} --by {who} {shown} \"what you checked\" (could not run one: "
                     f"--run \"<command> → not run: why\"; the owner's word needs none: --by owner)", 2)


def _context_goal(readme_body: str) -> str:
    """The case goal in the owner's words: the first Context line that is not a case rule."""
    parsed = grammar.parse_readme(readme_body)
    for ln in parsed.sections.get("Context", []) if not parsed.errors else []:
        t = ln.strip()
        if t and not t.startswith("- rule:"):
            return t[2:].strip() if t.startswith("- ") else t
    return ""


# How a document of the case is judged (the polygon, 2026-10-09, accept-arms-1009: a live digest with a parked result
# written up as a shipped feature — the brief that judged by the item's words caught it 1 time of 3 when the item was
# worded weakly, the acceptor that first wrote down from the sources what was closed caught it 3 of 3 under either
# wording; «re-run every run» on a document sent acceptors re-running the sources' experiments for twenty minutes).
# Rereading a document checks what is in it; what it lost is seen only by deriving it again from the sources. On the
# question the item asks (2026-10-10, a control wave: a correct digest of one feature was returned 3 of 3 by acceptors
# who listed every closed path of the campaign journal it came from — fifteen paths of other questions «missing»). And a
# condition as the source states it (the re-audit of 2026-10-10: asked for «the condition for returning to each», a
# rewriter supplied conditions the source never gave — «prefill > 4–6 s» for a path closed for another reason).
DOCUMENT_PROTOCOL = (
    "  1. BEFORE you open it, open its sources — the files and refs the case goal, the phase, the item, its notes and the "
    "inputs above name — and write down yourself, on the question this item and the case goal ask: every path that was "
    "tried and closed on it, with its numbers; the condition for returning to each, as the source states it — none stated "
    "is «not stated», never one supplied; the final status of the work (parked · shipped · reverted · open); the bars it "
    "was held to. A source wider than the question (a campaign's journal) is read for this question: the paths of its "
    "other questions are not missing here.",
    "  2. Read what the sources recorded — do not re-run their experiments: the record is what the document is held to.",
    "  3. Only then open the document and compare: what of your list is missing, what differs, what the document says "
    "that the sources do not — a return condition or a status the source never gave is that too.",
    "  4. Your verdict text carries both counts — «sources: N closed paths · document: M · missing: …». Anything missing, "
    "different or unsupported → return it, naming what exactly. Everything there → accept, saying what you compared.",
    # a bound on «missing» (feedback 2026-12-07: an acceptor of another engine returned one item six times — by the sixth
    # its own count said «missing 0», and it returned for source details the document did not repeat)
    "  5. Missing means missing from your list: a detail the source holds and the document does not repeat is a return only "
    "when leaving it out makes a statement false or changes a path, its return condition or the status — the document "
    "is held to the question, not to the length of its source.")


def _brief_path(case: Path, proof: str) -> str:
    """A file proof as a path from the project folder — where the acceptor stands."""
    path = (case / _link_path(proof)).resolve()
    try:
        return str(path.relative_to(_project_root(case).resolve()))
    except ValueError:
        return str(path)


def _proof_for_brief(case: Path, kind: str, proof: str) -> str:
    """A proof as the acceptor meets it: a file by its path from the project folder, the rest as recorded."""
    if kind == "file":
        return f"file: {_brief_path(case, proof)}  (open it)"
    if kind == "run":
        if not _one_run(proof):  # which outcome is whose el does not split — the acceptor re-runs each command it holds
            return f"run: {proof}  (several runs in one line — re-run each, one --run per command; el keeps every one)"
        return f"run: {proof}  (re-run it and bring what came out now — el recorded it, nobody repeated it)"
    if kind == "ref":
        return f"ref: {proof}  (follow it if you can reach it)"
    return "owner  (the owner's word — ask the owner if it matters)"


def todo_brief(case: Path, ref: str, sample: Optional[int] = None) -> Outcome:
    """`el todo brief N.M` — the prompt for a FRESH session that accepts or returns the item (F23; the owner's word,
    2026-09-25: «no second agent here? print the prompt I paste into a new chat»). Drawn from the case, never typed:
    the case goal, the phase goal, the item with the owner's `why`, the promise written before the work (`expect`),
    what the doer says came out, the proofs as paths from the project folder, the inputs it rests on, and the two
    verdict commands. el prints; the owner or the agent's harness decides who runs it. Read-only."""
    out = Outcome()
    todo = _todo(case, out)
    phase, items = _select_items(todo, ref, case)
    spot = ""
    if sample is not None:
        items, spot = _spot_pick(case, phase, items, sample, out)
    _cancelled_refusal(items, "brief")
    open_ = [it for it in items if not it.done]
    if open_:
        raise StoreError(f"{_refs(phase, open_)} is open — a brief is for accepting done work; the doer ends it first: "
                         f"el todo done {open_[0].ref} <kind> \"what came out\"", 4)
    project = _project_root(case)
    readme_body = _readme_text(case)
    by_ref = {f"{it.ref}": it for it in _all_items(todo)}
    by_ref.update(_done_in_closed(case, todo, [r for it in items for r in it.after if r not in by_ref]))  # the inputs it rests on
    name = case.name
    # which hand is reading (the polygon, 2026-10-07: a fresh Haiku session ran `el todo brief`, read «for a FRESH
    # session, paste it», took the paste for someone else's job and left eleven items to «a separate session» — itself)
    mine = session_id()
    doers = {_sign_parse(it.done_by)[2] for it in items if it.done_by} - {""}
    if mine and doers and mine not in doers:
        reader = (f"done in session {', '.join(sorted(doers))}, you are another — this brief is YOUR task: do what is below "
                  f"the line yourself, then run one verdict.")
    elif mine and doers == {mine}:
        reader = ("done in this session — not yours to judge: paste everything below the line to a FRESH hand — a subagent "
                  "with a clean context (it answers --by subagent) or the next session.")
    else:
        reader = ("for a FRESH hand: another session, another agent, or a subagent with a clean context — paste everything "
                  "below the line.")
    out.say(f"brief · acceptance of {_refs(phase, items)} — {reader}", "---",
            "You accept or return work done in an Elephant case. You were not in the session that did it: judge by the things, "
            "not by the words.", *([spot] if spot else []),
            f"project folder: {project}  ·  case: {os.path.relpath(case, project)}")
    goal = _context_goal(readme_body)
    if goal:
        out.say(Stored(f"case goal (the owner's words): {goal}"))
    pgoal = _phase_goal(case, phase)
    out.say(Stored(f"phase {phase.n} {phase.name}: {pgoal or phase.summary or '(no goal)'}"))
    changed = _changed_proofs(case, todo, [phase])  # once for the brief, not once per item
    for it in items:
        out.say(Stored(f"item {it.ref}: {it.text}"))
        if it.why:
            out.say(Stored(f"  why (the owner's words): {it.why}"))
        out.say(*_stored(*(f"  note: {n}" for n in it.notes)))
        anchor = "`why`" if it.why else "the item text and the phase goal"
        out.say(Stored(f"  expected before the work: {it.expect}" if it.expect else f"  expected before the work: (nothing was written — hold it to {anchor})"))
        out.say(Stored(f"  the doer says came out: {it.result or '(no words)'}"))
        if it.evidence:
            out.say("  proofs:", *_stored(*(f"    - {_proof_for_brief(case, k, pr)}" for k, pr in it.evidence)))  # as recorded
            out.say(*(f"  ⚠ {c[2]} changed since done (#{c[3]} → now {c[4]}) — the doer records this version before you accept: "
                      f"el todo done {it.ref} {_file_arg(c[2], case)} \"…\" · {_copy_door(case, it.ref, c[2], c[3], acceptor=True)[0]}"
                      for c in changed if c[1] is it))
            out.say(*(f"  ⚠ {g[2]} is gone (done against #{g[3]}) — nothing to accept until the doer moves the proof: "
                      f"{_gone_moves(case, it.ref, g[2], g[3], acceptor=True)}" for g in _gone_proofs(case, todo, [phase]) if g[1] is it))
        else:
            out.say("  proofs: none recorded")
        for r in it.after:
            pre = by_ref.get(r)
            if pre is not None:
                proofs = " · ".join(f"{k} {pr}".strip() for k, pr in pre.evidence) or (pre.result or "")
                out.say(Stored(f"  rests on {r} {'✓' if pre.done else 'open'} «{order._short(pre.text, 60)}»" + (f" — {proofs}" if proofs else "")))
        parent = _parent_of(phase, it)
        if parent is not None:  # F25: a sub-item is a step of the item above — the brief says of what
            out.say(Stored(f"  a sub-item of {parent.ref}: {parent.text}" + (f" (why: {parent.why})" if parent.why else "")))
        if it.subs:  # F25: how the answer was reached — each path with its end; the closed ones are part of the proof
            out.say(f"  reached through its sub-items ({_sub_tally(it)[len(grammar.TALLY_SUFFIX):]}):",
                    *_stored(*(f"    - {s.ref} {'✓' if s.done else '✗ cancelled: ' + s.cancel_reason if s.cancelled else 'open'} «{s.text}»"
                               + (f" — fact: {s.fact}" if s.done and s.fact else "") + (f" — accepted: {s.accepted}" if s.accepted else "")
                               for s in it.subs)))  # the sub-items' words, facts and verdicts as stored (Codex, round 7)
    with_doc = [it for it in items if any(k == "file" and _case_markdown(pr) for k, pr in it.evidence)]
    plain = [it for it in items if it not in with_doc]
    # each item is judged by its own kind of proof: a range with one document keeps the ordinary steps for the rest
    # (Codex, 2026-10-10: the whole range lost «hold it to why and to what was expected»)
    whom = lambda its: f" {_refs(phase, its)}" if with_doc and plain else ""
    if with_doc:  # a document of the case is held to its sources, derived first (the polygon, accept-arms-1009)
        docs = list(dict.fromkeys(_brief_path(case, pr) for it in with_doc for k, pr in it.evidence if k == "file" and _case_markdown(pr)))
        out.say(f"How to judge{whom(with_doc)} — {', '.join(docs)} {'is a document' if len(docs) == 1 else 'are documents'} "
                f"written in the case: what it says is held to its sources, not to its own words. In this order:",
                *DOCUMENT_PROTOCOL)
        if any(not (k == "file" and _case_markdown(pr)) for it in with_doc for k, pr in it.evidence):
            out.say("  6. The other proofs: open every file, re-run every run you safely can, follow every ref you can reach — "
                    "and say which you could not.")
    if plain:
        out.say(f"How to judge{whom(plain)}:",
                "  1. Open every file, re-run every run you safely can, follow every ref you can reach — and say which you could not.",
                "  2. Hold the result to `why` and to what was expected before the work — not to the doer's words. Words that "
                "repeat the owner's words prove nothing.",
                "  3. Something `why` or the expectation needs is missing, wrong or unproved → return it, naming what exactly; "
                "what they do not ask for is no return. It does what `why` asks and the proofs show it → accept, saying what "
                "you checked.")
    out.say("Verdict — run ONE per item from the project folder:")
    # the words' budget of each item's verdict, counted beside its own re-runs (five live reports, 2026-10-16…19, fifteen
    # refusals in one session: the brief said «about 950 chars for the words and every --run together», and beside four
    # re-runs 236 fit — each re-run takes a body line of its own)
    def budget(it) -> str:
        n = sum(1 for k, _ in it.evidence if k == "run")
        b = _verdict_budget(it.ref, n)
        return (f"{it.ref} up to {b} chars" if b >= 0 else
                f"{it.ref}: its {n} run proofs take more lines than one event has — short re-runs share a line")
    budgets = " · ".join(budget(it) for it in items)
    VERDICT_SIZE = (f"  (one verdict is one journal event — a headline and {grammar.EVENT_BODY_LINES} body lines; each --run "
                    f"takes a body line of {BODY_WRAP - len('re-run: ')} chars, short ones share one. The words of the verdict, "
                    f"beside the item's re-runs each on one line, words up to {VERDICT_WORD} chars (a link is one word): {budgets} — a --run longer than "
                    f"a line takes {BODY_WRAP} of them; longer words — keep them in a file and name the file in the words)")
    # the hand stays a slot: the brief printed in the doer's session goes to a subagent or to the next session, and el
    # cannot tell which will read it — the refusal can, it knows the session running the verdict
    for it in items:
        reruns = "".join(_run_slot(pr) for k, pr in it.evidence if k == "run")
        out.say(f"  el {_case_opt(case)} todo accept {it.ref} --by <you: codex|claude|gemini|subagent>{reruns} \"what you checked and how\"",
                f"  el {_case_opt(case)} todo reopen {it.ref} --by <you>{reruns} \"what is missing or wrong\"")
    out.say(VERDICT_SIZE)
    if mine and doers == {mine}:  # the reader will be a subagent of this session: its mind is not the session's signature
        out.say("A subagent of the doer's session: put your own model before the verdict — EL_MODEL='<your model>' el … todo "
                "accept … — the name with its version, as 'Sonnet 5.5' (a family alone is recorded as no model); the "
                "session's signature is the doer's, not yours.")
    if any(k == "run" for it in items for k, _ in it.evidence):
        several = any(k == "run" and not _one_run(pr) for it in items for k, pr in it.evidence)
        out.say("Every run proof is re-run by you: one --run per proof with what came out now"
                + ("; a proof holding several runs in one line — one --run per command it holds" if several else "")
                + "; could not run one — --run \"<command> → not run: why\". A result that differs is a return, not an acceptance. "
                "A run that does not repeat from what is written here (a folder, a setting, an input the doer did not name — "
                "the notes say `to re-run:`) is a finding too: return it naming what was missing.")
    out.say("No `el` where you run? Give the owner the verdict and the reason — the owner records it.")
    return out


def _spot_pick(case: Path, phase: grammar.Phase, items: List[grammar.Item], k: int, out: Outcome):
    """`el todo brief N.A-N.B --sample k`: k done items of the range picked at random and written in the journal; while any
    of the last sample of the phase waits for its verdict, the same sample is printed again — no re-roll to an easy one."""
    if k < 1:
        raise StoreError("--sample takes how many to pick, 1 or more: el todo brief N.A-N.B --sample 6", 2)
    journal = _journal(case)
    samples = _spot_samples(journal, phase.n)
    by_ref = {it.ref: it for it in phase.items}
    if samples:
        refs, total, verdicts = samples[-1]
        waiting = [r for r in refs if r not in verdicts]
        if waiting:  # the same sample, its judged picks said as judged; a pick back in work waits for its done
            ready = [by_ref[r] for r in waiting if r in by_ref and by_ref[r].done]
            in_work = [r for r in waiting if not (r in by_ref and by_ref[r].done)]
            said = "; ".join(f"{r} {v}" for r, v in verdicts.items())
            head = (f"SPOT CHECK — el picked these {len(refs)} of {total} done items at random ({', '.join(refs)}); the doer "
                    f"could not choose them. This sample waits for its verdicts" + (f" (judged: {said})" if said else "")
                    + (f"; back in work, judged after its done: {', '.join(in_work)}" if in_work else "")
                    + ". Judge each below: accept confirms, reopen returns. Another engine is the strongest hand.")
            if not ready:
                raise StoreError(f"{head} — nothing of the sample is done to judge now", 4)
            return ready, head
    pool = list({it.ref: it for it in items if it.done and not it.cancelled and not it.k}.values())
    if not pool:
        raise StoreError(f"nothing done in {_refs(phase, items) or 'the range'} to spot-check — a spot check picks among done "
                         f"items (not sub-items: a sub-item is a step its item's judge sees)", 4)
    picked = sorted(random.SystemRandom().sample(pool, min(k, len(pool))), key=lambda it: (it.m, it.k))
    refs = [it.ref for it in picked]
    out.lines += log(case, "DECISION", f"выборочная проверка фазы {phase.n}: {', '.join(refs)} — {len(picked)} из {len(pool)} "
                                      f"сделанных, выбрал el случайно; проверяет другая рука", f"p{phase.n}").lines
    return picked, (f"SPOT CHECK — el picked these {len(picked)} of {len(pool)} done items at random ({', '.join(refs)}); the "
                    f"doer could not choose them. Judge each: accept confirms, reopen returns — the count rises as how far the "
                    f"rest can be trusted. Another engine is the strongest hand.")


def _returns(journal: Optional[grammar.Journal]) -> Dict[str, List[str]]:
    """item → the reasons it was sent back (`DECISION · N.M возвращён в работу — …`), newest first."""
    found: Dict[str, List[str]] = {}
    for ev in (journal.newest_first() if journal is not None else []):
        m = RETURN_RE.match(ev.text) if ev.type == "DECISION" else None
        if m:
            for r in re.findall(grammar.ITEM_REF, m.group(1)):
                found.setdefault(r, []).append(ev.text[m.end():])
    return found


def _stalled_lines(todo: grammar.Todo, journal: Optional[grammar.Journal]) -> List[str]:
    """Order (F23): an open item sent back STALL_RETURNS times or more is stuck — ART stalled such a task instead of
    letting it loop. Every exit is honest: finish it, cut it smaller, or cancel it with the reason."""
    counts = _returns(journal)
    lines = []
    for p in todo.phases:
        if p.done:
            continue
        for it in grammar.flat(p.items):
            ref = f"{it.ref}"
            k = len(counts.get(ref, []))
            if not it.done and k >= STALL_RETURNS:
                lines.append(f"{ref} returned {k} times — stuck: cut it into smaller items (el todo add {p.n} \"…\" · el todo note {ref} \"…\") "
                             f"· or cancel it with the reason: el todo cancel {ref} \"why\" · or finish it: el todo done {ref} <kind> \"…\"; "
                             f"the reasons: el todo show {ref}")
    return lines


LATER_BOUNDARIES = 3  # three closes passed it by: take it or let it go (F24) — shown, never refused


def _thread_line(case: Path, todo: grammar.Todo, readme_body: str, order_lines: Optional[List[str]] = None,
                 journal: Optional[grammar.Journal] = None) -> Optional[str]:
    """`thread: goal «…» → phase N Name «goal» → item N.M «…» (why: …) → next: «…»` — the first line of the entry (the
    owner's word, 2026-09-25: an agent with no memory reads everything and must see what is subordinate to what — the big
    goal, the stage, where it stands, what it works on, and that its result moves the goal). Rendered from the case,
    never typed: Context, the phase in flight, its first item one can take (not held, not blocked), the first Order line
    it has not named yet, State `next:`. One vector (a live report, 2026-09-25): the thread led to the item and to `next:`
    while Order below asked to put a debt back first — the agent read two directions; now the debt is a step of the thread."""
    parts = []
    goal = _context_goal(readme_body)
    if goal:
        parts.append(f"goal «{order._short(goal, 70)}»")
    closed = _closed_words(readme_body)
    if closed:  # what came out, and the one door on — not «el done makes it ready» on a case closed already (2026-10-15)
        try:
            name = store.case_arg(case, store.find_root())
        except StoreError:
            name = case.name
        parts.append(f"closed «{order._short(closed, 70)}» — nothing to do here; it goes on: "
                     f"el --case {name} case reopen \"why it goes on\"")
        return "thread: " + " → ".join(parts)
    phase = _flying(case, todo) or todo.current()
    if phase is None:
        ready = _ready_value(readme_body)
        try:  # the owner's case: `done` is the agents' honest end, not a close behind his back (pm-haiku-13, 2026-10-08:
            owners = _owner_closes(store.find_root(), case)  # four sessions wrote «awaits the owner» in next: and never
        except StoreError:  # ran done, reading it as a close without him)
            owners = False
        parts.append(f"ready since {ready.split(' · ', 1)[0]} — awaits the owner's word: el done --by owner \"his words\"" if ready
                     else "no phase yet: el phase open 1 \"Name\" --goal \"…\"" if not todo.phases
                     else "every phase ended: el done \"what came out\" makes it ready — the owner's word closes it" if owners
                     else "every phase ended: el done \"…\"")
    else:
        pgoal = _phase_goal(case, phase) or (phase.summary or "")
        waiting = [p for p in todo.phases if not p.done and p.held_for() == phase.n]  # F26: what this detour paused
        parts.append(f"phase {phase.n} {phase.name}" + (f" «{order._short(pgoal, 60)}»" if pgoal else "")
                     + ("" if _phase_file(case, phase.n, phase.name).exists() else " (planned)")
                     + (f" (a detour: {', '.join(f'{p.n} {p.name}' for p in waiting)} paused for it, resumes when it ends)" if waiting else ""))
        if _awaits_hand(phase):  # its work ended: what is due is the acceptance, then the close — nothing to resume
            due = [it for it in grammar.flat(phase.items) if it.done and not it.accepted]
            try:
                closing = _close_command(case, phase, _journal(case))
            except StoreError:
                closing = f"el phase close {phase.n} \"what came out\" (what it asks: el order)"
            parts.append(f"waits for the second hand: el todo brief {due[0].ref}" if due
                         else f"every item accepted: {closing}")
        elif phase.held:  # paused, and what it was paused for is no longer in flight: the hand puts it back
            parts.append(f"paused for «{order._short(phase.hold_reason, 50)}», nothing in flight: el phase resume {phase.n}")
        blocked = _blocking(case, todo)
        open_items = [it for it in phase.items if not it.done]
        ready = [it for it in open_items if not it.held and f"{it.ref}" not in blocked]
        if ready:
            it = ready[0]
            parts.append(f"item {it.ref} «{order._short(it.text, 60)}»" + (f" (why: «{order._short(it.why, 60)}»)" if it.why else ""))
            if it.subs:  # F25: the step in hand is one level down — the first sub-item one can take, or what the item waits for
                left = it.open_subs()
                take = [s for s in left if not s.held and s.ref not in blocked]
                if take:
                    parts.append(f"sub-item {take[0].ref} «{order._short(take[0].text, 60)}»")
                elif left:
                    parts.append(_waiting_step(phase, left, blocked))
                else:
                    parts.append(f"its sub-items ended: el todo done {it.ref} <kind> \"what came out\"")
        elif phase.items and not open_items:
            unaccepted = [it for it in grammar.flat(phase.items) if it.done and not it.accepted] if _two_hands(readme_body) else []
            parts.append(f"every item ended, {len(unaccepted)} not accepted: el todo brief {unaccepted[0].ref}" if unaccepted
                         else f"every item ended: el phase close {phase.n} \"…\"")
            order_lines = [ln for ln in (order_lines or []) if not ln.startswith(f"phase {phase.n} ")]  # named just now
        elif open_items:
            parts.append(_waiting_step(phase, open_items, blocked, case, todo))
        else:
            parts.append(f"no items: el todo add {phase.n} \"…\"")
    m = re.search(r"^- next: (.+)$", readme_body, re.M)
    behind = _next_behind(readme_body, journal) if m else None
    if behind:  # the Order line «State is behind» is about this very line: said beside it, not as a step of its own
        order_lines = [ln for ln in (order_lines or []) if not ln.startswith("State is behind:")]
    if order_lines:
        more = f" (+{len(order_lines) - 1} more)" if len(order_lines) > 1 else ""
        parts.append(f"first: Order «{order._short(order_lines[0], 70)}»{more}")
    if m:
        words = f"«{order._short(m.group(1).strip(), 70)}»"
        parts.append(f"next, written before {behind}: {words} — still the step? el readme set next \"…\" "
                     f"· still true as it stands: el readme touch" if behind else f"next: {words}")
    return "thread: " + " → ".join(parts) if parts else None


def _next_behind(readme_body: str, journal: Optional[grammar.Journal]) -> Optional[str]:
    """What landed after the State was last confirmed, said beside `next:` (the radio with Codex, #178, 2026-11-09: the
    recitation ended with a `next:` written before 16 RESULTs — a step done four hours ago — while Order said «State is
    behind» as a step of its own, cut before its door; the agent took the last step of the thread). `next:` is the
    agent's words: el does not judge whether they are still the step, it says how old they are and the door."""
    key = order.anchor(readme_body)
    if journal is None or key is None:
        return None
    _, r, p, s = order.stale(journal, key)
    what = [x for x in (f"{r} RESULT" if r else "", f"{p} PHASE" if p else "",
                        f"{s} accepted, sent back or cancelled" if s else "") if x]
    return f"{', '.join(what)} (as of {key[0]} {key[1]})" if what else None


def _waits_only(case: Path, todo: grammar.Todo, p: grammar.Phase,
                blocking: Optional[Dict[str, List[Tuple[str, str]]]] = None) -> Optional[List[grammar.Item]]:
    """The open items of phase P when each of them only waits — held, or after something not done — so nothing in P can
    be worked now; [] when every item ended; None when something can be taken (or P is closed or empty)."""
    if p.done or not p.items:
        return None
    left = [it for it in p.items if not it.done]
    if not left:
        return []
    blocking = _blocking(case, todo) if blocking is None else blocking
    return left if all(it.held or f"{it.ref}" in blocking for it in left) else None


def _runs_later(case: Path, todo: grammar.Todo, p: grammar.Phase, n: int) -> bool:
    """Phase N has not run and comes after P: planned (no file yet), and P is open or N comes after it in order."""
    q = todo.phase(n)
    return (q is not None and not q.done and q.n != p.n and not _phase_file(case, q.n, q.name).exists()
            and (_phase_file(case, p.n, p.name).exists() or q.n > p.n))


def _inspector_doors(case: Path, todo: grammar.Todo, p: grammar.Phase, it: grammar.Item, short: bool = False) -> str:
    """The inspector rule (the owner's word, 2026-11-09: «like building a house: we built what we could; the inspector
    came and said do this and this; a crew was sent, finished it, and we moved on»): a phase promises what it can prove
    now and closes on it. A check that comes later is not a wait of this phase — it is an item of the phase where it
    happens; one someone else makes, or a repeat that may come, returns as a new phase when it comes. No new state:
    move, cancel and close are the doors (a Codex long case, 2026-11-09: 20 phases paused, 11 with every item done and
    accepted, waiting for an acceptance elsewhere; one paused 29 times in a day for a repeat that may come)."""
    ref = f"{it.ref}"
    planned = sorted(q.n for q in todo.phases if _runs_later(case, todo, p, q.n))
    target = next((int(r.split(".")[0]) for r in it.after
                   if re.fullmatch(r"\d+\.\d+(?:\.\d+)?", r) and int(r.split(".")[0]) in planned), None)
    move = (f"el todo move {ref} {target}" if target is not None
            else f"el todo move {ref} <phase> (planned: {', '.join(map(str, planned[:4]))}{' …' if len(planned) > 4 else ''})"
            if planned else "")
    cancel = f"el todo cancel {ref} \"…\""
    if short:
        return " · ".join(x for x in (move, cancel) if x)
    if not move:
        return f"a check someone else makes, or a repeat that may come, returns as a new phase when it comes: {cancel}"
    return (f"a check that comes later is an item of the phase where it happens: {move} · one someone else makes, or a "
            f"repeat that may come, returns as a new phase when it comes: {cancel}")


def _inspector_line(case: Path, todo: grammar.Todo, p: grammar.Phase, journal: Optional[grammar.Journal] = None,
                    blocking: Optional[Dict[str, List[Tuple[str, str]]]] = None) -> Optional[str]:
    """Said where a phase is left with nothing but waiting — a pause, a hold, a return from a detour: the way to close
    on what it proved. None when something in it can be worked, or its acceptance is due (that wait has its own line)."""
    waiting = _waits_only(case, todo, p, blocking)
    if waiting is None or _hand_due(p, _case_two_hands(case)):
        return None
    if not waiting:
        close = _close_command(case, p, journal if journal is not None else _journal(case))
        return (f"the inspector rule: every item of phase {p.n} ended — a check that comes later is not a wait of this "
                f"phase; close it on what it proved: {close} — what a later check finds returns as a new phase (el help phases)")
    more = f" +{len(waiting) - 1} more" if len(waiting) > 1 else ""
    return (f"the inspector rule: phase {p.n} has nothing left but waiting ({waiting[0].ref}{more}) — it closes on what it "
            f"proved: {_inspector_doors(case, todo, p, waiting[0])} (el help phases)")


def _waiting_step(phase: grammar.Phase, open_items: List[grammar.Item], blocked: Dict[str, List[Tuple[str, str]]],
                  case: Optional[Path] = None, todo: Optional[grammar.Todo] = None) -> str:
    """The thread's step when no open item can be taken: WHAT the phase waits for, with the move that ends the wait
    (feedback 2026-09-30: an item waiting for another team's ticket was left `[ ]`, reading «do me now», because the
    thread said «held or blocked: see unblocked:» — and `unblocked:` never lists either, so the pointer led nowhere).
    Given the case (items of the phase, not sub-items), the step also names the inspector rule: a phase left with
    nothing but waiting closes on what it proved (the owner's word, 2026-11-09) — and an item after an item of a phase
    that has not run is not told «finish that first»: that work comes later by its nature."""
    inspector = case is not None and todo is not None
    held = [it for it in open_items if it.held]
    if held:
        it = held[0]
        more = f" (+{len(held) - 1} more held)" if len(held) > 1 else ""
        why = f" «{order._short(it.hold_reason, 60)}»" if it.hold_reason else ""
        check = f" — is it over? «{it.hold_check}»" if it.hold_check else ""  # the agent's words: it runs them, el never (L4)
        tail = (f" · or close on what it proved: {_inspector_doors(case, todo, phase, it, short=True)} (the inspector rule "
                f"— el help phases)" if inspector else "")
        return f"waiting: {it.ref}{why}{more}{check} — it came: el todo resume {it.ref}{tail}"
    ref = next(f"{it.ref}" for it in open_items if f"{it.ref}" in blocked)
    on = ", ".join(r + ("" if st == "open" else f" ({st})") for r, st in blocked[ref])
    later = sorted({int(r.split(".")[0]) for r, st in blocked[ref] if st == "open" and re.fullmatch(r"\d+\.\d+(?:\.\d+)?", r)
                    and inspector and _runs_later(case, todo, phase, int(r.split(".")[0]))})
    if later:
        it = next(x for x in open_items if f"{x.ref}" == ref)
        return (f"blocked: {ref} after {on} — phase {', '.join(map(str, later))} has not run, it comes later: "
                f"{_inspector_doors(case, todo, phase, it, short=True)} (the inspector rule — el help phases) "
                f"· or rewire: el todo after {ref} none")
    return f"blocked: {ref} after {on} — finish that first, or rewire: el todo after {ref} none"


def _later_lines(todo: grammar.Todo, journal: Optional[grammar.Journal]) -> List[str]:
    """Order (F24): a thought in the general list has a moment of return — every phase boundary; one that lay through
    LATER_BOUNDARIES closes is asked about by name (the owner's word, 2026-09-25; the old fear, 2026-09-15: «a backlog
    eats thoughts» — here every boundary is a return, and the counter says which thought was never taken)."""
    if journal is None or not todo.later:
        return []
    closes = [e.date for e in journal.entries for ev in e.events if ev.type == "PHASE" and "закрыта" in ev.text]
    lines = []
    for it in todo.later:
        k = sum(1 for d in closes if it.since and d > it.since)
        if k >= LATER_BOUNDARIES:
            lines.append(f"L{it.m} «{order._short(it.text, 50)}» lay through {k} phase closes — take it into a phase: el todo move L{it.m} N "
                         f"· or cancel it with the reason: el todo cancel L{it.m} \"why\" — a check made elsewhere, or a repeat "
                         f"that may come, returns as a new phase when it comes (the inspector rule — el help later)")
    return lines


def _later_boundary_line(todo: grammar.Todo) -> Optional[str]:
    """Said at `phase close` — the boundary is the moment the general list is looked at (F24)."""
    if not todo.later:
        return None
    first = todo.later[0].m
    shown = ", ".join(f"L{it.m} «{order._short(it.text, 40)}»" for it in todo.later[:5]) + (f" … +{len(todo.later) - 5}" if len(todo.later) > 5 else "")
    return (f"general list (Later) — {len(todo.later)} line(s) wait for this boundary: {shown} → into the next phase: "
            f"el todo move L{first} N · not needed: el todo cancel L{first} \"why\" · kept: it counts the boundaries it lies through")


def _two_hands(readme_body: str) -> bool:
    """The case rule «two hands» — a Context line `- rule: two hands …` (opt-in, like «items link their material»):
    here a fresh session accepts every done item of a running phase, and the owner agrees each phase's scope."""
    return grammar.two_hands(readme_body)


def _unaccepted_lines(case: Path, todo: grammar.Todo, readme_body: str) -> List[str]:
    if not _two_hands(readme_body):
        return []
    items = [it for p in _running_phases(case, todo) if any(not it.done for it in p.items)  # a finished phase: its own line
             for it in grammar.flat(p.items) if it.done and not it.accepted]
    if not items:
        return []
    first = f"{items[0].ref}"
    shown = ", ".join(f"{it.ref}" for it in items[:6]) + (f" … +{len(items) - 6}" if len(items) > 6 else "")
    same = [it for it in items if it.n == items[0].n]
    span = _accept_span(todo, items)
    many = f"; many at once: el todo accept {span} --by owner \"…\"" if len(same) > 1 else ""
    return [f"{len(items)} done item(s) not accepted — {shown} → a fresh session accepts or returns: el todo brief {first} "
            f"(this case's rule: two hands; the owner's word instead: el todo accept {first} --by owner \"…\"{many})"]


def _second_hand_doors(items: List[grammar.Item], first: str, span: str, journal: Optional[grammar.Journal] = None) -> str:
    """Who can accept these now, said to the session that reads it (the polygon, 2026-10-07: sixteen items done by one
    Haiku session waited four sessions — each fresh one read «a fresh session accepts», took the doer for itself and asked
    the owner to drop the rule; Sonnet accepted through subagents and el called it «same session»). el knows the doer's
    session from the signature and its own from the harness — so it says which hand the reader is, and every door."""
    mine = session_id()
    doers = {(_sign_parse(it.done_by)[2] if it.done_by else (_doer_session(journal, None, it) if journal is not None else ""))
             for it in items} - {""}
    run = " --run \"<command> → <what came out now>\"" if any(k == "run" for it in items for k, _ in it.evidence) else ""
    owner = f"the owner's word said to you: el todo accept {span} --by owner \"…\""
    sub = (f"a subagent with a clean context — hand it el todo brief {first} as its prompt, it answers "
           f"el todo accept {first} --by subagent{run} \"what it checked\"")
    if mine and doers and mine not in doers:
        return (f"done in session {', '.join(sorted(doers))}, you are another — you are the second hand: el todo brief {first} "
                f"says what to check, then el todo accept {span} --by <you>{run} \"what you checked\" · or return it: "
                f"el todo reopen {first} --by <you> \"why\" · {owner}")
    if mine and doers == {mine}:
        return f"done in this session, so not yours to accept: {sub} · or the next session · or {owner}"
    return f"another hand accepts: a fresh session, or {sub} · or {owner}"


def _accept_span(todo: grammar.Todo, owed: List[grammar.Item]) -> str:
    """The items of the first phase among `owed`, as one accept takes them: a range only when nothing else lies inside it —
    an open item in it would be refused; sub-items one by one (F25). One owner for every line that prints an accept (Codex,
    2026-10-29: Order printed `accept 1.1-1.3` over an open 1.2 and the printed command was refused)."""
    n = owed[0].n
    if any(it.k for it in owed if it.n == n):
        return ", ".join(it.ref for it in owed if it.n == n)
    same = sorted(it.m for it in owed if it.n == n)
    if len(same) == 1:
        return f"{owed[0].ref}"
    between = {it.m for p in todo.phases if p.n == n for it in p.items if same[0] <= it.m <= same[-1]}
    return f"{n}.{same[0]}-{n}.{same[-1]}" if between == set(same) else ", ".join(f"{n}.{m}" for m in same)


def _acceptance_line(todo: grammar.Todo, readme_body: str, journal: Optional[grammar.Journal], changed: int = 0) -> Optional[str]:
    """`acceptance: 3 of 7 done accepted — another session 2 · the owner's word 1 · returned by an acceptor 1` on entry,
    when the case asks for two hands or anything was accepted or returned by an acceptor."""
    done = [it for p in todo.phases if not p.done for it in grammar.flat(p.items) if it.done]
    acc = [it for it in done if it.accepted]
    open_refs = {f"{it.ref}" for p in todo.phases if not p.done for it in grammar.flat(p.items)}
    by_acceptor = sum(1 for e in (journal.entries if journal is not None else []) for ev in e.events
                      if ev.type == "DECISION" and RETURN_RE.match(ev.text) and "(приёмка: " in ev.text
                      and " · та же сессия)" not in ev.text  # the doer's own, by the record's own words (before 1.52.0 it was tagged so)
                      and set(re.findall(grammar.ITEM_REF, RETURN_RE.match(ev.text).group(1))) & open_refs)
    if not (_two_hands(readme_body) or acc or by_acceptor) or (not done and _closed_words(readme_body)):
        return None  # a closed case owes no acceptance: «0 of 0 — el todo brief N.M» was a door to nothing (2026-10-15)
    # both doors, numbered (a live report, 2026-10-02: «the owner said it in the chat — is that enough, or must a
    # subagent be briefed for form's sake?» — the line named the brief only, so the owner's word read as a shortcut)
    owed = [it for it in done if not it.accepted]
    first = f"{owed[0].ref}" if owed else "N.M"
    span = _accept_span(todo, owed) if owed else first
    doors = (_second_hand_doors([it for it in owed if f"{it.ref}" == first or it.n == owed[0].n], first, span, journal) if owed
             else f"a fresh session: el todo brief {first} · the owner's word said to you: el todo accept {span} --by owner \"…\"")
    spots = [t for p in todo.phases if not p.done for t in [_spot_tally(journal, p.n)] if t]
    return (f"acceptance: {_acceptance_tally(done)}" + (f" · returned by an acceptor {by_acceptor}" if by_acceptor else "")
            + (f" · {changed} on a version since changed" if changed else "")  # L8: the verdict was of other bytes
            + "".join(f" · {t}" for t in spots) + f" — {doors}")


RERAN_RE = re.compile(r"\bre-ran (\d+) of \d+")
# L8: the tail `accept` adds — `· another engine: <signature>` — is the acceptor's identity, never read as the verdict
ENGINE_TAIL_RE = re.compile(rf" · (?:{'|'.join(ENGINE_WORDS)}): .*$")


def _acceptance_tally(items: List[grammar.Item]) -> str:
    """How the done items were accepted, by kind — `3 of 4 done accepted — another session 2 · the owner's word 1 ·
    re-ran 2 of 4 run proof(s)`. One counter for every size the work rises to: the entry (running phases), the Digest of
    a phase, the `closed:` line of a case, which its parent draws (feedback 2026-09-29: sixteen items accepted on one
    blanket word of the owner read ✓ everywhere above the item, the same as a re-run). Counted like the kinds of evidence,
    beside the mark, not in it: the box says the state, the tally says how it was reached."""
    done = [it for it in items if it.done]
    acc = [it for it in done if it.accepted]
    kinds: Dict[str, int] = {}
    for it in acc:
        parts = [x.strip() for x in it.accepted.split(" · ")]
        word = parts[1] if len(parts) > 1 else "?"
        kinds[word] = kinds.get(word, 0) + 1
    tail = " · ".join(f"{w} {n}" for w, n in kinds.items())
    runs = sum(1 for it in done for k, _ in it.evidence if k == "run")
    reran = sum(int(m.group(1)) for it in acc for m in [RERAN_RE.search(ENGINE_TAIL_RE.sub("", it.accepted))] if m)
    return (f"{len(acc)} of {len(done)} done accepted" + (f" — {tail}" if tail else "")
            + (f" · re-ran {reran} of {runs} run proof(s)" if runs else ""))


# A spot check (the owner's word, 2026-10-10: «find what gives a leap in quality»): the leap of the day came from a
# random handful of accepted digests re-checked by another engine — 0 of 6 could be trusted, and 45 acceptances had not
# said so. el picks the handful at random — the doer cannot choose it, and cannot know which of its items will be
# looked at, so every one has to hold (the audit of a ledger, a tax check); the handful is written in the journal and
# not re-rolled while any of it waits; the verdicts are ordinary accept and reopen, and the count rises as a trust
# number: «spot check: 6 picked · 3 returned».
SPOT_RE = re.compile(r"^выборочная проверка фазы (\d+): (.+?) — (\d+) из (\d+) ")
SPOT_MIN = 8  # accepted items in a phase before Order asks for a spot check — a first guess, to be moved by a live case


def _spot_samples(journal: Optional[grammar.Journal], n: int) -> List[Tuple[List[str], int, Dict[str, str]]]:
    """The spot checks of phase n, oldest first: (picked refs, how many done items they were picked from, ref → verdict
    «returned» · «confirmed» · «cancelled»), read from the journal in the order it was written — an event's headline and
    its body together (a long pick or verdict wraps into body lines). The doer's own reopen is a correction, not an
    acceptor's return (1.52.0): it leaves the pick waiting for a verdict."""
    samples: List[Tuple[List[str], int, Dict[str, str]]] = []
    for e in reversed(journal.entries if journal is not None else []):
        for ev in e.events:
            if ev.type != "DECISION":
                continue
            whole = " ".join([ev.text, *ev.body])
            m = SPOT_RE.match(whole)
            if m and int(m.group(1)) == n:
                samples.append((re.findall(grammar.ITEM_REF, m.group(2)), int(m.group(4)), {}))
                continue
            if not samples:
                continue
            refs, _, verdicts = samples[-1]
            back = RETURN_RE.match(whole)
            if back:
                if "(приёмка: " not in whole or "та же сессия" in whole:  # only an acceptor's return counts — the doer's
                    continue                                            # own reopen, with --by or without, is a correction
                for r in re.findall(grammar.ITEM_REF, back.group(1)):
                    if r in refs:
                        verdicts[r] = "returned"
            elif whole.startswith("принято "):
                for r in re.findall(grammar.ITEM_REF, whole.split(":", 1)[0]):
                    if r in refs and r not in verdicts:
                        verdicts[r] = "confirmed"
            elif whole.startswith("снято "):  # `DECISION · снято N.M «text», … — why`: nothing left to judge
                for r in re.findall(rf"(?:^снято |, )({grammar.ITEM_REF}) «", whole.split(" — ", 1)[0]):
                    if r in refs and r not in verdicts:
                        verdicts[r] = "cancelled"
    return samples


def _spot_tally(journal: Optional[grammar.Journal], n: int) -> str:
    """`spot check: 6 picked at random of 42 · 3 returned · 2 confirmed · 1 awaiting a verdict` — the latest of phase n."""
    samples = _spot_samples(journal, n)
    if not samples:
        return ""
    refs, total, verdicts = samples[-1]
    returned = sum(1 for v in verdicts.values() if v == "returned")
    confirmed = sum(1 for v in verdicts.values() if v == "confirmed")
    cancelled = sum(1 for v in verdicts.values() if v == "cancelled")
    waiting = len(refs) - returned - confirmed - cancelled
    return (f"spot check: {len(refs)} picked at random of {total} · {returned} returned · {confirmed} confirmed"
            + (f" · {cancelled} cancelled" if cancelled else "") + (f" · {waiting} awaiting a verdict" if waiting else "")
            + (f" (sample {len(samples)})" if len(samples) > 1 else ""))


def _spot_due(case: Path, p: grammar.Phase, journal: Optional[grammar.Journal]) -> str:
    """What a phase owes in spot checks, said with its command — «» when nothing: many accepted and none checked, or a
    sample still waiting for verdicts. The owner's own word needs none."""
    nodes = [it for it in p.items if it.done]  # a spot check picks items; a sub-item is a step its item's judge sees
    acc = [it for it in nodes if it.accepted and not it.accepted.startswith("owner ")]
    span = (f"{nodes[0].ref}" if len(nodes) == 1 else f"{p.n}.{min(it.m for it in nodes)}-{p.n}.{max(it.m for it in nodes)}") if nodes else ""
    samples = _spot_samples(journal, p.n)
    if samples:
        refs, _, verdicts = samples[-1]
        waiting = [r for r in refs if r not in verdicts]
        by_ref = {it.ref: it for it in p.items}
        ready = [r for r in waiting if r in by_ref and by_ref[r].done]
        if not waiting:
            return ""
        if not ready:  # every waiting pick is back in work: its done comes first, then its verdict
            return (f"the spot check waits for {', '.join(waiting)}, back in work — the doer ends it first: el todo done "
                    f"{waiting[0]} <kind> \"what came out\", then its verdict")
        return (f"the spot check waits for {len(waiting)} verdict(s) — {', '.join(waiting)}: el todo brief {span} --sample "
                f"{len(refs)} prints the same sample again")
    if len(acc) < SPOT_MIN:
        return ""
    k = min(6, max(3, round(len(nodes) ** 0.5)))
    return (f"{len(acc)} items accepted, none spot-checked — how far to trust them is not measured: el picks {k} at random "
            f"for another hand (another engine is the strongest): el todo brief {span} --sample {k}")


def _spot_lines(case: Path, todo: grammar.Todo, journal: Optional[grammar.Journal]) -> List[str]:
    """Order: a running phase still being worked whose acceptances are many and unmeasured (an ended phase says it in its
    close line, first)."""
    lines = []
    for p in todo.phases:
        if p.done or not _phase_file(case, p.n, p.name).exists():
            continue
        if p.items and all(it.done or it.cancelled for it in grammar.flat(p.items)):
            continue  # the ended-phase line names it before the close
        due = _spot_due(case, p, journal)
        if due:
            lines.append(f"phase {p.n}: {due}")
    return lines


def todo_resume(case: Path, ref: str) -> Outcome:
    out = Outcome()
    todo = _todo(case, out)
    phase, item = _find_item(todo, ref, case)
    if not item.held:
        out.say(f"item {ref} is not on hold — nothing changed")
        return out
    check = item.hold_check
    item.held, item.hold_reason, item.hold_check = False, "", ""
    out.absorb(_write_todo(case, todo))
    out.say(Stored(f"resumed: {ref} {item.text} → TODO.md" + (f" — the wait had its check: `{check}`" if check else "")))
    return out


def todo_drop(case: Path, ref: str) -> Outcome:
    out = Outcome()
    todo = _todo(case, out)
    phase, item = _find_item(todo, ref, case)
    ref = item.ref if phase.n else ref
    ref_by = [f"{it.ref}" for it in _all_items(todo) if ref in it.after]
    if ref_by:  # F19: an item others wait for does not vanish silently
        raise StoreError(f"{ref} is a dependency of {', '.join(ref_by)} — rewire them first (el todo after N.M <refs|none>) "
                         f"or cancel {ref} with a reason (el todo cancel {ref} \"why\")", 4)
    if item.subs:  # F25: drop says nothing — the sub-items under it are work with their own ends
        raise StoreError(f"{ref} carries sub-items ({', '.join(s.ref for s in item.subs)}) — drop says nothing about them: "
                         f"el todo cancel {ref} \"why\" ends it and its open sub-items with the reason · or drop each first", 4)
    parent = _parent_of(phase, item)
    if parent is not None:
        parent.subs.remove(item)
        out.absorb(_write_todo(case, todo))
        out.say(f"dropped: {ref} «{item.text}» — numbers kept, {parent.ref} now holds "
                f"{', '.join(s.ref for s in parent.subs) or 'no sub-items'} (git keeps the history; a decision behind it → el log DECISION)")
        return out
    phase.items.remove(item)
    out.absorb(_write_todo(case, todo))
    # the numbers of the others are kept (N.M is for life) — and said aloud, so the next command in a
    # batch is aimed at a number the caller has just been shown (feedback 2026-09-03)
    where = "the general list" if phase.n == 0 else f"phase {phase.n}"
    out.say(f"dropped: {ref} «{item.text}» — numbers kept, {where} now reads {_number_ranges(phase)} "
            f"(git keeps the history; a decision behind it → el log DECISION)")
    return out


def todo_cancel(case: Path, ref: str, why: str) -> Outcome:
    """The item stopped being needed (not done, not dropped by mistake): it leaves TODO — the list is
    what remains to do (P4) — and the reason goes to the journal as a DECISION, so the record stays
    honest (feedback 2026-09-03: `edit` + `done` wrote "completed" over work that was cancelled)."""
    out = Outcome()
    why = " ".join(why.split())
    if not why:
        raise StoreError("cancel needs a reason: `el todo cancel N.M \"why it is no longer needed\"`", 2)
    todo = _todo(case, out)
    phase, items = _select_items(todo, ref, case)
    subs = [it for it in items if it.k]
    for s in subs:  # F25: a sub-item ends in sight — not twice, not under a finished item, not over its result
        _done_parent_refusal(phase, s, "cancel")
        if s.cancelled:
            raise StoreError(f"{s.ref} is cancelled already ({s.cancel_reason}) — nothing written", 4)
        if s.done:
            raise StoreError(f"{s.ref} is done — its result stands; it no longer holds? el todo reopen {s.ref} \"why\", "
                             f"then el todo cancel {s.ref} \"…\"", 4)
    reason = _pocket_text("cancel", why, subs[0].ref) if subs else why  # it stands on the sub-item's line in TODO
    tops = [it for it in items if not it.k]
    swept = [s for it in tops for s in it.open_subs()]  # an item cancelled ends its open sub-items with the same reason
    points = []  # the other side of a decided fork ends here: the journal keeps the point (the owner's word, 2026-10-09)
    if _real_phase(todo, phase):
        gone_tops, gone_subs = {f"{it.ref}" for it in tops}, {f"{x.ref}" for x in subs + swept}
        gone = gone_tops | gone_subs | {f"{x.ref}" for it in tops for x in it.subs}  # a cancelled item takes its whole subtree
        after = copy.deepcopy(phase)  # what the fork says once these are gone — not what the old winner said (Codex, 2026-10-09)
        after.items = [it for it in after.items if f"{it.ref}" not in gone_tops]
        for it in after.items:
            for x in it.subs:
                x.cancelled = x.cancelled or f"{x.ref}" in gone_subs
        goal = _phase_goal(case, phase)
        before, now = _goal_promises(phase, goal), _goal_promises(after, goal)
        for promise, kept in zip(before, now):
            _, left = _fork_left(phase, promise, before)
            if any(f"{it.ref}" in gone for it in left) and kept[1] == "proved":
                points.append(f"развилка {_fork_text(promise[0])} решена: {_fork_left(after, kept, now)[0]}")
    point = "".join(f" · {p}" for p in points)
    for s in subs + swept:
        s.cancelled, s.cancel_reason, s.held, s.hold_reason, s.hold_check = True, reason, False, "", ""
    for it in tops:
        phase.items.remove(it)
    out.absorb(_write_todo(case, todo))
    named = ", ".join(f"{_ref(phase, it)} «{it.text}»" for it in tops + subs + swept)
    out.lines += log(case, "DECISION", f"снято {named} — {why}{point}", _phase_of(todo, case) if phase.n == 0 else f"p{phase.n}").lines
    where = "the general list" if phase.n == 0 else f"phase {phase.n}"
    if tops:
        out.say(f"cancelled: {', '.join(f'{_ref(phase, it)} «{it.text}»' for it in tops)} — out of TODO, the reason is in the journal; "
                f"{where} now reads {_number_ranges(phase)}" + (f" · its open sub-item(s) ended with it: {', '.join(s.ref for s in swept)}" if swept else ""))
    if subs:
        parent = _parent_of(phase, subs[0])
        out.say(f"cancelled: {', '.join(f'{s.ref} «{s.text}»' for s in subs)} — stays in sight under {parent.ref} with its reason "
                f"(F25: a path closed is part of how the item ended), the reason is in the journal · {parent.ref} now: "
                f"{_sub_tally(parent)[len(grammar.TALLY_SUFFIX):]}")
    return out


def todo_due(case: Path, ref: str, date: str) -> Outcome:
    """Set or clear (`none`) the date of an item: `— due: YYYY-MM-DD` — the tool counts it on entry."""
    out = Outcome()
    todo = _todo(case, out)
    phase, item = _find_item(todo, ref, case)
    date = date.strip().lower()
    if date in ("", "none", "-", "clear"):
        item.due = ""
        out.absorb(_write_todo(case, todo))
        out.say(Stored(f"due cleared: {ref} {item.text}"))
        return out
    item.due = _valid_date(date)
    out.absorb(_write_todo(case, todo))
    out.say(Stored(f"due: {ref} {item.text} — {item.due} → TODO.md"))
    return out


# ---- phases -------------------------------------------------------------------------------------
def _phase_file(case: Path, n: int, name: str) -> Path:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return case / "phases" / f"{n}-{slug}.md"


# Phases are the stages of ONE pipeline: in order, one in flight (P8). Work that runs alongside on its
# own clock is a nested case (P11) — its own phases, its own agent, one rendered line at the parent.
# Said at the moment the model is stretched (feedback 2026-09-14: a 2024 matter was planned as phase 4,
# ran next to phase 1 and finished first — open refused, close refused, cancel a lie).
ALONGSIDE_HINT = ("phases are one pipeline, in order, one in flight; work that runs alongside on its own clock is a "
                  "nested case: el spawn \"name\" --goal \"…\" (P11) — its own phases, one line at the parent when it closes")


SHORT_CLOSE = "коротко: один принятый пункт"  # the PHASE event's mark of a close by its result alone


def _short_close(case: Path, phase: grammar.Phase, journal: grammar.Journal, howto_given: bool = False) -> bool:
    """A phase of one item — done, accepted where the case asks two hands — with no PROBLEM left without a recipe closes by
    its result alone: reflect and align are written when there is a lesson (the owner's word, 2026-11-06, «(в)»: a Codex
    long case runs one bug a phase, dozens a day, and filled both fields with one thought for the form). A larger phase,
    an open PROBLEM, a promise not proved — the full close, as before. A closed phase's items left TODO: its PHASE event
    carries the mark, and the next phase's gate reads it there."""
    evs = _events_for_phase(journal, f"p{phase.n}")
    if phase.done:
        return any(ev.type == "PHASE" and SHORT_CLOSE in ev.text for ev in evs)
    if len(phase.items) != 1 or not phase.items[0].done:
        return False
    if _case_two_hands(case) and not phase.items[0].accepted:
        return False
    if any(ev.type == "DECISION" and ev.text.startswith("снято ") for ev in evs):
        return False  # an item cancelled on the way: the phase was more than one item, and a path given up is a lesson
    return howto_given or not _unanswered_problems(evs)  # a recipe given in the same close answers them (the second hand)


def _closing_checks(case: Path, prev: grammar.Phase, journal: grammar.Journal, howto_given: bool = False) -> List[str]:
    """What P8 demands from a phase before the next one may open."""
    missing = []
    if _cancelled(prev):
        return []  # cancelled (F20): the phase never ran — no RESULT, reflect or align to ask for (feedback 2026-09-09)
    pf0 = _phase_file(case, prev.n, prev.name)
    if pf0.exists():
        parsed0 = grammar.parse_phase_file(pf0.read_text(encoding="utf-8"))
        if not parsed0.errors and parsed0.goal.startswith("migrated from legacy"):
            return []  # closed by `el migrate`: its RESULT/reflect/align live in the legacy archive
    evs = _events_for_phase(journal, f"p{prev.n}")
    # each gate names its command under `--phase N`: a phase that ends out of turn is not the current
    # one, and a bare `el log` would file its reflect/align under the wrong phase (feedback 2026-09-14)
    if not any(ev.type == "RESULT" for ev in evs):
        missing.append(f"phase {prev.n}: no RESULT in the journal (F9) → el log --phase {prev.n} RESULT \"what came out\"")
    short = _short_close(case, prev, journal, howto_given)  # one accepted item, no open PROBLEM: the result alone closes it
    if not short and not any(ev.text.startswith("reflect:") for ev in evs):
        missing.append(f"phase {prev.n}: no `DECISION · reflect: …` (P8) → el log --phase {prev.n} DECISION \"reflect: …\" "
                       f"· or close with it: el phase close {prev.n} \"…\" --reflect \"the lesson\" --align \"what changes next\"")
    if not short and not any(ev.text.startswith("align:") for ev in evs):
        missing.append(f"phase {prev.n}: no `DECISION · align: …` (P8) → el log --phase {prev.n} DECISION \"align: …\" "
                       f"· or: el phase close {prev.n} \"…\" --align \"what changes in the next plan\"")
    pf = _phase_file(case, prev.n, prev.name)
    if not pf.exists():
        missing.append(f"phase {prev.n}: {pf.relative_to(case)} is missing (F12)")
    else:
        parsed = grammar.parse_phase_file(pf.read_text(encoding="utf-8"))
        if not parsed.result:
            missing.append(f"phase {prev.n}: `result:` is empty in {pf.relative_to(case)} (F12)")
    if prev.waits:  # a count, a few names and the door — the live map, 2026-10-08: thirty names on one line, no command
        shown = ", ".join(prev.waits[:5]) + (f" +{len(prev.waits) - 5} more" if len(prev.waits) > 5 else "")
        missing.append(f"phase {prev.n}: still waits for {len(prev.waits)} nested case(s) — {shown} → each ends by its own "
                       f"close: el --case {prev.waits[0]} done \"what came out\" · where each stands: el case list")
    return missing


def _closed_case_refusal(case: Path, out: Outcome, verb: str) -> None:
    """A closed case takes no new phase: «closed» over a phase that runs today is a record that lies (feedback 2026-10-14: a
    map closed on the 8th ran phase 3 on the 14th, then `case use` and `done` said «closed»). The door is named: the case is
    opened again with a reason, then the phase is added (the owner's word, 2026-10-14)."""
    recorded = _closed_words(_readme_text(case, out))
    if recorded:
        raise StoreError(f"{case.name} is closed «{recorded}» — a new phase is new work, and a closed case takes none: open "
                         f"it again first, saying why it goes on: el case reopen \"why it goes on\" — then el phase {verb} …", 4)


def _phase_name_refusal(verb: str, n: int, name: str, goal: Optional[str], reason: Optional[str] = None) -> StoreError:
    """F13: the name names the file. A goal given stays in the printed command — the maintainer's own wall, 2026-10-20: the
    refusal of `Old Python and links --goal '…'` printed `--goal 'Old Python and links'`, and taken as printed it would
    have dropped the goal for the name. Only where no goal was given do the name's own words become it."""
    words = len(name.split())
    english = bool(re.fullmatch(r"[A-Za-z0-9 -]+", name))
    why = (f"{words} words, 1–3 fit" if english and words > 3 else "English, 1–3 words, letters, digits, hyphen")
    given = goal if goal else name
    flag = "--goal=" if given.startswith("-") else "--goal "  # `-rollout` is a value only so (Codex, round 4)
    keep = f"{flag}{_sh(given)}" + (f" --why {_sh(reason)}" if reason else "")
    # every flag of the call stays in the printed command (the radio, Codex #40, 2026-11-07: `--why` of a detour was lost)
    where = ("the goal you gave stays" if goal else "the words in your language go into the goal") if not english or goal else \
        "a shorter name, the rest into the goal"
    return StoreError(f"phase name `{name}`: {why} (F13) — it names the file phases/N-name.md; {where}: el phase {verb} {n} "
                      f"'<English name>' {keep}", 2)


def phase_plan(case: Path, n: int, name: str, goal: Optional[str]) -> Outcome:
    """Name the next phase now, open it later: `- [ ] N Name — <intent>` in TODO, no phase file, no
    journal event (a plan is not an event, P5). Items may be parked under it (`todo add N`); it
    opens with `el phase open N` once the previous phase is closed — P8 stays: planned ≠ open.
    Feedback 2026-09-03: a dated deadline outside the current phase had nowhere to live in TODO."""
    out = Outcome()
    if not grammar.PHASE_NAME_RE.match(name):
        raise _phase_name_refusal("plan", n, name, goal)
    _closed_case_refusal(case, out, "plan")
    todo = _todo(case, out)
    existing = todo.phase(n)
    intent = _goal_text(goal) if goal else None
    if intent and grammar.visible_len(intent) > grammar.TODO_ITEM_CHARS:
        what = (f"phase {n} not planned: its goal" if existing is None else f"phase {n}'s goal not changed: the new goal")
        # the first line says what was not done (a wall report, 2026-10-30: a refused plan, then agree, open, add and note
        # on the phase that was never planned — the chain read «nothing was written» as about the details)
        raise StoreError(f"{_too_long(what + ' (one line in TODO)', intent, grammar.TODO_ITEM_CHARS, 'F13')}\n"
                         f"{_split_suggestion(intent, f'el phase plan {n} {chr(39)}{name}{chr(39)} --goal «head»', f'&& el phase note {n} «rest»')}\n"
                         f"{INTENT_HINT}", 3)
    if existing is not None:
        free = max(p.n for p in todo.phases) + 1
        if _cancelled(existing):
            back = _replan_cancelled(case, todo, existing, name, intent, free, out)
            _case_promise_hint(case, _todo(case), n, back)
            return back
        if existing.done:
            raise StoreError(f"phase {n} {existing.name} is closed — pick the next number: el phase plan {free} \"{name}\"", 4)
        pf = _phase_file(case, n, existing.name)
        if pf.exists():
            raise StoreError(f"phase {n} {existing.name} is open — its goal lives in {pf.relative_to(case)} (line `goal:`): "
                             f"edit it there, the TODO line follows (F18); a new phase: el phase plan {free} \"{name}\"", 4)
        # planned, not open: a plan is rough when made and sharpens until it opens — the same command
        # re-plans it (feedback 2026-09-08: a goal with a hole in it was frozen by «already planned»)
        changes = []
        if name != existing.name:
            changes.append(f"name {existing.name} → {name}")
            existing.name = name
        if intent is not None and intent != existing.summary:
            changes.append("goal")
            existing.summary = intent
        if not changes:
            out.say(f"phase {n} {name} is already planned with this goal — nothing changed")
            _case_promise_hint(case, todo, n, out)
            return out
        out.absorb(_write_todo(case, todo))
        _sync_progress(case, todo, out)
        out.say(f"re-planned: phase {n} {name} — {existing.summary or '(no goal)'} ({', '.join(changes)}) → TODO.md")
        _case_promise_hint(case, todo, n, out)
        _say_fork_word(intent if "goal" in changes else "", out)
        return out
    todo.phases.append(grammar.Phase(n, name, False, 0, intent))
    out.absorb(_write_todo(case, todo))
    _sync_progress(case, todo, out)
    out.say(f"planned: phase {n} {name} → TODO.md (no phase file until it opens) · items now: el todo add {n} \"…\" · "
            f"open once the previous phase is closed: el phase open {n}")
    _case_promise_hint(case, todo, n, out)
    _say_fork_word(intent or "", out)
    return out


def _replan_cancelled(case: Path, todo: grammar.Todo, phase: grammar.Phase, name: str, intent: Optional[str],
                      free: int, out: Outcome) -> Outcome:
    """A phase cancelled while still planned comes back as a plan (feedback 2026-09-09: phase 26 was
    cancelled to fit the old 100-line TODO; with 200 the plan is wanted again). Its items return
    from `## Items at cancel` under their old numbers; the born-closed file goes (it held nothing but
    the header and that list). A phase that RAN before it was cancelled has a story in its file and
    PHASE events in the journal — that is not a plan any more: it gets a new number."""
    n = phase.n
    journal = _journal(case, out)
    if any(ev.type == "PHASE" and "открыта" in ev.text for ev in _events_for_phase(journal, f"p{n}")):
        raise StoreError(f"phase {n} {phase.name} ran before it was cancelled — its file and journal hold its story; "
                         f"plan the work again under the next number: el phase plan {free} \"{name}\"", 4)
    pf = _phase_file(case, n, phase.name)
    old_goal, items, extra, phase_notes = "", [], [], []
    if pf.exists():
        lines = pf.read_text(encoding="utf-8").split("\n")
        section = ""
        for k, ln in enumerate(lines[3:], start=3):
            if ln.startswith("## "):
                section = ln[3:].strip()
                continue
            if not ln.strip() or (k == 3 and ln.startswith(PATH_REF)):  # the header's line, not the phase's material
                continue
            m = re.fullmatch(rf"- {n}\.(\d+) [✓✗] (.*)", ln)
            pocket = re.fullmatch(r"  - (why|note|expect|fact): (.+)", ln)
            if section == "Items at cancel" and m:
                text, _ = _rewrite_links(m.group(2), pf.parent, new_base=case)  # links come back up to the case root
                text, _, _ = grammar.split_evidence(text)  # an item comes back open: its evidence, if any, stays in the journal
                items.append(grammar.Item(n, int(m.group(1)), False, text, 0))
            elif section == "Items at cancel" and items and pocket:  # F22: the pockets come back with their item
                val, _ = _rewrite_links(pocket.group(2), pf.parent, new_base=case)
                if pocket.group(1) == "why":
                    items[-1].why = val
                elif pocket.group(1) == "expect":
                    items[-1].expect = val
                elif pocket.group(1) == "fact":
                    items[-1].fact = val
                else:
                    items[-1].notes.append(val)
            elif section == "Items at cancel" and items and re.fullmatch(r"\s+- (file|ref|run|owner)\b.*", ln):
                continue  # evidence of a done item: the item comes back open, the RESULT stays in the journal
            elif section == "Notes at cancel" and ln.startswith("- note: "):
                phase_notes.append(_rewrite_links(ln[len("- note: "):], pf.parent, new_base=case)[0])
            else:
                extra.append(ln)
        if extra:
            raise StoreError(f"{pf.relative_to(case)} holds more than the header and the cancelled items — "
                             f"not a born-closed file; plan the work under the next number: el phase plan {free} \"{name}\"", 4)
        parsed = grammar.parse_phase_file("\n".join(lines))
        old_goal = "" if parsed.errors or parsed.goal == "—" else parsed.goal
    was = phase.summary or ""
    phase.done, phase.name, phase.items, phase.notes = False, name, items, phase_notes
    phase.summary = intent if intent is not None else (old_goal or None)
    if pf.exists():
        store.remember(pf)
        pf.unlink()  # born closed at cancel, nothing of its own inside (checked above)
    out.absorb(_write_todo(case, todo))
    _sync_progress(case, todo, out)
    out.lines = log(case, "DECISION", f"фаза {n} {name} возвращена в план ({was.split(' · ')[0]})", f"p{n}").lines + out.lines
    out.say(f"re-planned: phase {n} {name} — {phase.summary or '(no goal)'} → TODO.md (was cancelled)"
            + (f" · items back: {_refs(phase, items)}" if items else "") + f" · open it later: el phase open {n}")
    return out


SCOPE_RE = re.compile(r"^объём фазы (\d+) утверждён владельцем")
SCOPE_UNAGREED = "scope not agreed by the owner"  # el's mark on a phase closed under «two hands» without the owner's agree


def _scope_agreed(journal: grammar.Journal, n: int) -> bool:
    return any(ev.type == "DECISION" and (m := SCOPE_RE.match(ev.text)) and int(m.group(1)) == n
               for ev in _events_for_phase(journal, f"p{n}"))


def phase_agree(case: Path, n: int, text: str) -> Outcome:
    """`el phase agree N "the owner's words"` — the owner agreed the scope of phase N (the owner's word, 2026-09-25:
    «the agent proposes the phases, I agree the scope of the next one, then it plans»). A DECISION under the phase, in the
    owner's words; planned or open. A changed scope is a new agree — the journal keeps both. The agent writes the record,
    so this is the owner's word as reported — like `owner` evidence."""
    out = Outcome()
    text = " ".join(text.split())
    if not text:
        raise StoreError(f"agree needs the owner's words: el phase agree {n} \"what the owner agreed to, in the owner's words\"", 2)
    todo = _todo(case, out)
    phase = todo.phase(n)
    if phase is None:
        raise _no_phase_in_todo(case, n, f"el phase agree {n} {'-- ' if _reads_as_option('phase', text) else ''}{_q(text)}",
                                _event_refusal("DECISION", f"объём фазы {n} утверждён владельцем: «{text}»"))
    if phase.done and not _cancelled(phase):
        tally = _drawn_tally(case, phase)
        if tally is not None and _scope_mark_at(phase.summary or "", tally) is not None and not _scope_agreed(_journal(case), n):
            return _agree_late(case, todo, phase, text, out, tally)
    if phase.done:
        raise StoreError(f"phase {n} {phase.name} is closed — its scope is history; the next one: el phase plan N \"Name\"", 4)
    out.lines += log(case, "DECISION", f"объём фазы {n} утверждён владельцем: «{text}»", f"p{n}").lines
    state = "open" if _phase_file(case, n, phase.name).exists() else "planned"
    out.say(f"agreed: phase {n} {phase.name} ({state}) — «{text}» → DECISION in the journal (a changed scope is a new agree)")
    return out


SCOPE_LATE = "scope agreed by the owner, recorded after close"  # the mark lifted by a late agree: the words, and when they came
# where el wrote the mark: last on the phase file's result line; on the TODO line before the close date and the file link
# (Codex acceptance, 2026-12-09: the closer's words quoted the mark, and a substring match rewrote the quote)
# el's count exactly as `_acceptance_tally` draws it, standing right before the mark: «N of M done accepted», its kinds
# «<words> <n>» after « — », its «re-ran R of T run proof(s)» (Codex acceptance, rounds 8–10: «acceptance: pending»,
# «… done accepted elsewhere», «… done accepted — elsewhere» in an older el's close words)
SCOPE_MARK_TAIL = re.compile(r"^(?: · \d{4}-\d{2}-\d{2} · \[[^\]]*\]\([^)]*\))?\s*$")


def _scope_mark_at(line: str, tally: str) -> Optional[int]:
    """Where el's mark «scope not agreed by the owner» starts in a closed phase's line — found by DERIVING the tail el drew
    at the close, not by reading the closer's words: el writes the mark only under the rule «two hands», and always right
    after its acceptance count, which is drawn from the phase's own items (`_acceptance_tally`). So the mark is el's where
    the line holds « · acceptance: <that very count> · scope not agreed by the owner», last or before the close date and
    the file link. Drawn, not written; checked against the source, not parsed (Codex acceptance, 2026-12-09, twenty rounds:
    every reading of the line against the closer's words, and of the journal — whose events carry no mark of who wrote
    them — met a look-alike). A line that does not match is left as it is: history is not rewritten on a guess."""
    anchor = f" · acceptance: {tally} · {SCOPE_UNAGREED}"
    at = line.rfind(anchor)
    if at < 0 or not SCOPE_MARK_TAIL.match(line[at + len(anchor):]):
        return None
    return at + len(anchor) - len(SCOPE_UNAGREED) - 3


def _drawn_tally(case: Path, phase: grammar.Phase) -> Optional[str]:
    """The acceptance count el drew on this closed phase's line, drawn again from its items at close — None when the file
    holding them is gone: then el cannot check, and leaves the line as it is."""
    if not _phase_file(case, phase.n, phase.name).exists():
        return None
    return _acceptance_tally(grammar.flat(_closed_phase_items(case, phase)))


def _lift_mark(line: str, tally: str, prefix: str = "") -> str:
    body = line[len(prefix):] if prefix and line.startswith(prefix) else line
    at = _scope_mark_at(body, tally)
    if at is None:
        return line
    return f"{line[:len(line) - len(body)]}{body[:at]} · {SCOPE_LATE}{body[at + len(SCOPE_UNAGREED) + 3:]}"


def _own_words_refusal(words: str, door: str):
    """The words el draws on a closed phase's line are el's, and el reads that line by them: the cancel prefix «снято:»
    (`_cancelled` — progress, the path, a re-plan), its acceptance count «· acceptance:» (the restate, the scope mark),
    the two scope marks. A closer who writes one would make a line el reads as its own (Codex acceptance, rounds 1–10:
    a quoted mark, «снято: фото фасада» read as a cancel, a count «done accepted — elsewhere»). Read as they will be
    stored — whitespace folded (round 5: a tab inside the phrase passed and was stored a space)."""
    folded = " ".join((words or "").split()).lower()
    mine = next((m for m in (SCOPE_UNAGREED, SCOPE_LATE, "· acceptance:") if m.lower() in folded), None)
    if mine is None and folded.startswith("снято:"):
        mine = "снято:"
    if mine is not None:
        raise StoreError(f"«{mine}» is el's own word on a closed phase's line — el reads the line by it, so words that "
                         f"hold it would read as el's; say it otherwise: nothing was written", 2, recovery=door)


def _agree_late(case: Path, todo: grammar.Todo, phase: grammar.Phase, text: str, out: Outcome, tally: str) -> Outcome:
    """The owner's words on a phase closed with the mark «scope not agreed by the owner»: they were said, only written late
    (feedback 2026-12-09: the agree came after the close, the door said «its scope is history», and the closed line kept
    saying the owner had not agreed). The words go to the journal as an agree of that phase, and the mark becomes the
    truth of the record: agreed, recorded after close — on the TODO line and in the phase file, where it was written."""
    n = phase.n
    out.lines += log(case, "DECISION", f"объём фазы {n} утверждён владельцем: «{text}» (записано после закрытия)", f"p{n}").lines
    phase.summary = _lift_mark(phase.summary or "", tally)
    out.absorb(_write_todo(case, todo))
    pf = _phase_file(case, n, phase.name)
    where = "TODO.md"
    if pf.exists():
        lines = pf.read_text(encoding="utf-8").split("\n")
        at = next((i for i, ln in enumerate(lines[:6]) if ln.startswith("result: ")
                   and _scope_mark_at(ln[len("result: "):], tally) is not None), None)
        if at is not None:
            lines[at] = _lift_mark(lines[at], tally, prefix="result: ")
            store.write_file(pf, "\n".join(lines))
            where += f", phases/{pf.name}"
    _sync_progress(case, todo, out)
    out.say(f"agreed: phase {n} {phase.name} (closed) — «{text}» → DECISION in the journal · «{SCOPE_UNAGREED}» is now "
            f"«{SCOPE_LATE}» → {where}")
    return out


def _scope_lines(case: Path, todo: grammar.Todo, readme_body: str, journal: Optional[grammar.Journal]) -> List[str]:
    """Order under the rule «two hands»: a running phase whose scope the owner never agreed (F24)."""
    if journal is None or not _two_hands(readme_body):
        return []
    return [f"phase {p.n} {p.name} runs without the owner's agreed scope → el phase agree {p.n} \"the owner's words\" "
            f"(this case's rule: two hands) — no lock: the work goes on, and a close without it is marked «{SCOPE_UNAGREED}»"
            for p in _running_phases(case, todo) if not _scope_agreed(journal, p.n)]


def phase_note(case: Path, n: int, text: str, edit: Optional[int] = None, drop: Optional[int] = None) -> Outcome:
    """`el phase note N "…"` — what the phase has to know before and while it runs (F22): a permit that
    expires, a service to call, a problem seen one stage earlier. Parked under a planned phase it waits in
    TODO under the phase line and travels into the phase file at close. `--edit k` · `--drop k`."""
    out = Outcome()
    todo = _todo(case, out)
    phase = todo.phase(n)
    if phase is None:
        given = edit is None and drop is None and bool(text.strip())
        words = " ".join(text.split())
        raise _no_phase_in_todo(case, n, f"el phase note {n} {'-- ' if _reads_as_option('phase', words) else ''}{_q(words)}" if given else "",
                                _pocket_refusal("note", text, str(n)) if given else "")
    if phase.done:
        raise StoreError(f"phase {n} {phase.name} is closed — its notes live in its file: phases/{_phase_file(case, n, phase.name).name}", 4)
    k = drop if drop is not None else edit
    if k is not None:
        if not 1 <= k <= len(phase.notes):
            raise StoreError(f"phase {n} has {len(phase.notes)} note(s) — k is 1..{len(phase.notes)}" if phase.notes else f"phase {n} has no notes", 4)
        if drop is not None:
            gone = phase.notes.pop(k - 1)
            out.absorb(_write_todo(case, todo))
            out.say(f"note {k} dropped from phase {n}: «{gone}» → TODO.md")
            return out
        new = _pocket_text("note", text, str(n))
        old, phase.notes[k - 1] = phase.notes[k - 1], new
        out.absorb(_write_todo(case, todo))
        out.say(f"note {k} of phase {n}: «{new}» (was: «{old}») → TODO.md")
        return out
    text = _pocket_text("note", text, str(n))
    phase.notes.append(text)
    out.absorb(_write_todo(case, todo))
    state = "open" if _phase_file(case, n, phase.name).exists() else "planned"
    out.say(f"note {len(phase.notes)} under phase {n} {phase.name} ({state}): «{text}» → TODO.md"
            + (" — it waits there until the phase runs and moves into the phase file at close" if state == "planned" else ""))
    return out


def _parked_events(journal: grammar.Journal, n: int) -> List[grammar.Event]:
    """Journal events logged against phase N (`el log --phase N …`) — parked knowledge for a phase that
    has not opened yet: a decision made early, a problem expected here (the owner's word, 2026-09-15)."""
    return _events_for_phase(journal, f"p{n}")


def _parked_line(case: Path, todo: grammar.Todo, journal: Optional[grammar.Journal]) -> Optional[str]:
    """`parked: phase 5 Roof — 1 item · 2 notes · 1 journal event` for every planned phase that already holds
    something: parked knowledge has a moment of return (the phase opens) and is counted until then."""
    parts = []
    for p in sorted(todo.phases, key=lambda x: x.n):
        if p.done or _phase_file(case, p.n, p.name).exists():
            continue
        evs = _parked_events(journal, p.n) if journal is not None else []
        bits = ([f"{len(p.items)} item(s)"] if p.items else []) + ([f"{len(p.notes)} note(s)"] if p.notes else []) \
            + ([f"{len(evs)} journal event(s)"] if evs else [])
        if bits:
            parts.append(f"phase {p.n} {p.name} — {' · '.join(bits)}")
    return ("parked: " + " · ".join(parts) + " (surfaces when the phase opens)") if parts else None


AWAITS_HAND = "every item done — waits for its second hand, then its close"  # el's hold: the work ended before its acceptance


def _hand_due(p: grammar.Phase, two_hands: bool) -> List[grammar.Item]:
    """The done items of a phase whose every item ended that wait for the second hand — empty when anything is still to do.
    Such a phase is not paused for another: its work is over, only the acceptance is due (a Codex long case, 2026-11-06:
    opening the next bug's phase recorded it «paused for 306, resumes when it ends» — nothing was left to resume, and
    twelve such phases stood «paused» while every item in them was done)."""
    if not two_hands or not p.items or any(not it.done for it in p.items):
        return []
    return [it for it in grammar.flat(p.items) if it.done and not it.accepted]


def _awaits_hand(p: grammar.Phase) -> bool:
    return p.held and not p.done and p.hold_reason == AWAITS_HAND and bool(p.items) and all(it.done for it in p.items)


def _settle_waits(case: Path, todo: grammar.Todo) -> List[str]:
    """The hold of a phase says what it waits for, and stays true as its items change (the second hand, 2026-11-06, two
    rounds): a phase that waited for its second hand and got work again (an item added, reopened, held) is paused for the
    phase in flight, or flies when nothing does; one whose last item went (cancelled) waits for nothing — paused the same
    way, to be closed or cancelled; one paused for a detour whose every item is done while its acceptance is due waits for
    its second hand — nothing in it to resume. Said as warnings of the write."""
    notes = []
    two = _case_two_hands(case)
    for p in todo.phases:
        if p.done or not p.held:
            continue
        if p.hold_reason == AWAITS_HAND and _awaits_hand(p):
            continue
        if p.hold_reason != AWAITS_HAND:
            if p.held_for() is not None and _hand_due(p, two):  # a detour's pause over finished work: nothing to resume
                p.hold_reason = AWAITS_HAND
                notes.append(f"phase {p.n} {p.name}: every item done while it was paused — it waits for its second hand "
                             f"now, nothing in it to resume: el todo brief {_hand_due(p, two)[0].ref}")
            continue
        flying = next((q for q in todo.phases if not q.done and not q.held and q.n != p.n
                       and _phase_file(case, q.n, q.name).exists()), None)
        what = ("its last item went while it waited for its second hand — nothing waits for a hand there: close or cancel "
                f"it (el phase cancel {p.n} \"why\")" if not p.items
                else "work came back to it while it waited for its second hand")
        if flying is not None:
            p.hold_reason = f"phase {flying.n} {flying.name} — {what.split(' — ')[0]}"
            notes.append(f"phase {p.n} {p.name}: {what} — paused for phase {flying.n} {flying.name}, it resumes when "
                         f"{flying.n} ends")
        else:
            p.held, p.hold_reason = False, ""
            notes.append(f"phase {p.n} {p.name}: {what} — in flight again")
    return notes


def _open_blockers(case: Path, todo: grammar.Todo, n: int, why: str = "", out: Optional[Outcome] = None,
                   name: Optional[str] = None, goal: Optional[str] = None) -> List[str]:
    """Why `el phase open N` would be refused now — one phase in flight (P8), a planned phase below skipped only with a
    reason (F24), the gates of the last closed phase. `phase open` raises on them; `done` asks them, so its refusal names
    a command that runs (feedback 2026-10-05)."""
    below = [p for p in todo.phases if p.n < n]
    skipped = sorted((p for p in below if not p.done and not _phase_file(case, p.n, p.name).exists()), key=lambda p: p.n)
    missing: List[str] = []
    two = _two_hands(_readme_text(case))

    planned = todo.phase(n)

    def opener(said: str) -> str:  # one door for both lines below: a phase not planned yet needs its name and goal, and a
        # planned one given another name or goal keeps them — the door runs the call as typed, with its reason (the second
        # hand, 2026-11-06: «phase open needs a name»; Codex, 2026-12-17: the line for a planned phase below kept the bare
        # door, a planned phase lost the new name and goal, and `--goal "-rollout"` was read as an option)
        if planned is not None and (not name or name == planned.name) and (not goal or goal == (planned.summary or "")):
            return f"el phase open {n} --why {_q(said)}"
        g = goal or (planned.summary if planned is not None and planned.summary else "…")
        return (f"el phase open {n} {_q(name or (planned.name if planned is not None else 'Name'))} "
                f"{'--goal=' + _q(g) if g.startswith('-') else '--goal ' + _q(g)} --why {_q(said)}")
    for f in (p for p in todo.phases if not p.done and not p.held and p.n != n and _phase_file(case, p.n, p.name).exists()):
        # one phase in flight, wherever it stands in the numbering (P8); a reason pauses it for this one (F26)
        if why or _hand_due(f, two):  # its work is over, only the second hand is due: it waits for that, not for this one
            continue
        missing.append(f"phase {f.n} {f.name} is still open — close it first (P8): el phase close {f.n} \"…\" "
                       f"· or cancel it: el phase cancel {f.n} \"why\" · or, when something came up that goes first, "
                       f"pause it for this one: {opener('what came up')} ({f.n} resumes when {n} ends)")
    if skipped and not why:  # planned, never opened: phases run in order — unless something found says otherwise
        s0 = skipped[-1]
        missing.append(f"phase {s0.n} {s0.name} is planned and not opened — phases run in order: el phase open {s0.n} · or, if it is "
                       f"not needed: el phase cancel {s0.n} \"why\" · or, when something found makes {n} come first: "
                       f"{opener('what was found')} (the plan below stays a plan)")
    if missing:
        missing.append(ALONGSIDE_HINT)
    last_closed = max((p for p in below if p.done), key=lambda p: p.n, default=None)
    if last_closed is not None:
        missing = _closing_checks(case, last_closed, _journal(case, out)) + missing
    return missing


def phase_open(case: Path, n: int, name: str, goal: Optional[str], why: Optional[str] = None) -> Outcome:
    """Open phase N. One phase in flight (P8); the gates of the last closed phase below hold. A planned phase below that
    never opened is skipped only with a reason (`--why`, F24; the owner's word, 2026-09-25: «a hidden blocker found —
    the fifth before the third»): it stays planned — a draft whose order the boundary decides — and a DECISION says
    what made N come first. Cancelling it to get past it would call a needed phase «not needed»."""
    out = Outcome()
    _closed_case_refusal(case, out, "open")
    todo = _todo(case, out)
    existing = todo.phase(n)
    if not name and existing is not None and not existing.done:
        name = existing.name  # `el phase open N` opens the planned phase under its planned name
    if not name:
        raise StoreError(f"phase open needs a name: `el phase open {n} \"CLI core\" --goal "
                         + (_sh(goal) if goal else "…") + (f" --why {_sh(why)}" if why else "")
                         + f"` — no planned phase {n} to take it from", 2)  # the call's own flags stay (the second hand)
    if not grammar.PHASE_NAME_RE.match(name):
        raise _phase_name_refusal("open", n, name, goal, why)
    if existing and existing.done:
        raise StoreError(f"phase {n} is already closed", 4)
    pf = _phase_file(case, n, existing.name if existing else name)
    if existing and not existing.done and pf.exists():
        if existing.held:  # paused, not open: one voice with resume — «already open» was a second, untrue one (2026-11-12)
            return phase_resume(case, n)
        out.say(f"phase {n} {existing.name} is already open — nothing changed")
        return out
    why = " ".join((why or "").split())
    missing = _open_blockers(case, todo, n, why, out, name=name, goal=goal)
    if missing:
        raise StoreError(store.list_refusal(f"cannot open phase {n}", missing), 4)
    flying = _flying(case, todo)
    if flying is not None and flying.n == n:
        flying = None
    due = _hand_due(flying, _two_hands(_readme_text(case))) if flying is not None else []
    waiting = flying if due else None  # its work ended, the acceptance is due: it waits for the second hand, not for n
    pausing = flying if why and waiting is None else None  # F26: the phase in flight steps aside for this one, with the reason
    below = [p for p in todo.phases if p.n < n]
    skipped = sorted((p for p in below if not p.done and not _phase_file(case, p.n, p.name).exists()), key=lambda p: p.n)
    renamed = None
    if existing is not None and not pf.exists() and name != existing.name:
        # a planned phase may be re-planned at opening (P8 align): the name follows the owner's word
        renamed, existing.name = existing.name, name
        pf = _phase_file(case, n, name)
    if not pf.exists():
        goal = _goal_text(goal) if goal else (existing.summary if existing else None)  # a planned phase carries its intent
        if not goal:
            raise StoreError("a new phase needs `--goal \"one line\"` (F12)", 2)
        store.make_dirs(pf.parent)
        parked = _parked_events(_journal(case, out), n)  # what was said about this phase before it opened
        before = ""
        if parked:
            before = "\n## Before opening\n" + "\n".join(
                f"- {ev.type} · {_rewrite_links(ev.text, case, new_base=pf.parent)[0]}" for ev in parked) + "\n"
        store.write_file(pf, f"# Phase {n} — {name}\ngoal: {' '.join(goal.split())}\nresult:\n{before}\n## Notes\n")
        out.say(f"created: {pf.relative_to(case)}" + (f" — {len(parked)} journal event(s) parked here before opening are in it" if parked else ""))
        if existing is not None and existing.notes:
            out.say(f"phase {n} carries {len(existing.notes)} note(s) in TODO — read them; they move into the phase file at close")
    if existing is None:
        todo.phases.append(grammar.Phase(n, name, False, 0))
    if pausing is not None:
        pausing.held, pausing.hold_reason = True, f"phase {n} {name} — {why}"
    if waiting is not None:
        waiting.held, waiting.hold_reason = True, AWAITS_HAND
    had_default = _default_next_in_state(_readme_text(case))
    out.absorb(_write_todo(case, todo))
    _sync_progress(case, todo, out)
    _say_default_next_down(had_default, case, out)
    opened = f"{name} открыта" + (f" (запланирована была как «{renamed}»)" if renamed else "")
    early = []
    if skipped and why:  # the order was changed by something found: said once, with the reason, under this phase
        early = log(case, "DECISION", f"фаза {n} раньше запланированных {', '.join(str(p.n) for p in skipped)} — {why}", f"p{n}").lines
    if pausing is not None:  # the paused phase's own story says why it stood, and for what
        early += log(case, "DECISION", f"фаза {pausing.n} {pausing.name} на паузе ради фазы {n} {name} — {why}", f"p{pausing.n}").lines
    if waiting is not None:  # its story: the work ended, the acceptance is due — not a detour
        early += log(case, "DECISION", f"фаза {waiting.n} {waiting.name} ждёт второй руки: все пункты сделаны, не принято "
                                       f"{len(due)}; работа идёт к фазе {n} {name}", f"p{waiting.n}").lines
    out.lines = early + log(case, "PHASE", opened, f"p{n}").lines + out.lines
    out.say(f"phase {n} {name} is open → TODO.md, README.md State"
            + (f" · before the planned {', '.join(str(p.n) for p in skipped)} — they stay planned; the next boundary decides their order"
               if skipped and why else ""))
    if pausing is not None:
        out.say(f"phase {pausing.n} {pausing.name} paused: [~] hold — waiting for phase {n} {name}; it resumes by itself when {n} "
                f"closes or is cancelled (F26) · its items stay as they are, work in it stays legal")
        line = _inspector_line(case, todo, pausing)
        if line:  # nothing in it to resume (a Codex long case: paused for every next bug, 29 times a day)
            out.say(line)
    if waiting is not None:
        out.say(f"phase {waiting.n} {waiting.name}: every item done, {len(due)} not accepted — [~] waits for the second hand, not "
                f"a pause: nothing in it to resume · the second hand: el todo brief {due[0].ref} · once accepted, close it: "
                f"{_close_command(case, waiting, _journal(case))}")
    under_plan = [it for it in grammar.flat(todo.phase(n).items) if it.kept]
    if under_plan:  # accepted before this phase had a file — by which el, the record does not say: shown, not rewritten (P15)
        out.say(f"{_refs(todo.phase(n), under_plan)} accepted already: why, notes and expect stand in TODO — into the phase file: el todo fold {n}")
    if _two_hands(_readme_text(case)) and not _scope_agreed(_journal(case), n):
        out.warn(f"phase {n} opened without the owner's agreed scope (this case's rule: two hands) → el phase agree {n} \"the owner's words\"")
    _case_promise_hint(case, todo, n, out)
    opened, opened_goal = todo.phase(n), _phase_goal(case, todo.phase(n))
    promises = _goal_promises(opened, opened_goal)  # a fork is one promise, kept by either side
    uncovered = [sl for sl, st, *_ in promises if st == "uncovered"]
    paired = [sl for sl in uncovered if len(sl) == 1 and sl[0][1] and _near_item_slots(opened, opened_goal, *sl[0])]
    hints.attach(out, "phase_open", rel=f"phases/{pf.name}", n=n, promised=len(promises), covered=len(promises) - len(uncovered),
                 near=[f"{_slot(*sl[0])}{_near_words(opened, opened_goal, *sl[0])}" for sl in paired],
                 gaps=[[_q(_slot(*side)) for side in sl] for sl in uncovered if sl not in paired])
    return out


def phase_close(case: Path, n: int, summary: str, reflect: Optional[str] = None, align: Optional[str] = None,
                rest: Optional[str] = None, howto: Optional[str] = None, path: Optional[str] = None) -> Outcome:
    """Close a phase. `--reflect "…"` and `--align "…"` log the two DECISION events P8 asks for in the same
    command (feedback 2026-09-16: three shell round trips for one close added friction, not rigour) — the
    record is identical, the gates are the same, and nothing is logged if another gate refuses the close.
    `--rest later` closes early by the owner's word (F24, 2026-09-25: a dead end, a hidden blocker): the open items
    go to the general list with their pockets instead of holding the phase — nothing is lost, the boundary re-forms."""
    out = Outcome()
    if rest is not None and rest.strip().lower() not in LATER_WORDS:
        raise StoreError(f"--rest takes `later`: the open items go to the general list; to another phase: el todo move N.M K", 2)
    howto_text = _howto_text(case, howto) if howto else None  # checked before anything is written
    on_path = _path_title(case, path, f"el phase close {n} \"…\" --path K") if path is not None else None  # the same
    _own_words_refusal(summary, "the same call in other words — its flags as they were")
    todo = _todo(case, out)
    phase = todo.phase(n)
    if phase is None:
        raise StoreError(f"no phase {n} in TODO.md", 4)
    if phase.done:
        res = _restate_closed(case, todo, phase, summary, reflect, align, rest, howto_text, out)
        if on_path:  # a closed phase takes its place on the path through the same door that restates it
            _place_on_path(case, todo, [n], on_path, res)
            _write_readme(case, _readme_text(case), res)  # the count on the stroke follows at once, not at the next write
        return res
    pf = _phase_file(case, n, phase.name)
    rest_items =[it for it in phase.items if not it.done] if rest is not None else []
    carrying = [it for it in rest_items if it.subs]
    if carrying:  # F25: the general list holds single thoughts — an item with its sub-items is a branch, not a thought
        raise StoreError(f"--rest later: {', '.join(it.ref for it in carrying)} carries sub-items — the general list holds single "
                         f"thoughts: end or cancel the item (el todo cancel {carrying[0].ref} \"why\") or move it to a phase "
                         f"(el todo move {carrying[0].ref} K), then close", 4)
    if rest_items:
        moving = {f"{it.ref}" for it in rest_items}
        waiting = [f"{it.ref}" for it in _all_items(todo) if f"{it.ref}" not in moving and set(it.after) & moving]
        if waiting:
            raise StoreError(f"--rest later: {', '.join(waiting)} wait for items that would leave — rewire them first (el todo after N.M <refs|none>)", 4)
    open_items = [f"{it.ref}" for it in phase.items if not it.done and it not in rest_items]
    alongside = None  # (the earlier phase, its state) when this planned phase ended out of turn
    if not pf.exists():
        prev = max((p for p in todo.phases if p.n < n), key=lambda p: p.n, default=None)
        if prev is None or prev.done:
            # planned, never opened, and it COULD open: the pipeline is intact, so walk it (feedback
            # 2026-09-09: `close` died with «phases/22-….md is missing (F12)» and the agent wrote the file
            # by hand). Opening is the one place the gates on the previous phase run and PHASE is logged.
            cur = _flying(case, todo)
            if cur is not None and cur.n != n:  # behind no unfinished phase, beside one in flight: the detour is the way (F26)
                raise StoreError(f"phase {n} {phase.name} was planned and never opened, and phase {cur.n} {cur.name} is in flight — "
                                 f"pause it for this one: el phase open {n} --why \"what came up\" ({cur.n} resumes when {n} ends), "
                                 f"then el phase close {n} \"…\"", 4)
            raise StoreError(f"phase {n} {phase.name} was planned and never opened — nothing to close yet: "
                             f"el phase open {n} (creates phases/{pf.name} from the plan), "
                             f"then el phase close {n} \"…\"", 4)
        # out of turn: an earlier phase is not done, so `open` is refused (phases run in order) — yet the
        # work parked under this plan may have ended already: it ran alongside (feedback 2026-09-14:
        # phase 4 ran next to phase 1 and finished first; open refused, cancel would call finished work
        # «not needed», so the branch had no honest end). A finished branch closes from the plan.
        state = "open" if _phase_file(case, prev.n, prev.name).exists() else "planned"
        if not phase.items or open_items:
            what = f"open items {', '.join(open_items)}" if open_items else "no items"
            raise StoreError(f"phase {n} {phase.name} is planned and out of turn (phase {prev.n} {prev.name} is still {state}) — "
                             f"it closes from the plan once every item ended, and it has {what}: "
                             f"el todo done N.M <kind> \"what came out\" · el todo cancel N.M \"why\" · not needed at all: "
                             f"el phase cancel {n} \"why\"\n  {ALONGSIDE_HINT}", 4)
        cur = _flying(case, todo)  # the phase in flight, if any — that is what this one ran alongside
        running = cur if cur is not None and cur.n != n else None
        alongside = (prev, state, running)
    journal = _journal(case, out)
    # the flag's own name typed as a prefix is the event's form, not a mistake: el writes `reflect:` itself and takes the
    # words after it (feedback 2026-10-15: the gate line teaches `el log DECISION "reflect: …"` and `--reflect "…"` side by
    # side; `--reflect "reflect: …"` was refused, exit 2, on a long close whose meaning was plain — `--howto` took both forms)
    reflect, align = (_own_prefix(tag, " ".join((val or "").split())) for tag, val in (("reflect", reflect), ("align", align)))
    def gates(j: grammar.Journal) -> List[str]:
        found = [m for m in _closing_checks(case, phase, j, bool(howto_text))
                 if "result:" not in m and not (alongside and "is missing (F12)" in m)]
        # a flag stands in for the event it is about to log — everything else must already hold
        return [m for m in found if not (reflect and "reflect:" in m) and not (align and "align:" in m)]
    missing = gates(journal)
    short = _short_close(case, phase, journal, bool(howto_text)) and not (reflect and align)  # by its result alone: marked
    unanswered = _unanswered_problems(_events_for_phase(journal, f"p{n}"))
    if unanswered and not howto_text:  # P8: the close is the archivist's moment — what was caught becomes a recipe, or «none»
        missing.append(f"phase {n} logged {len(unanswered)} PROBLEM(s) no recipe answers — «{order._short(unanswered[0].text, 60)}»: "
                       f"{HOWTO_ASK}: el phase close {n} {_q(' '.join(summary.split()))}"
                       + (f" --reflect {_q(reflect)}" if reflect else " --reflect \"…\"" if any("reflect:" in m for m in missing)
                          else "")  # a gate the same call answers by a flag goes into the door too (round 5)
                       + (f" --align {_q(align)}" if align else " --align \"…\"" if any("align:" in m for m in missing) else "")
                       + (f" --rest {_q(rest)}" if rest else "") + (f" --path {_q(path)}" if path else "")
                       + " --howto \"none: why\" (or the recipe path) — the call as given, with what the gates ask by flag")
    goal_now = _phase_goal(case, phase)
    forks_left: Dict[str, str] = {}  # an open item that is the other side of a decided fork → the fork and its winner
    promises_now = _goal_promises(phase, goal_now)
    for promise in promises_now:  # F12: the phase's own promise holds its close
        slots, status, ref, members = promise
        won, left = _fork_left(phase, promise, promises_now)
        forks_left.update({f"{it.ref}": f"{_fork_text(slots)}, decided — {won}" for it in left})
        if status == "proved":
            continue
        where = (f"the goal line in phases/{pf.name}" if pf.exists() else f"el phase plan {n} \"{phase.name}\" --goal \"…\"")
        if len(slots) > 1:  # a fork: either side proves it (the owner's word, 2026-10-09)
            side = next((m for m in members if m[1] == "promised"), None)
            near = "" if side else _near_fork(phase, goal_now, slots, where)  # a side in other words, as for one slot (Codex)
            add = next((d for d in (_add_door(n, _slot(*sl)) for sl in slots) if d), "")
            if near:
                missing.append(f"phase {n} promised the fork {_fork_text(slots)} and neither side is proved in these words{near}"
                               + (f" · a side of its own: {add}" if add else ""))
                continue
            missing.append(f"phase {n} promised the fork {_fork_text(slots)} and neither side is proved"
                           + (f" — {ref} promise(s) a side: prove one, el todo done {side[2].split(', ')[0]} {side[0][0]}:… \"…\""
                              if side else
                              f" — no item promises either side: {add}" if add else
                              " — no side fits an item's expect (≤ %d chars)" % grammar.POCKET_CHARS)
                           + f" · or correct the promise: {where}")
            continue
        (kind, what) = slots[0]
        if status == "promised":
            missing.append(f"phase {n} promised {_slot(kind, what)} — {ref} promises it and is not proved with a {kind}: "
                           f"el todo done {ref} {kind}:… \"…\" · or correct the promise: {where}")
        else:
            # the item is there in other words: Order named it, the close names it too — one fact, one voice (a live wall
            # report, 2026-10-11: «promised [run: x] and no done item proves it» over a done, accepted item expecting
            # [run: x red on HEAD]; the only door printed was a new item — a ritual over finished work). Counting it by a
            # shared prefix is not el's to do: «red on HEAD» may not be the promise «x passes» — the agent says which.
            near = _near_words(phase, goal_now, kind, what, goal_door=where) if what else ""
            add = _add_door(n, _slot(kind, what), " and prove it")  # quoted as the shell keeps it, printed when it fits (Codex)
            if near:
                missing.append(f"phase {n} promised {_slot(kind, what)} and no done item proves it in these words{near}"
                               + (f" · a promise of its own: {add}" if add else ""))
            elif add:
                missing.append(f"phase {n} promised {_slot(kind, what)} and no done item proves it — name the criterion as an item: "
                               f"{add} · or correct the promise: {where}")
            else:
                missing.append(f"phase {n} promised {_slot(kind, what)} and no done item proves it — the promise is longer than an "
                               f"item's expect holds ({grammar.visible_len(_slot(kind, what))} > {grammar.POCKET_CHARS}): "
                               f"correct the promise: {where}")
    if open_items:  # F20: a phase closes only when every item ended — done with evidence, or cancelled with a reason
        fork = next((r for r in open_items if r in forks_left), None)
        waits = None if rest_items else _inspector_line(case, todo, phase, journal)  # nothing left but waiting (2026-11-09)
        missing.append(f"phase {n}: open items {', '.join(open_items)} — each must end one of two ways: "
                       f"el todo done N.M <kind> \"what came out\" · el todo cancel N.M \"why\" (or cancel the phase: el phase cancel {n} \"why\")"
                       + (f" · {fork} is the other side of the fork {forks_left[fork]}: el todo cancel {fork} \"why\"" if fork else "")
                       + (f" · {waits}" if waits else ""))
    unaccepted = [f"{it.ref}" for it in grammar.flat(phase.items) if it.done and not it.accepted]
    if unaccepted and _two_hands(_readme_text(case)):  # F23: this case asked for two hands — the close waits for the second
        owed = [it for it in grammar.flat(phase.items) if it.done and not it.accepted]
        missing.append(f"phase {n}: done items not accepted — {', '.join(unaccepted)} (this case's rule: two hands): "
                       + _second_hand_doors(owed, unaccepted[0], unaccepted[0] if len(owed) == 1 else ", ".join(unaccepted)))
    for _, line in _changed_group_lines(case, _changed_proofs(case, todo, [phase]),  # L8: bytes nobody claimed
                                        lambda c: f"{c[1].ref} proof {c[2]} changed since done (#{c[3]} → now #{c[4]}) — "
                                                  f"{_changed_moves(c[1].ref, c[2], case, c[3])}"):
        missing.append(f"phase {n}: {line}")
    for _, it, path, was in _gone_proofs(case, todo, [phase]):  # L8: a gone proof is no version — the close would stand on nothing
        missing.append(f"phase {n}: {it.ref} proof {path} is gone (done against #{was}) — {_gone_moves(case, it.ref, path, was)}")
    if missing:  # the first reason on the first line — a `head -1` reader met only «cannot close phase N:» (the polygon);
        # the form is store.list_refusal's, as every refusal that lists its reasons (Codex, 2026-12-17)
        raise StoreError(store.list_refusal(f"cannot close phase {n}", [m[len(f"phase {n}: "):] if m.startswith(f"phase {n}: ")
                                                                         else m for m in missing]), 4)
    if rest_items:  # every gate held: the rest leaves for the general list now, in the same write as the close
        k0, moved = _next_later(case, todo), []
        for i, it in enumerate(rest_items):
            phase.items.remove(it)
            old_ref = f"{it.ref}"
            it.n, it.m, it.since = 0, k0 + i, _now()[0]
            it.due, it.after, it.held, it.hold_reason = "", [], False, ""
            todo.later.append(it)
            moved.append(f"{old_ref} → L{it.m}")
        out.lines += log(case, "DECISION", f"остаток фазы {n} → общий список: {', '.join(moved)}", f"p{n}").lines
        out.say(f"the rest of phase {n} → the general list: {', '.join(moved)} (with their pockets; the boundary decides where they go)")
    for tag, val in (("reflect", reflect), ("align", align)):
        if val:  # every other gate held: the two events are written now, then the close proceeds on them
            out.lines += log(case, "DECISION", f"{tag}: {val}", f"p{n}").lines
    if howto_text:
        out.lines += log(case, "DECISION", f"howto: {howto_text}", f"p{n}").lines
    if reflect or align or howto_text:  # the events just written belong to the Digest rendered below
        journal = _journal(case, out)
    summary = " ".join(summary.split())
    date, _ = _now()
    evs_here = _events_for_phase(journal, f"p{n}")
    for tag in ("reflect", "align"):  # a result dressed as a lesson (the owner's eye, 2026-09-16)
        for ev in evs_here:
            if ev.type != "DECISION" or not ev.text.startswith(f"{tag}:"):
                continue
            for res in (r for r in evs_here if r.type == "RESULT"):
                share = _verbatim_share(ev.text[len(tag) + 1:], res.text)
                if share >= order.DUP_SHARE:
                    out.warn(f"{tag}: repeats RESULT · {order._short(res.text, 60)} ({int(share * 100)} % verbatim) — "
                             f"{'reflect is a lesson about how you worked' if tag == 'reflect' else 'align is what changes in the next plan'}, "
                             f"not the result again (el help practice)")
                    break
    if alongside:  # every gate passed — only now is the file born (a refused close writes nothing)
        store.make_dirs(pf.parent)
        store.write_file(pf, f"# Phase {n} — {phase.name}\ngoal: {phase.summary or '—'}\nresult:\n\n## Notes\n")
        out.say(f"created: {pf.relative_to(case)} (from the plan)")
    # el's own count of how the phase was accepted stands beside the closer's words wherever the phase is read in one line —
    # TODO, the result line Links draws, the output (feedback 2026-10-05: «accepted by a second hand» over «same session 8»)
    nodes = grammar.flat(phase.items)  # F25: sub-items are done and accepted like items — the count is of every node
    tally = _acceptance_tally(nodes) if _case_two_hands(case) or any(it.accepted for it in nodes) else ""
    # «the owner agrees each phase's scope» is no gate — the work runs while he is away — but a close without his words says
    # so where the phase is read in one line (the polygon, 2026-11-06: four phases closed without one agree and nothing
    # showed it; two later sessions read «waits for the owner: your scope» as a lock and stopped)
    unscoped = _two_hands(_readme_text(case)) and not _scope_agreed(journal, n)
    said = (f"{summary} · acceptance: {tally}" if tally else summary) + (f" · {SCOPE_UNAGREED}" if unscoped else "")
    text = _put_folds(pf.read_text(encoding="utf-8").split("\n"), [], (todo.unfolded or {}).get(n, []))  # whole under `## Items at close`
    text[2] = f"result: {said}"
    goal_line = grammar.parse_phase_file("\n".join(text)).goal
    placed = text.pop(3) if len(text) > 3 and text[3].startswith(PATH_REF) else None  # the header line stays the header's
    if on_path:
        placed = f"{PATH_REF}{on_path}"
    text = text[:3] + ([placed] if placed else []) + ["", "## Digest", *_digest(case, pf, phase, evs_here, goal_line)] + text[3:]
    if phase.items:
        text.append("")
        text.append("## Items at close")
        for it in phase.items:
            text.extend(_item_block_for_phase_file(case, pf, it))
    store.write_file(pf, re.sub(r"\n{3,}", "\n\n", "\n".join(text)).rstrip("\n") + "\n")
    rel = f"phases/{pf.name}"
    phase.done, phase.items, phase.notes, phase.held, phase.hold_reason = True, [], [], False, ""
    phase.summary = f"{said} · {date} · {_phase_link(pf.name)}" if rel not in summary else said
    back = _resume_after(todo, n, case)  # F26: a detour closed — what it paused is in flight again
    out.absorb(_write_todo(case, todo))
    _sync_progress(case, todo, out)
    ran = ""
    if alongside:  # the journal names the phase that was running; nothing in flight = closed before its turn
        ran = (f" (шла параллельно фазе {alongside[2].n}, без открытия)" if alongside[2]
               else " (закрыта до своей очереди, без открытия)")
    out.lines = log(case, "PHASE", f"{phase.name} закрыта{ran}" + (f" ({SHORT_CLOSE})" if short else "") + f" → {summary}",
                    f"p{n}").lines + out.lines
    out.say(f"closed: phase {n} {phase.name} → TODO.md (collapsed), {rel} (result), README.md State"
            + (f" · acceptance: {tally}" if tally else "") + (f" · on the path: «{on_path}»" if on_path else "")
            + (f" · {SCOPE_UNAGREED} — the line says it; the owner sees it before his word closes the case" if unscoped else ""))
    stale = _stale_next_line(case, todo, _readme_text(case))
    if stale:  # at the moment it went stale: the close may have resumed another phase (the radio, Codex #29)
        out.say(stale)
    if short:
        out.say("closed by its result alone: one accepted item and no open PROBLEM — reflect and align are asked when there "
                "is a lesson (the owner's word, 2026-11-06); one learned here goes in the same way: "
                f"el log --phase {n} DECISION \"reflect: …\"")
    if not on_path:
        _ask_path(case, todo, n, out)
    later = _later_boundary_line(todo)
    if later:
        out.say(later)
    _say_resumed(case, todo, back, n, out)
    offer = _knowledge_offer(case)
    if offer:
        out.say(offer)
    hints.attach(out, "phase_close", n=n, events=evs_here)
    if alongside:
        out.say(f"closed from the plan, out of turn — phase {alongside[0].n} {alongside[0].name} is still {alongside[1]}, "
                f"the pipeline stays in order. {ALONGSIDE_HINT}")
    return out


def _restate_closed(case: Path, todo: grammar.Todo, phase: grammar.Phase, summary: str, reflect: Optional[str],
                    align: Optional[str], rest: Optional[str], howto_text: Optional[str], out: Outcome) -> Outcome:
    """`el phase close N "…"` on a closed phase restates its words — the same door, as a repeated `phase plan` sharpens a
    plan (a live report, 2026-10-27: a close sent with «x» to see whether the gates passed closed the phase, and TODO and
    the phase file said «result: x» for good — no command could say it again). The words change in the phase file and its
    TODO line, the acceptance count and the date stay; a DECISION keeps the old words and the new; `--reflect`/`--align`
    log their events again and take their lines in the Digest. A cancelled phase keeps its reason: el phase cancel is its door."""
    n, pf = phase.n, _phase_file(case, phase.n, phase.name)
    recorded = _closed_words(_readme_text(case, out))
    if recorded and summary.strip():  # a closed case is history whole: its words change when it is open again (2026-10-14)
        raise StoreError(f"{case.name} is closed «{recorded}» — its phases are said as they closed; to restate phase {n}, open "
                         f"the case first, saying why: el case reopen \"why\" — then el phase close {n} \"…\"", 4)
    if _cancelled(phase) or not pf.exists():
        out.say(f"phase {n} {phase.name} is " + ("cancelled — its reason stays as written" if _cancelled(phase)
                                                  else f"closed without its file ({pf.name}) — its line stays as written")
                + " — nothing changed")
        return out
    if rest is not None:
        raise StoreError(f"phase {n} {phase.name} is closed — it has no rest to move; new work goes to an open phase: "
                         f"el todo add N \"…\"", 4)
    words = " ".join(summary.split())
    reflect, align = (_own_prefix(tag, " ".join((val or "").split())) for tag, val in (("reflect", reflect), ("align", align)))
    lines = pf.read_text(encoding="utf-8").split("\n")
    at = next((i for i, ln in enumerate(lines) if ln.startswith("result:")), None)
    said = lines[at][len("result:"):].strip() if at is not None else ""
    tally = said[said.index(" · acceptance: "):] if " · acceptance: " in said else ""
    old = said[:len(said) - len(tally)] if tally else said
    if (not words or words == old) and not reflect and not align and not howto_text:
        out.say(f"phase {n} {phase.name} is already closed with these words — nothing changed; other words restate them: "
                f"el phase close {n} \"…\"")
        return out
    restated = bool(words) and words != old and at is not None
    if restated:
        lines[at] = f"result: {words}{tally}"
        new_said = f"{words}{tally}"
        if phase.summary and phase.summary.startswith(said):
            phase.summary = new_said + phase.summary[len(said):]
        else:
            date = re.search(r"\d{4}-\d{2}-\d{2}", phase.summary or "")
            phase.summary = f"{new_said} · {date.group(0) if date else _now()[0]} · {_phase_link(pf.name)}"
    for tag, val in (("reflect", reflect), ("align", align)):
        if not val:
            continue
        line = f"- {tag}: {_rewrite_links(val, case, new_base=pf.parent)[0]}"
        mine = [i for i, ln in enumerate(lines) if ln.startswith(f"- {tag}: ")]
        if mine:
            lines[mine[-1]] = line
        else:  # the Digest's end: before the next section after it
            d = next((i for i, ln in enumerate(lines) if ln == "## Digest"), None)
            end = next((i for i in range(d + 1, len(lines)) if lines[i].startswith("## ")), len(lines)) if d is not None else len(lines)
            while end > 0 and not lines[end - 1].strip():
                end -= 1
            lines.insert(end, line)
    store.write_file(pf, "\n".join(lines).rstrip("\n") + "\n")
    if restated:
        out.absorb(_write_todo(case, todo))
        _sync_progress(case, todo, out)
        out.lines += log(case, "DECISION", f"итог фазы {n} переписан: «{old}» → «{words}»", f"p{n}").lines
    for tag, val in (("reflect", reflect), ("align", align)):
        if val:
            out.lines += log(case, "DECISION", f"{tag}: {val}", f"p{n}").lines
    if howto_text:
        out.lines += log(case, "DECISION", f"howto: {howto_text}", f"p{n}").lines
    what = ([f"result «{order._short(words, 60)}» (was «{order._short(old, 60)}»)"] if restated else []) + \
        [tag for tag, val in (("reflect", reflect), ("align", align), ("howto", howto_text)) if val]
    out.say(f"restated: phase {n} {phase.name} — {' · '.join(what)} → phases/{pf.name}" + (", TODO.md" if restated else "")
            + " · the old words stay in the journal; the acceptance and the date stand")
    return out


# ---- recipes at the close (P8; the owner's word, 2026-09-25) --------------------------------------------------------
# «Every time we close a phase or a case there must be a step where .howto is checked — agents rarely update it, and the
# close is the logical moment; nothing caught — say so». Measured the same day on the tool's own case: 48 PROBLEM events,
# one names .howto/, four recipes in all. The close asks once, only when a PROBLEM of the phase (the case) has no recipe
# answering it; the answer is a recipe the next agent finds by grep, or «none» with its reason. At the close door only:
# an old phase closed before the rule is never asked again (P15).
HOWTO_PATH_RE = re.compile(r"\.howto/[\w./-]+\.md")
CASE_MARK_RE = re.compile(r" · open → \S+/$|^закрыто → .* · \S+/$|^дело закрыто → ")  # a nested case opened or closed — not a problem
HOWTO_ASK = ('what became a recipe? --howto ".howto/<verb>.md" (first line `when: <the error words>` — grep finds it next time) '
             '· nothing repeats → --howto "none: why"')


def _unanswered_problems(evs: List[grammar.Event]) -> List[grammar.Event]:
    """The PROBLEM events of a phase no recipe answers: none named `.howto/…` and no `DECISION · howto:` was given."""
    if any(ev.type == "DECISION" and ev.text.startswith("howto:") for ev in evs):
        return []
    return [ev for ev in evs if ev.type == "PROBLEM" and not CASE_MARK_RE.search(ev.text)
            and not HOWTO_PATH_RE.search(" ".join([ev.text, *ev.body]))]


def _own_prefix(tag: str, value: str) -> str:
    """`reflect: the lesson` given to `--reflect` → `the lesson`: el writes the prefix, the flag takes the words."""
    return value[len(tag) + 1:].strip() if value.lower().startswith(f"{tag}:") else value


def _howto_text(case: Path, value: str) -> str:
    """`--howto` checked before anything is written: `none: why` (the reason required), or recipe paths `.howto/x.md` that
    exist in the project with `when:` as their first line — rendered as links from the case. Returns the words after `howto:`."""
    value = _own_prefix("howto", " ".join(value.split()))
    if value.lower().startswith("none") or value in ("-", "—"):
        rest = value[4:].lstrip(" :—-").strip() if value.lower().startswith("none") else ""
        if not rest:
            raise StoreError('--howto none needs its reason: --howto "none: why nothing here repeats"', 2)
        return f"none: {rest}"
    paths = HOWTO_PATH_RE.findall(value)
    if not paths:
        raise StoreError(f'--howto takes a recipe .howto/<verb>.md or "none: why" — not `{value}`', 2)
    project, text = _project_root(case), value
    # the path as given, with what stands before `.howto/`: a recipe kept inside a case (an agent whose brief allowed it
    # only `.cases/`, the polygon 2026-10-10) is found where it is — from the project, then from the case
    whole_re = re.compile(r"[\w./-]*\.howto/[\w./-]+\.md")
    links: Dict[str, str] = {}
    for rel in dict.fromkeys(m.group(0) for m in whole_re.finditer(value)):
        f = next((b / rel for b in (project, case) if (b / rel).is_file()), project / rel)
        if not f.resolve().is_relative_to(project.resolve()):  # a recipe of this project, not one outside it (Codex)
            raise StoreError(f"{rel} is outside this project — a recipe lives in its .howto/ (or a case's): write it there, "
                             f"then close; nothing repeats → --howto \"none: why\"", 4)
        if not f.is_file():
            raise StoreError(f"{rel} is not there — write the recipe first (first line `when: <the error words>`), then close; "
                             f"nothing repeats → --howto \"none: why\"", 4)
        first = f.read_text(encoding="utf-8").split("\n", 1)[0].strip()
        if not first.startswith("when:"):
            raise StoreError(f"{rel}: the first line must be `when: <the error words>` — that line is what grep finds next time; "
                             f"it reads «{order._short(first, 60)}»", 3)
        links[rel] = f"[{f.name}]({os.path.relpath(f, case)})"
    # one pass over the words as given: a path that holds another as its tail is not rewritten by the shorter one (Codex)
    return whole_re.sub(lambda m: links.get(m.group(0), m.group(0)), text)


def _item_block_for_phase_file(case: Path, pf: Path, it: grammar.Item) -> List[str]:
    """An item copied from TODO into the phase file — its line and its pockets (F22) — keeps pointing at the
    same files: TODO lives in the case root, the phase file in phases/, so every relative link is re-based
    (`docs/x.md` → `../docs/x.md`). Feedback 2026-09-08: verbatim copies left `el check` with broken links."""
    block = _item_block(it)
    prefix = f"  - [{'x' if it.done else ('~' if it.held else ' ')}] {it.ref} "
    rest = block[0][len(prefix):] if block[0].startswith(prefix) else it.text  # `  - [x] N.M text…` → `- N.M ✓ text…`
    lines = [f"- {it.ref} {'✓' if it.done else '✗'} {rest}".rstrip()]
    for ln in block[1:]:  # pockets one level up: the item is the bullet here
        ln = ln[2:]
        ms = re.fullmatch(r"  - \[(.)\] (\d+\.\d+\.\d+) (.*)", ln)  # F25: a sub-item, in the same form one level down
        lines.append(f"  - {ms.group(2)} {'✓' if ms.group(1) in 'x/' else '✗'} {ms.group(3)}" if ms else ln)
    return [_sections_by_name(_rewrite_links(ln, case, new_base=pf.parent)[0]) for ln in lines]


ITEM_RESULT_RE = re.compile(r"^\d+\.\d+(?:\.\d+)?(?:[,\s–-]+\d+\.\d+(?:\.\d+)?)*:")  # `RESULT · 2.1: …` · `2.1, 2.3: …` · `2.1-2.4: …`


def _verbatim_share(a: str, b: str) -> float:
    """Share of a's word 3-grams found verbatim in b (the duplicate detector of F15, on two texts)."""
    return order.text_share(a, b)


def _digest(case: Path, pf: Path, phase: grammar.Phase, evs: List[grammar.Event], goal: str = "") -> List[str]:
    """The `## Digest` of a closed phase — rendered, never typed (the owner's word, 2026-09-15: «клацаешь на
    ссылку, а там список; хочется выжимку»): what the phase held (items, notes), what came out (RESULT),
    what bit and what was decided (PROBLEM, DECISION), reflect and align — all from the journal events of
    this phase and its items. Poor journal, poor digest: it shows the record as it is."""
    def rel(text: str) -> str:
        return _rewrite_links(" ".join(text.split()), case, new_base=pf.parent)[0]  # the Digest is a file: whole

    def bucket(label: str, texts: List[str]) -> List[str]:
        return [f"- {label} ({len(texts)}):", *(f"  - {t}" for t in texts)] if texts else []

    nodes = grammar.flat(phase.items, cancelled=True)  # F25: the sub-items rise with their items
    subs = [it for it in nodes if it.k]
    done_n = sum(1 for it in phase.items if it.done)
    head = f"- items: {done_n} done" + (f" · {len(phase.items) - done_n} open" if len(phase.items) > done_n else "")
    if subs:
        head += (f" · sub-items: {sum(s.done for s in subs)} done" + (f" · {sum(s.cancelled for s in subs)} cancelled"
                                                                       if any(s.cancelled for s in subs) else ""))
    done_n += sum(s.done for s in subs)
    proofs = [grammar.split_fingerprint(pr)[0] if k == "file" else pr for it in nodes if it.done for k, pr in it.evidence]  # a thing, not its version
    distinct = len(set(proofs))
    if proofs and distinct < done_n:  # the owner's eye, 2026-09-16: four items, one self-written file eight times
        shared = max(set(proofs), key=proofs.count)
        head += f" · proofs: {distinct} distinct for {done_n} items ({rel(shared)} ×{proofs.count(shared)})"
    lines = [head]
    if any(it.accepted for it in nodes):  # F23: how the phase was accepted rises with it (feedback 2026-09-29)
        spot = _spot_tally(_journal(case), phase.n)
        lines.append(f"- acceptance: {_acceptance_tally(nodes)}" + (f" · {spot}" if spot else ""))
    coverage = _goal_promises(phase, goal)
    if coverage:  # the phase's own promise (its goal), decomposed into its items and their proofs; a fork says its side
        def said(slots, ref, members):
            won = next(m for m in members if m[1] == "proved")
            head = f"{_slot(*slots[0])}" if len(slots) == 1 else f"the fork {_fork_text(slots)} — {_slot(*won[0])}"
            return f"{head} by {ref}" if ref else head
        proved = [(sl, ref, mem) for sl, st, ref, mem in coverage if st == "proved"]
        lines.append(f"- phase promise: {len(proved)} of {len(coverage)} proved"
                     + (" — " + " · ".join(said(*pr) for pr in proved) if proved else "")
                     + (" — not proved: " + " ".join(_fork_text(sl) for sl, st, *_ in coverage if st != "proved") if len(proved) < len(coverage) else ""))
    promised = [it for it in nodes if not it.cancelled and grammar.expected_kinds(it.expect)]
    if promised:  # F22: the record held to its own promises — met, or short and said so
        met = [it for it in promised if all(pr is not None for *_, pr in _pair_slots(grammar.expected_kinds(it.expect), it.evidence))]
        short = [it for it in promised if it not in met]
        line = f"- expectations: {len(met)} met"
        if short:
            line += f" · {len(short)} short (" + "; ".join(
                f"{it.ref} expected {' · '.join(k for k, _ in grammar.expected_kinds(it.expect))}, "
                f"got {' · '.join(k for k, _ in it.evidence) or 'nothing'}" for it in short) + ")"
        lines.append(line)
    lines += bucket("notes", [rel(n) for n in phase.notes])
    lines += bucket("facts", [f"{it.ref} {rel(it.fact)}" for it in nodes if it.done and it.fact])
    lines += bucket("closed paths", [f"{s.ref} {rel(s.text)} — {rel(s.cancel_reason)}" for s in subs if s.cancelled])
    # item results (`RESULT · N.M: …`) live under their items below; the digest keeps the phase-level ones
    lines += bucket("results", [rel(ev.text) for ev in evs if ev.type == "RESULT" and not ITEM_RESULT_RE.match(ev.text)])
    lines += bucket("problems", [rel(ev.text) for ev in evs if ev.type == "PROBLEM"])
    lines += bucket("decisions", [rel(ev.text) for ev in evs if ev.type == "DECISION"
                                  and not ev.text.startswith(("reflect:", "align:", "howto:"))])
    for tag in ("reflect", "align", "howto"):  # howto: what was caught became a recipe, or «none» (P8, 2026-09-25)
        for ev in evs:
            if ev.type == "DECISION" and ev.text.startswith(f"{tag}:"):
                lines.append(f"- {tag}: {rel(ev.text[len(tag) + 1:].strip())}")
    return lines


def _cancel_phase(case: Path, todo: grammar.Todo, phase: grammar.Phase, why: str, out: Outcome) -> str:
    """Collapse a phase with a reason (F20): its file gets `result: снято: …`, its items are listed there
    as cancelled, the TODO line becomes one closed line marked «снято». Returns the journal text."""
    date, _ = _now()
    pf = _phase_file(case, phase.n, phase.name)
    if not pf.exists():  # a planned phase: the file is born closed, so the collapsed line has somewhere to point
        store.make_dirs(pf.parent)
        store.write_file(pf, f"# Phase {phase.n} — {phase.name}\ngoal: {phase.summary or '—'}\nresult:\n\n## Notes\n")
    lines = _put_folds(pf.read_text(encoding="utf-8").split("\n"), [], (todo.unfolded or {}).get(phase.n, []))
    lines[2] = f"result: снято: {why}"
    if phase.notes:
        lines += ["", "## Notes at cancel", *(f"- note: {_rewrite_links(n, case, new_base=pf.parent)[0]}" for n in phase.notes)]
    if phase.items:
        lines += ["", "## Items at cancel", *(ln for it in phase.items for ln in _item_block_for_phase_file(case, pf, it))]
    store.write_file(pf, "\n".join(lines).rstrip("\n") + "\n")
    items = ", ".join(f"{it.ref}" for it in phase.items if not it.done)
    waits = ", ".join(phase.waits)
    phase.done, phase.items, phase.waits, phase.notes, phase.held, phase.hold_reason = True, [], [], [], False, ""
    phase.summary = f"снято: {why} · {date} · {_phase_link(pf.name)}"
    text = f"снята фаза {phase.n} {phase.name} — {why}"
    if items:
        text += f" (пункты сняты: {items})"
    if waits:
        out.warn(f"phase {phase.n} waited for {waits} — the nested case stays open on its own; close or cancel it separately")
    return text


def phase_cancel(case: Path, n: int, why: str) -> Outcome:
    """The branch is not needed: `el phase cancel N "why"` — the second honest end of a node (F20)."""
    out = Outcome()
    why = " ".join(why.split())
    if not why:
        raise StoreError(f"cancel needs a reason: el phase cancel {n} \"why the phase is no longer needed\"", 2)
    todo = _todo(case, out)
    phase = todo.phase(n)
    if phase is None:
        raise StoreError(f"no phase {n} in TODO.md", 4)
    if phase.done:
        raise StoreError(f"phase {n} {phase.name} is already closed", 4)
    text = _cancel_phase(case, todo, phase, why, out)
    back = _resume_after(todo, n, case)  # F26: a detour dropped — what it paused is in flight again
    out.absorb(_write_todo(case, todo))
    _sync_progress(case, todo, out)
    out.lines = log(case, "DECISION", text, f"p{n}").lines + out.lines
    out.say(f"cancelled: phase {n} {phase.name} → one line in TODO («снято»), reason in the journal, phases/{_phase_file(case, n, phase.name).name}")
    _say_resumed(case, todo, back, n, out)
    return out


def phase_resume(case: Path, n: int) -> Outcome:
    """`el phase resume N` — a paused phase back in flight by hand (F26). It resumes by itself when its detour ends; by
    hand only when nothing else is in flight — one phase at a time (P8)."""
    out = Outcome()
    todo = _todo(case, out)
    phase = todo.phase(n)
    if phase is None:
        raise StoreError(f"no phase {n} in TODO.md", 4)
    if not phase.held:
        out.say(f"phase {n} {phase.name} is not on hold — nothing changed")
        return out
    cur = _flying(case, todo)
    if _awaits_hand(phase):  # its work is over: nothing in it to resume (the second hand: resumed, it flew finished)
        due = _hand_due(phase, True)
        raise StoreError(f"phase {n} {phase.name} waits for its second hand, not for a detour — nothing in it to resume: "
                         + (f"the second hand: el todo brief {due[0].ref} · " if due else "")
                         + f"once accepted, close it: {_close_command(case, phase, _journal(case))} · new work for it: "
                         f"el todo add {n} \"…\"" + (f" (it then waits behind {cur.n})" if cur is not None else ""), 4)
    if cur is not None:
        raise StoreError(f"phase {cur.n} {cur.name} is in flight — {n} resumes by itself when {cur.n} closes (el phase close {cur.n} "
                         f"\"…\") or is cancelled (el phase cancel {cur.n} \"why\"); one phase at a time (P8) · work in {n} "
                         f"meanwhile stays legal: el todo add {n} \"…\" · el log --phase {n} RESULT \"…\"", 4)
    phase.held, phase.hold_reason = False, ""
    out.absorb(_write_todo(case, todo))
    _sync_progress(case, todo, out)
    out.say(f"phase {n} {phase.name} resumed → TODO.md, README.md State")
    return out


# ---- readme -------------------------------------------------------------------------------------
def _rule_key(line: str) -> str:
    """A case rule by its name — the one the check reads (`two hands`, `items link`), else its words before the dash, so
    keeping and enforcing agree (Codex review, 2026-10-07: `TWO HANDS` counted as kept and was no longer enforced)."""
    for name, rx in (("two hands", RULE_TWO_HANDS_RE), ("items link", RULE_ITEMS_LINK_RE)):
        if rx.match(line.strip()):
            return name
    return re.sub(r"\s+", " ", line.strip()[len("- rule:"):].split(" — ")[0]).strip().lower()


def _context_rules(text: str) -> List[str]:
    """The `- rule:` lines of a README's Context section, read from the raw text — a README with an unrelated error still
    has its rules (Codex review, 2026-10-07: stray text before Context made the old README unparsable, and the rewrite
    dropped the rule silently)."""
    rules, inside = [], False
    for ln in text.split("\n"):
        if ln.startswith("## "):
            inside = ln.strip() == "## Context"
            continue
        if inside and ln.strip().startswith("- rule:"):
            rules.append(ln.strip())
    return rules


def _keep_rules(case: Path, body: str) -> Tuple[str, List[str]]:
    """A whole README written again keeps the case's rules (the live migration of 2026-10-07: an agent wrote each child's
    README from stdin, the Context it wrote had no `- rule: two hands` line, el answered «written» — and forty-one cases
    closed with one hand under a map that asks for two). A rule is the owner's to drop, by a door that names it
    (`el readme drop context K`), never by leaving it out of a rewrite. Returns the body with the missing rule lines
    appended to its Context, and those lines."""
    try:
        old = _context_rules(stamp.split(store.read(case, "README.md"))[0])
    except StoreError:
        return body, []
    have = {_rule_key(ln) for ln in _context_rules(body)}
    missing = [ln for ln in old if _rule_key(ln) not in have]
    if not missing:
        return body, []
    lines = body.split("\n")
    start = next((i for i, ln in enumerate(lines) if ln.strip() == "## Context"), None)
    if start is None:
        return body, []  # no Context to keep them in: the grammar refuses the write and names the section
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    while end > start + 1 and not lines[end - 1].strip():
        end -= 1
    return "\n".join(lines[:end] + missing + lines[end:]), missing


def readme(case: Path, text: str) -> Outcome:
    out = Outcome()
    body, _ = stamp.split(text)
    body, kept = _keep_rules(case, body)
    parsed = grammar.parse_readme(body)
    for ln in ([] if parsed.errors else parsed.sections.get("Context", [])):  # one door rule for a line and a whole file (L6)
        _context_text(ln)
    try:
        todo = _todo(case, out)
        if not re.search(r"^- progress:", body, re.M):
            body = _set_state_line(body, "progress: ", progress_line(todo, case))
    except StoreError as e:  # readme-only mode: the README is written, progress: is not synced
        out.warn(f"progress: not synced — {e} (recovery: {e.recovery})")
    _write_readme(case, body, out, anchor=True)
    out.say("written: README.md (State anchored `as of` the newest journal entry; Links rendered from the files)")
    if kept:
        ctx = [ln for ln in grammar.parse_readme(stamp.split(store.read(case, "README.md"))[0]).sections.get("Context", [])
               if ln.startswith("- ")]
        for ln in kept:
            k = next((i + 1 for i, c in enumerate(ctx) if c.startswith("- rule:") and _rule_key(c) == _rule_key(ln)), "K")
            out.say(f"kept in Context: {ln} — your text left it out; a case rule is the owner's to drop: "
                    f"el readme drop context {k} (with the owner's word)")
    return out


def readme_show(case: Path, root: Optional[Path] = None) -> Outcome:
    """Bare `el readme` — nothing to write: what to do now (the entry's head), the README as it stands, then the doors
    that write it. Agents read `el readme` as the lighter entry (the polygon, 2026-10-07): the head goes with it."""
    out = Outcome()
    readme_body = _readme_text(case, out)
    if root is not None:
        todo = grammar.parse_todo(stamp.split(store.read(case, "TODO.md"))[0])
        journal = grammar.parse_journal(store.read(case, "JOURNAL.md"))
        aside: List[str] = []
        issues = _order_lines(case, root, readme_body, journal, scoped=True, held_back=aside)
        out.lines += _entry_head(case, root, readme_body, todo, journal, issues, aside)
        out.say(ENTRY_BODY_MARK.replace("README · TODO · journal headlines", "README (TODO and journal: el)"),
                f"(the files of {_shown_path(case)}/ as stored — a link in them reads from that folder)", "")
    out.say(*_stored(readme_body.rstrip("\n")), "",
            "write a line: el readme set <prefix> \"…\" · add|edit|drop <section> … · touch — whole file: el readme --file x.md · "
            "el help readme")
    return out


SECTION_NAMES = {n.lower(): n for n in grammar.README_ORDER}


def _readme_sections(case: Path, out: Outcome):
    body = _readme_text(case, out)
    parsed = grammar.parse_readme(body)
    if parsed.errors:
        raise _unparsable(case, "README.md")
    return parsed


def _render_readme(parsed) -> str:
    lines = [f"# {parsed.title}"]
    for name in grammar.README_ORDER:
        if name in grammar.README_OPTIONAL and name not in parsed.sections:
            continue  # an optional section is written when it has something, never as an empty heading
        lines += ["", f"## {name}"] + parsed.sections.get(name, [])
    return "\n".join(lines) + "\n"


def _line_elsewhere(parsed, prefix: str):
    """(section, k, text) of the first bullet outside State that starts with `prefix` as a whole word."""
    for name in grammar.README_SECTIONS:
        if name == "State":
            continue
        bullets = [ln[2:] for ln in parsed.sections.get(name, []) if ln.startswith("- ")]
        for k, body in enumerate(bullets, 1):
            if body.startswith(prefix) and (len(body) == len(prefix) or not body[len(prefix)].isalnum()):
                return name, k, body
    return None


def readme_set(case: Path, prefix: str, text: str) -> Outcome:
    """Replace (or create) the `- <prefix>: …` line in State — one line instead of a full rewrite.
    State only: a prefix that names a line of another section is refused with that line's edit
    command (feedback 2026-09-08: `set "1 Реклама" …` on a Decisions line quietly opened a second,
    doubled line in State); Elephant's own lines are not set by hand (F3)."""
    out = Outcome()
    parsed = _readme_sections(case, out)  # ensures the file parses before we touch it
    prefix = prefix.rstrip(":")
    if prefix.lower() in STATE_KEYS:
        prefix = prefix.lower()  # `set NEXT` is `next`: a second line `NEXT:` beside it would be the one el never reads (Codex)
    text = " ".join(text.split())
    if prefix.lower() == "closed":
        raise StoreError("`- closed:` is written by `el done \"outcome\"` or `el case cancel \"why\"` — the case closes through "
                         "its gates (every phase and nested case ended), not by a State line (F20)", 2)
    if prefix.lower() in STATE_OWNED:
        raise StoreError(f"`- {prefix}:` is held by el (derived on every write) — it is not set by hand (F3); "
                         f"State is still true and only its anchor is behind: el readme touch", 2)
    if not text:  # an empty value removes the line — what the caller tries first (feedback 2026-09-03)
        return readme_drop(case, "state", prefix)
    text = _readme_links(case, text, "State", out)
    if prefix.lower() not in STATE_KEYS and not any(ln.startswith(f"- {prefix}:") for ln in parsed.sections.get("State", [])):
        hit = _line_elsewhere(parsed, prefix)
        if hit:
            name, k, line = hit
            raise StoreError(f"`{prefix}` is not a State line — it is {name} line {k}: «{order._short(line, 60)}»; "
                             f"set writes State only → el readme edit {name.lower()} {k} \"…\"", 4)
    body = _set_state_line(_readme_text(case, out), f"{prefix}: ", text)
    certifies = prefix.lower() == "next"  # the agent restating where the work is reads State as a whole; a line beside it
    _write_readme(case, body, out, anchor=certifies)  # does not (Codex, 2026-10-29: `set owner` hid a stale `next:`)
    out.say(f"README State: `- {prefix}: …` set" + (" (as of the newest journal entry)" if certifies else
                                                  " — State's `as of` stays: el readme set next or touch reads it whole"))
    if prefix.lower() == "next":
        if not any(ln.startswith(f"- {OWNER_PREFIX}") for ln in _readme_sections(case, Outcome()).sections.get("State", [])):
            # the end of a session is when the agent knows what it leaves to the owner — asked once there, never refused
            out.say(f"what waits for the owner — a decision, a word, an action? el readme set owner \"…\" (\"nothing\" when "
                    f"nothing) — it stands on top of State, where the owner looks first — el help readme")
        _walls_question(out)
    return out


STATE_OWNED = grammar.STATE_OWNED  # lines el derives on every write — not yours to remove
# the keys el names for State in its own hints and help: a State line by name, never shadowed by a line of another section
# that starts with the same word (three reports, 2026-10-30…11-05: a Context line «owner 2026-11-03: …» — the owner's words
# quoted — refused `el readme set owner`, the command el's own hint gave)
STATE_KEYS = ("next", "owner", "due")


def _readme_links(case: Path, line: str, name: str, out: Outcome) -> str:
    """A link written into README is read from the case — where README lives and the owner clicks. One typed from the
    project root or from here (`.cases/<case>/docs/x.md`, `src/app.py` — tab completion) is rewritten to the case and
    said; one that leads nowhere is refused before the write (the polygon, 2026-11-06: `readme add context` took a link
    from the project root, answered «line added», and the next `el check` called it a broken link — two voices on one
    line). Links in backticks are examples and stay."""
    # links are found as `check` finds them: code blanked out, so a name in backticks (``[`x`](docs/x.md)``) is still a link
    # and a whole link in backticks is not (Codex, acceptance of 1.76.0) — the target is rewritten in place
    fixed, dead, cuts = [], [], []
    for link in order.links(line):  # the finder `check` reads links with — one owner of the rule
        t = order.link_parts(link.target, case)
        if t is None:
            continue
        path = t.path
        if (case / path).exists():
            continue
        found = next((p for p in _relink_places(case, path) if p.exists()), None)
        if found is None:
            dead.append(path)
            continue
        rel = Path(os.path.relpath(found, case)).as_posix()
        fixed.append((path, rel))
        cuts.append((link.start, link.end, t.with_path(rel, link.definition)))
    line = order.edited(line, cuts)
    if dead:
        raise StoreError(f"README {name}: the link → {dead[0]} leads nowhere — README reads a link from the case folder "
                         f"(where the owner clicks), and el found no such file from here or from the project root either: "
                         f"name a file that exists (from the case: docs/x.md · a project file: ../../src/x.py) · or keep it as "
                         f"an example in backticks", 4)
    for was, now in fixed:
        out.say(f"link {was} → {now}: read from the project root, written from the case — README lives there")
    return line


def readme_add(case: Path, section: str, line: str, phases: Optional[str] = None) -> Outcome:
    out = Outcome()
    name = SECTION_NAMES.get(section.lower())
    if name is None:
        raise StoreError(f"no section `{section}` — sections: {' · '.join(grammar.README_ORDER)}", 2)
    if phases is not None and name != "Path":
        raise StoreError(f"--phases puts phases on a line of the path: el readme add path \"Name — what became true\" "
                         f"--phases 3,4 — {name} lines hold no phases", 2)
    line = _context_text(line) if name == "Context" else _path_line(line) if name == "Path" else order.as_written(line)
    line = _readme_links(case, line, name, out)
    parsed = _readme_sections(case, out)
    if name == "Path":
        stroke = grammar.PATH_LINE_RE.match(f"- {line}").group(1)
        if stroke.lower() in (s.lower() for s in _path_strokes(_readme_text(case))):
            k = [s.lower() for s in _path_strokes(_readme_text(case))].index(stroke.lower()) + 1
            raise StoreError(f"the path has «{stroke}» already — line {k}: its words: el readme edit path {k} \"…\" · "
                             f"phases onto it: el readme edit path {k} --phases …", 4)
        if phases is not None:
            _place_on_path(case, _todo(case, out), _phase_numbers(phases), stroke, out)
        parsed.sections.setdefault("Path", []).append(f"- {line}")
        _write_readme(case, _render_readme(parsed), out)
        out.say(f"README Path: line {len(_path_strokes(_readme_text(case)))} added — «{stroke}»")
        return out
    # the same line twice is noise the next reader reads twice (feedback 2026-10-08: the rule line `case new --root` wrote,
    # added again by hand, exit 0) — said where it stands, nothing written, like a move to where an item already is
    mine = [ln for ln in parsed.sections.get(name, []) if ln.startswith("- ") and ln != DECISIONS_DRAWN_HEAD]
    same = next((k for k, ln in enumerate(mine, start=1) if " ".join(ln[2:].split()) == line), None)
    if same is not None:
        out.say(f"README {name}: line {same} says this already — nothing changed")
        return out
    parsed.sections.setdefault(name, []).append(f"- {line}")
    _write_readme(case, _render_readme(parsed), out, anchor=name == "State")
    out.say(f"README {name}: line added")
    _say_fork_word(line if name == "Context" else "", out, context=True)
    return out


def readme_edit(case: Path, section: str, ref: str, text: Optional[str], phases: Optional[str] = None) -> Outcome:
    """Replace line k of a section in place — the order is kept (feedback 2026-09-08: fixing two of
    six Decisions lines meant dump README, patch it with python, `--file`). State goes by prefix (`set`)."""
    out = Outcome()
    name = SECTION_NAMES.get(section.lower())
    if name is None:
        raise StoreError(f"no section `{section}` — sections: {' · '.join(grammar.README_ORDER)}", 2)
    if phases is not None and name != "Path":
        raise StoreError(f"--phases puts phases on a line of the path: el readme edit path K --phases 3,4 — {name} lines "
                         f"hold no phases", 2)
    if name == "Path":
        return _edit_path(case, ref, text, phases, out)
    text = " ".join((text or "").split())
    if not text:
        raise StoreError(f"usage: el readme edit {name.lower()} <k> \"new text\" — to remove a line: el readme drop {name.lower()} <k>", 2)
    if name == "State":
        return readme_set(case, ref, text)
    if name == "Context":
        text = _context_text(text)  # a promise in Context names a kind from the closed list, like a goal or an expect (L6)
    text = _readme_links(case, text, name, out)
    parsed = _readme_sections(case, out)
    ref = str(ref).strip()
    if name == "Context" and ref.lower() == "goal":  # the goal line by name, like State lines by prefix (L6: no door reached it)
        lines = parsed.sections.get("Context", [])
        gi = _goal_line_index(lines)
        if gi is None:
            raise StoreError("Context has no goal line — el readme add context \"…\"", 4)
        old = lines[gi]
        lines[gi] = f"- {text}" if old.startswith("- ") else text
        _write_readme(case, _render_readme(parsed), out)
        out.say(f"README Context: the goal edited → «{text}» (was: «{old[2:] if old.startswith('- ') else old}»)")
        return out
    if not _digits(ref):
        raise _words_not_position(name, parsed.sections.get(name, []), ref, "edit", text)
    k = int(ref)
    bullets = [i for i, ln in enumerate(parsed.sections.get(name, [])) if ln.startswith("- ") and ln != DECISIONS_DRAWN_HEAD]
    if not 1 <= k <= len(bullets):
        raise _no_position(name, parsed.sections.get(name, []), len(bullets), k, "edit")
    old = parsed.sections[name][bullets[k - 1]]
    parsed.sections[name][bullets[k - 1]] = f"- {text}"
    _write_readme(case, _render_readme(parsed), out)
    out.say(f"README {name}: line {k} edited → «{text}» (was: «{old[2:]}»)")
    _say_fork_word(text if name == "Context" else "", out, context=True)
    return out


def _edit_path(case: Path, ref: str, text: Optional[str], phases: Optional[str], out: Outcome) -> Outcome:
    """A line of the path by its position: new words (a new name takes its phases along) and/or phases onto it."""
    names = _path_strokes(_readme_text(case))
    if not _digits(str(ref)) or not 1 <= int(ref) <= len(names):
        listed = " · ".join(f"{k} {s}" for k, s in enumerate(names, 1)) or "no line yet: el readme add path \"Name — what became true\""
        words = " ".join(str(ref).split()).lower()
        hits = [k for k, s in enumerate(names, 1) if words and not _digits(str(ref)) and s.lower().startswith(words)]
        if len(hits) == 1:  # a line named by its words: the command for it (Codex, acceptance of 1.76.0)
            tail = (f" {_q(text)}" if (text or "").strip() else "") + (f" --phases {phases}" if phases is not None else "")
            tail = tail or ' "Name — what became true"'
            raise StoreError(f"`{ref}` — edit takes a position on the path, not words; «{names[hits[0] - 1]}» is line {hits[0]} "
                             f"— the path: {listed}\nel readme edit path {hits[0]}{tail}", 2)
        raise StoreError(f"usage: el readme edit path K \"Name — what became true\" · el readme edit path K --phases 3,4 — "
                         f"the path: {listed}", 2)
    k, old = int(ref), names[int(ref) - 1]
    if not (text or "").strip() and phases is None:
        raise StoreError(f"usage: el readme edit path {k} \"Name — what became true\" · el readme edit path {k} --phases 3,4", 2)
    todo = _todo(case, out)
    nums = _phase_numbers(phases) if phases is not None else []
    if text and text.strip():
        line = _readme_links(case, _path_line(text), "Path", out)  # a link on the path is read from the case, like any line
        new = grammar.PATH_LINE_RE.match(f"- {line}").group(1)
        if new.lower() != old.lower() and new.lower() in (s.lower() for s in names):
            raise StoreError(f"the path has «{new}» already — two lines of one name would share their phases", 4)
        parsed = _readme_sections(case, out)
        own = [i for i, ln in enumerate(parsed.sections["Path"]) if not ln.startswith(grammar.PATH_DRAWN)
               and grammar.PATH_LINE_RE.match(grammar.PATH_TAIL_RE.sub("", ln))]
        was = grammar.PATH_TAIL_RE.sub("", parsed.sections["Path"][own[k - 1]])[2:]
        parsed.sections["Path"][own[k - 1]] = f"- {line}"
        moved = _rename_on_path(case, todo, old, new) if new != old else []
        if nums:
            _place_on_path(case, todo, nums, new, out)
        _write_readme(case, _render_readme(parsed), out)
        out.say(f"README Path: line {k} edited → «{line}» (was: «{was}»)"
                + (f" · its phases follow the name: {_numbers(moved)}" if moved else ""))
        return out
    _place_on_path(case, todo, nums, old, out)
    _write_readme(case, _readme_text(case), out)
    return out


def _words_not_position(name: str, lines: List[str], ref: str, verb: str, text: str = "") -> StoreError:
    """`el readme drop context "knowledge:"` — words where a position goes: the refusal shows the section's lines with their
    numbers, and when one line begins with those words, the ready command for it (the polygon, 2026-11-06: «a position»
    with no positions — the agent counted by hand, dropped the good line and wrote it back)."""
    mine = [ln for ln in lines if ln.startswith("- ") and ln != DECISIONS_DRAWN_HEAD
            and not (name == "Path" and ln.startswith(grammar.PATH_DRAWN))]
    words = " ".join(ref.split()).lower()
    hits = [k for k, ln in enumerate(mine, 1) if words and " ".join(ln[2:].split()).lower().startswith(words)]
    tail = f" {_q(text)}" if text else (" \"new text\"" if verb == "edit" else "")
    listed = "\n".join(f"  {k} {order._short(ln[2:], 90)}" for k, ln in enumerate(mine, 1)) or "  (no lines of yours)"
    if name == "Context" and verb == "edit":  # the goal paragraph goes by its name, like State lines by prefix
        listed += "\n  the goal line: el readme edit context goal \"…\""
    if len(hits) == 1:
        door = f"el readme {verb} {name.lower()} {hits[0]}{tail}"
        head = f"`{ref}` — {verb} takes a position in {name}, not words (only State lines go by prefix); «{ref}» begins line {hits[0]}:"
    else:
        door = f"el readme {verb} {name.lower()} <k>{tail} — k from the list above"
        head = (f"`{ref}` — {verb} takes a position in {name}, not words (only State lines go by prefix)"
                + (f"; «{ref}» begins lines {', '.join(map(str, hits))}" if hits else "") + f"; its lines:")
    return StoreError(f"{head}\n{listed}\n{door}", 2)


def _no_position(name: str, lines: List[str], bullets: int, k: int, verb: str) -> StoreError:
    """Nothing at position k of a section, said by what the section holds: k counts bullets, and plain lines — the paragraph
    of the goal in Context, or prose a whole rewrite put there — are text of the agent too, which no position reaches
    (feedback 2026-10-14: «Context has 0 line(s) of yours» over seven plain lines the agent had written, and the door to
    the sixth was not named)."""
    drawn = " — the decisions from the journal under them are drawn by el and go by themselves" if (
        name == "Decisions" and DECISIONS_DRAWN_HEAD in lines) else ""
    plain = [ln for ln in lines if ln.strip() and not ln.startswith(("- ", " ", "\t"))]
    if not plain:
        return StoreError(f"{name} has {bullets} line(s) of yours, nothing at position {k}{drawn}", 4)
    gi = _goal_line_index(lines) if name == "Context" else None
    goal = gi is not None and not lines[gi].startswith("- ")
    rest = len(plain) - (1 if goal else 0)
    doors = []
    if goal:
        doors.append(f"the first is the case goal: el readme edit context goal \"…\"")
    if rest:
        doors.append(f"{'the other ' + str(rest) if goal else 'they'} only a whole rewrite reaches: el readme --file "
                     f"<a copy of README.md with your change> (el keeps its own lines and the rules)")
    return StoreError(f"{name} has {bullets} bullet(s) — k counts the lines that start with «- », nothing at position {k}"
                      f"{drawn}; its {len(plain)} plain line(s) are a paragraph, not a list: " + " · ".join(doors)
                      + f" · a line that changes on its own is a bullet: el readme add {name.lower()} \"…\" — then "
                      f"el readme {verb} {name.lower()} <k> reaches it", 4)


def readme_touch(case: Path) -> Outcome:
    """State was read and is still true: move the `as of` anchor to the newest journal entry and
    change nothing else (feedback 2026-09-08: after every `todo done` the agent re-set `last:` with
    the same text just to move the date — four times a session). Saying it is cheap; so is `set next`
    with the old text — the named command is the honest form of the same confirmation (S5)."""
    out = Outcome()
    _readme_sections(case, out)
    _write_readme(case, _readme_text(case, out), out, anchor=True)
    out.say("README State: confirmed current — `as of` anchored to the newest journal entry, nothing else in README changed")
    _walls_question(out)
    return out


RECITE_EVERY = 10  # el calls between two recitations — the owner's number (2026-10-07: «a command every 10 calls?»)


def recitation(root: Path, case: Path, calls: int, last_done: int) -> List[str]:
    """Two lines in the middle of the work: where you are, and what is not ticked yet (the owner's word, 2026-10-07; the
    field: Manus rewrites its todo at every step and recites it at the end of the context, or the model loses the goal
    within ~50 calls — convergence 6 of the world survey). The entry says it once; a long session needs it again."""
    try:
        readme_body = _readme_text(case, Outcome())
        todo = grammar.parse_todo(stamp.split(store.read(case, "TODO.md"))[0])
        journal = grammar.parse_journal(store.read(case, "JOURNAL.md"))
        issues = _order_lines(case, root, readme_body, journal, scoped=True)
        thread = _thread_line(case, todo, readme_body, issues, journal) if not todo.errors else None
    except StoreError:
        return []
    lines = [f"recite (every {RECITE_EVERY} el calls): {thread}" if thread else f"recite (every {RECITE_EVERY} el calls):"]
    flight = _flying(case, todo)  # the phase in flight, not the first one still open: a phase paused weeks ago named its old
    # item as the step in hand (a Codex long case, 2026-11-06: «open in phase 279: 279.4» while the work was in 307)
    owed = [it for it in grammar.flat(flight.items) if not it.done and not it.cancelled] if flight else []
    since = calls - last_done if last_done else calls
    parts = [f"since your last done — {since} el call(s)" if last_done else f"no done yet this session — {calls} el call(s)"]
    if flight:
        shown = ", ".join(it.ref for it in owed[:5]) + (f" (+{len(owed) - 5})" if len(owed) > 5 else "")
        parts.append(f"open in phase {flight.n}: {shown}" if owed else f"phase {flight.n}: nothing open")
    if issues:
        parts.append(f"Order: {len(issues)} → el order")
    tail = f" · finished one? el todo done {owed[0].ref} <kind> \"…\"" if owed else ""
    lines.append("recite: " + " · ".join(parts) + tail)
    return lines


def _walls_question(out: Outcome) -> None:
    """At the end of a session — `next:` set or State confirmed — el names the walls it kept and asks once whether any
    stood where the work was right (the polygon, 2026-10-07: the agents told the owner what blocked them, in Problems
    and in their last message, and none told el). Asked once per new wall: a question repeated on every write is a
    reminder, and reminders are not read."""
    walls = store.session_walls()
    asked = store.walls_asked()
    if len(walls) <= asked:
        return
    fresh = walls[asked:]  # only what was not named yet: a recount of the whole session is a reminder (pm-haiku-6)
    heads: List[str] = []
    for w in fresh:
        h = _wall_head(w)
        if store.wall_key(h) not in {store.wall_key(x) for x in heads}:
            heads.append(h)
    shown = " · ".join(f"«{order._short(h, 70)}»" for h in heads[:3]) + (f" · +{len(heads) - 3} more" if len(heads) > 3 else "")
    # the question is the one the agent can answer honestly (the polygon, pm-haiku-6: «did any stand where your work was
    # right?» drew «no» five times — every refusal was fair, and the real defects of the day were refusals that left the
    # agent guessing and retrying, which it blamed on itself)
    since = "this session" if asked == 0 else "since el last asked"
    out.say(f"{since} el refused you {len(fresh)} time(s) — {shown}: did any leave you guessing the next step, or make you "
            f"try again? that is el's defect, not yours — one line: el feedback --wall --expected \"what it should have "
            f"said\" (el feedback --wall lists them) · none did: go on")
    store.mark_walls_asked(len(walls))


def readme_drop(case: Path, section: str, ref: str) -> Outcome:
    """Drop line k of a section; in State a line is addressed by its prefix (`el readme drop
    state пауза`) — State lines were one-way before (feedback 2026-09-03)."""
    out = Outcome()
    name = SECTION_NAMES.get(section.lower())
    if name is None:
        raise StoreError(f"no section `{section}` — sections: {' · '.join(grammar.README_ORDER)}", 2)
    parsed = _readme_sections(case, out)
    ref = str(ref).strip()
    if not _digits(ref):
        if name != "State":
            raise _words_not_position(name, parsed.sections.get(name, []), ref, "drop")
        prefix = ref.rstrip(":")
        if prefix.lower() in STATE_OWNED:
            raise StoreError(f"`- {prefix}:` is held by el (derived on every write) — it does not get removed (F3)", 2)
        state = parsed.sections.get("State", [])
        at = next((i for i, ln in enumerate(state) if ln.startswith(f"- {prefix}:") and not grammar.DRAWN_WAIT_RE.match(ln)), None)
        if at is None:
            drawn = next((ln for ln in state if ln.startswith(f"- {prefix}:")), None)
            if drawn:
                raise _drawn_wait_refusal(drawn)
            have = ", ".join(ln[2:].split(":")[0] for ln in state if ln.startswith("- "))
            raise StoreError(f"no `- {prefix}:` line in State (lines: {have})", 4)
        removed = parsed.sections["State"].pop(at)
        _write_readme(case, _render_readme(parsed), out, anchor=True)
        out.say(f"README State: `- {prefix}: …` removed")
        return out
    k = int(ref)
    bullets = [i for i, ln in enumerate(parsed.sections.get(name, [])) if ln.startswith("- ") and ln != DECISIONS_DRAWN_HEAD
               and not (name == "Path" and ln.startswith(grammar.PATH_DRAWN))]
    if not 1 <= k <= len(bullets):
        raise _no_position(name, parsed.sections.get(name, []), len(bullets), k, "drop")
    if name == "State" and grammar.DRAWN_WAIT_RE.match(parsed.sections[name][bullets[k - 1]]):
        raise _drawn_wait_refusal(parsed.sections[name][bullets[k - 1]])
    removed = parsed.sections[name].pop(bullets[k - 1])
    _write_readme(case, _render_readme(parsed), out, anchor=name == "State")
    if name == "Path":
        removed = grammar.PATH_TAIL_RE.sub("", removed)
        m = grammar.PATH_LINE_RE.match(removed)
        left = [p.n for p in _todo(case, out).phases for f in [_phase_file(case, p.n, p.name)]
                if m and f.exists() and _phase_path_title(f) == " ".join(m.group(1).split())]
        door = (f"el readme edit path K --phases {_numbers(left)}" if _path_strokes(_readme_text(case))
                else f"el readme add path \"Name — what became true\" --phases {_numbers(left)}")
        out.say(f"README Path: dropped «{removed[2:]}»" + (f" — phases {_numbers(left)} stood on it and stand on no line "
                                                           f"now: {door}" if left else ""))
        return out
    out.say(f"README {name}: dropped «{removed[2:]}»")
    return out


def _drawn_wait_refusal(line: str) -> StoreError:
    """The `ждёт:` line about a nested case is drawn from the phase's `waits:` (F6): removed here it would come back on
    the next write, and the parent would still wait. It goes when the child ends — the same door that ends it."""
    name = grammar.DRAWN_WAIT_RE.match(line).group(1)
    return StoreError(f"«{line[2:]}» is drawn by el from the phase's `waits:` (F6) — the parent waits for {name}; the line "
                      f"goes when that case ends: el --case {name} done \"outcome\" · or el --case {name} case cancel \"why\"", 4)


# ---- cases --------------------------------------------------------------------------------------
# A case is named in the words the owner says — often Cyrillic. The folder name stays latin (paths,
# links and git behave), so the name is transliterated instead of refused: the human name survives
# as the README title (dry run 2026-09-14 — `case new "договор с подрядчиком"` died on L2, and the
# message spoke of "letters/digits" while the agent had typed letters).
_TRANSLIT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "ґ": "g", "д": "d", "е": "e", "ё": "e", "є": "ye",
    "ж": "zh", "з": "z", "и": "i", "і": "i", "ї": "yi", "й": "y", "к": "k", "л": "l", "м": "m",
    "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "h",
    "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sch", "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu",
    "я": "ya",
}


def _slug(name: str) -> str:
    # NFC first: macOS and dictation may hand `й` as `и` + a combining breve, and the folder came out `svoi-stva` for
    # `Свойства` (found 2026-11-30, asking whether a phase name could take the owner's words)
    latin = "".join(_TRANSLIT.get(ch, ch) for ch in unicodedata.normalize("NFC", name).lower())
    return re.sub(r"[^a-z0-9]+", "-", latin).strip("-")


def _case_folder(name: str) -> str:
    """`YYYY-MM-DD-<slug>`. A date already present in the name is used, not doubled (feedback 2026-08-31) — whatever
    follows it: a hyphen, a space, an underscore (a live project, 2026-09-25: «2026-08-31 prod release» became
    `2026-08-31-2026-08-31-prod-release`)."""
    m = re.match(r"^(\d{4}-\d{2}-\d{2})[\s_:–—-]+(?=\S)", name.strip())
    if m:
        date, name = m.group(1), name.strip()[m.end():]
    else:
        date, _ = _now()
    folder = f"{date}-{_slug(name)}"
    if not store.CASE_NAME_RE.match(folder):
        raise StoreError(f"`{name.strip()}` leaves no folder name: a case is `YYYY-MM-DD-<words>`, and nothing in "
                         f"this name became letters or digits (L2)", 2,
                         recovery='name it in words, e.g. el case new "contract with the builder" --goal "…"')
    return folder


def case_new(root: Path, name: str, goal: str, parent: Optional[Path] = None) -> Path:
    """A new case: at the top of `.cases/`, or nested in `parent` — whose child of the project case (root mode) lives in
    `.cases/` all the same. A nested case links back to the parent's README (F6, L9; feedback 2026-09-30: the bare
    folder name did not click, and a child of the project case had no line about its parent at all)."""
    folder = _case_folder(name)
    case = (root if parent is None or _is_project(parent) else parent) / folder
    if case.exists():
        raise StoreError(f"{case} already exists", 4)
    goal = _context_text(goal)  # before the folder exists: a promise in the goal names a kind from the closed list (L6)
    store.make_dirs(case)  # a refused creation leaves no half-made case behind
    title = name.strip()
    back = Path(os.path.relpath(store.file_path(parent, "README.md"), case)).as_posix() if parent else ""
    links = [f"- parent: [{parent.name}]({back}) · фаза {_phase_of(store.todo_of(parent))[1:]}"] if parent else []
    d, t = _now()
    readme_text = "\n".join([
        f"# {title}", "", "## Context", goal, *_default_rules(), "", "## State", f"- opened: {d} — with the goal above", "- progress: (no phases yet)",
        f"- next: {DEFAULT_NEXT}", f"- as of: {d} {t} · p0 (1 event)", "",
        "## Decisions", "", "## Problems", "", "## Links", *links, ""])
    store_write_fresh(case, "README.md", readme_text)
    store_write_fresh(case, "TODO.md", f"# TODO — {title}\n")
    event_lines, _ = _render_event("PHASE", f"дело открыто: {goal}")
    store_write_fresh(case, "JOURNAL.md", "\n".join([f"# JOURNAL — {title}", "", f"- {d} {t} · p0", *event_lines]) + "\n")
    return case


def _default_rules() -> List[str]:
    """The Context rules a new case is born with (feedback 2026-09-25, hole «the tool keeps the order»: two hands opt-in by a
    line nobody writes meant one hand always). The line lives in the case, where the owner sees it and may drop it
    (`el readme drop context k`); an old case without it is left as it is. `EL_TWO_HANDS=0` — born without."""
    return [f"- {RULE_TWO_HANDS}"] if os.environ.get("EL_TWO_HANDS", "1") != "0" else []


def store_write_fresh(case: Path, name: str, body: str):
    store.write_file(case / name, stamp.apply(body))


def case_list(root: Path, everything: bool = False) -> Outcome:
    """Where every case stands (the owner's question of 2026-09-14: which cases are still open?).
    Open cases first, each on the same line it shows at its parent — rendered from its own README
    (progress · next · due) plus the live days to its deadline and what it waits for; closed ones
    as a count plus the latest few (`--all` for every one), so thirty finished matters never drown
    the two live ones. One rule for the node line wherever it is seen from outside (F18)."""
    out = Outcome()
    cases = store.all_cases(root)  # the project case first in root mode
    rejected0 = store.scan(root)[1]
    if not cases:
        for path, reason in rejected0:
            out.warn(f"not a case, ignored: {path.relative_to(root)} — {reason}")
        out.say("no cases yet — `el case new <name> --goal \"…\"`")
        return out
    try:
        current = store.hand(root)
    except StoreError:
        current = None
    for path, reason in store.scan(root)[1]:
        out.warn(f"not a case, ignored: {path.relative_to(root)} — {reason}")
    today = dt.date.today()
    rows = []
    for case in cases:
        depth = max(len(store.chain(case, root)) - 1, 0)
        status = order.child_status(case)
        waits: List[str] = []
        try:
            todo = grammar.parse_todo(store.read(case, "TODO.md"))
            waits = [w for p in todo.phases for w in p.waits]
        except StoreError:
            pass
        rows.append((case, depth, status, waits))
    live = [r for r in rows if r[2][0] not in ("closed", "legacy")]
    legacy = [r for r in rows if r[2][0] == "legacy"]
    closed = sorted((r for r in rows if r[2][0] == "closed"), key=lambda r: r[2][3], reverse=True)
    for case, depth, status, waits in live:
        mark = "*" if case == current else " "
        line = f"{mark} {'  ' * depth}{case.name} — {order.case_desc(status)}"
        if status[0] == "broken":
            line += f" → el --case {case.name} check"
        elif status[4]:
            try:
                line += f" ({_when((dt.date.fromisoformat(status[4]) - today).days)})"
            except ValueError:
                pass
        if waits:
            line += " · waits: " + ", ".join(waits)
        out.say(line)
    shown = closed if everything else closed[:order.CASES_SHOWN_CLOSED]
    for case, depth, status, _ in shown:
        out.say(f"  {'  ' * depth}closed: {case.name} — {order.case_desc(status)}")
    if len(closed) > len(shown):
        out.say(f"  … +{len(closed) - len(shown)} closed earlier — el case list --all")
    # cases from before el (README outside the grammar, never stamped): one count line by default —
    # 28 of them drew 28 BROKEN lines and pushed the two live cases off the screen (feedback 2026-09-15);
    # `--all` names each with its fix, and the case in hand is never hidden in the count
    named = legacy if everything else [r for r in legacy if r[0] == current]
    for case, depth, status, _ in named:
        mark = "*" if case == current else " "
        out.say(f"{mark} {'  ' * depth}legacy: {case.name} — {order.case_desc(status)} → el --case {case.name} migrate")
    if len(legacy) > len(named):
        out.say(f"  legacy (before el): {len(legacy) - len(named)} case(s) el cannot read until migrated — "
                f"el case list --all names them · el --case <name> migrate")
    tail = f" · {len(legacy)} legacy" if legacy else ""
    out.say("", f"cases: {len(rows)} · {len(live)} open · {len(closed)} closed{tail} · current is marked *; switch: `el case use <name>`")
    return out


def case_use(root: Path, name: str) -> Outcome:
    """Switch the hand like `cf target`: this session holds the case (store.hold), and the target's JOURNAL.md mtime is
    bumped for a harness that gives no session id — no content change."""
    import os as _os

    out = Outcome()
    case = store.resolve_case(root, name)
    if not store.is_open(case):
        arg = store.case_arg(case, root)
        mine = store.held(root)  # what the next plain write acts on — the refusal moved nothing (a report, 2026-11-07)
        stays = f" and stays on {mine.name}" if mine is not None and mine.resolve() != case.resolve() else ""
        raise StoreError(f"{case.name} is closed — the hand only holds open cases{stays}; it goes on? el --case {arg} case "
                         f"reopen \"why it goes on\", then el case use {arg}", 4)
    hand = store._hand_file(root)
    if hand is not None:
        store.remember(hand)  # a refusal below gives the old hand back
    unkept = store.hold(root, case)  # this session's hand; the mtime still moves it for a harness without a session id
    if unkept is not None and unkept.errno in store.DENIED:  # the command is the hand: unkept, it is refused (round 16)
        raise store.denied(hand, unkept)
    _os.utime(case / "JOURNAL.md")  # after the hand is kept: a refused `case use` moves no mark
    out.say(f"current case: {' › '.join(store.chain(case, root))}")
    if not store.session_id():  # said once, where the hand is taken: what el cannot see here, and what holds it
        out.say(f"  {store.harness() or 'this terminal'} gives el no session id — the hand here is the case a write was last "
                f"aimed at, shared by every terminal without one; this case stays in hand until a write aims elsewhere. A "
                f"hand of its own: export EL_SESSION={secrets.token_hex(4)} in this terminal")
    return out


def project_new(root: Path, name: str, goal: str) -> Outcome:
    """Root mode on: the project folder itself becomes the top case (its children live in .cases/)."""
    out = Outcome()
    project = root.parent
    for fname in store.FILES:
        f = store.file_path(project, fname)
        if f.exists():
            raise StoreError(f"{f.name} already exists in {project} — it may be your public readme or docs, and el will not "
                             f"overwrite it. Keep it and run the ordinary form instead: el case new \"{name}\" --goal \"…\" "
                             f"(the case lives in .cases/); root mode only after you move that file aside", 4)
    title = name.strip()
    goal = _context_text(goal)
    d, t = _now()
    store_write_fresh(project, "README.md", "\n".join([
        f"# {title}", "", "## Context", goal, *_default_rules(), "", "## State", f"- opened: {d} — with the goal above", "- progress: (no phases yet)",
        f"- next: {DEFAULT_NEXT}", f"- as of: {d} {t} · p0 (1 event)", "",
        "## Decisions", "", "## Problems", "", "## Links", ""]))
    store_write_fresh(project, "TODO.md", f"# TODO — {title}\n")
    event_lines, _ = _render_event("PHASE", f"проект открыт: {goal}")
    store_write_fresh(project, "JOURNAL.md", "\n".join([f"# JOURNAL — {title}", "", f"- {d} {t} · p0", *event_lines]) + "\n")
    out.say(f"root mode on: {project.name} is now the top case (README/TODO/JOURNAL in the project root); "
            f"feature cases live in .cases/ — `el case new \"…\" --goal \"…\"`")
    out.say("note: README.md, TODO.md and JOURNAL.md now lie in the project root, outside .cases/ — a .gitignore rule "
            "for .cases/ does not cover them: ignore them there too, or commit them on purpose")
    return out


def spawn(root: Path, parent: Path, name: str, goal: str) -> Outcome:
    out = Outcome()
    todo = _todo(parent, out)
    cur = _flying(parent, todo) or todo.current()
    if cur is None:
        raise StoreError("parent has no open phase — spawn happens inside a phase (P11)", 4)
    into = root if _is_project(parent) else parent
    child_name = _case_folder(name)
    if (into / child_name).exists():
        raise StoreError(f"{into / child_name} already exists", 4)
    # Parent first, child last: without a session id the hand follows the freshest JOURNAL.md; with one, it is held.
    # README is written before the child too — a refusal there must not leave a folder behind (the undo keeps files).
    cur.waits.append(child_name)
    out.absorb(_write_todo(parent, todo))
    _write_readme(parent, _readme_text(parent, out), out)  # `ждёт:` is drawn from `waits:` (F6)
    out.lines = log(parent, "PROBLEM", f"{goal} · open → {child_name}/").lines + out.lines
    child = case_new(root, name, goal, parent=parent)
    _write_readme(parent, _readme_text(parent, out), out)  # the cases block of Links draws the child now, not next time
    unkept = store.hold_said(root, child)
    out.child = child
    elsewhere = not store.bare_reaches(root, child)  # the old hand, or EL_CASE (rounds 18–20)
    out.unkept_from = len(out.lines) if elsewhere else None  # main names the child in every door from here on
    out.say(f"spawned: {child.relative_to(root)} — " + ("" if elsewhere else "hand moves to the child; ")
            + f"parent waits in phase {cur.n}", *unkept, *(store.env_case_said(child) if elsewhere else []))
    hints.attach(out, "case_new", root=root)
    return out


def _closed_line(value: str):
    """The `- closed:` State line is el's (written by `done` / `case cancel`, never typed): whole, like `last:` — not counted
    in any limit, never cut (the owner's word, 2026-09-25). Returns (the value, the value) for its old callers."""
    return value, value


def _child_item_check(root: Path, case: Path, text: str, words: str, what: str, retry: str) -> None:
    """A nested case awaited by its parent ends as an item of the parent (F13 counts its text) — held before any
    write and said in the words the agent typed. Feedback 2026-09-29: the refusal spoke of «item 1.7 is 328 chars»,
    an item the agent never wrote, and the child's folder name el appended ate a third of the budget. The item is
    the agent's words only now; the child is named by the item's proof line, which el writes and nobody counts."""
    parent = store.parent_case(case, root)
    if parent is None:
        return
    ptodo = _todo(parent, Outcome())
    phase = next((p for p in ptodo.phases if case.name in p.waits), None)
    n = grammar.visible_len(text)
    if phase is None or n <= grammar.TODO_ITEM_CHARS:
        return
    ref = f"{phase.n}.{_next_number(parent, ptodo, phase)}"
    budget = grammar.TODO_ITEM_CHARS - (n - grammar.visible_len(words))
    own = f" («{text[:len(text) - len(words)].strip()}» is el's word, the rest is yours)" if text != words else ""
    raise StoreError(f"the {what} becomes item {ref} of the parent {parent.name} — an item holds {grammar.TODO_ITEM_CHARS} "
                     f"visible chars{own}: yours is {grammar.visible_len(words)}, at most {budget} fit. Rephrase it, do not "
                     f"cut it: the outcome first, the filler out; the case is named by the item's proof line, not counted. "
                     f"Nothing was written: {retry}", 3)


def _case_tally(case: Path, todo: grammar.Todo, out: Outcome) -> str:
    """How the whole case was accepted, read back from its phase files — for its `closed:` line, at either end (done or
    cancelled); "" when nothing was done, or the case neither asks for two hands nor accepted anything."""
    items = [it for p in todo.phases for it in _closed_phase_items(case, p)]
    if not any(it.done for it in items):
        return ""
    return _acceptance_tally(items) if _two_hands(_readme_text(case, out)) or any(it.accepted for it in items) else ""


def _child_sign(case: Path, messenger: bool) -> str:
    """The signature of a child's outcome at its parent: the hand that ended the child — or, when the parent's half is
    delivered after a cut-off close, «unknown» with the hand that only carried it (Codex, 2026-10-05: the repair signed the
    carrier as the doer)."""
    if messenger:
        return f"harness ? · model ? · session ? · {_now()[0]} · carried after a cut-off close by {_sign_text(case)}"
    return f"{_sign_text(case)} · {_now()[0]}"


def _deliver_cancel_to_parent(root: Path, case: Path, why: str, out: Outcome, messenger: bool = False) -> None:
    parent = store.parent_case(case, root)
    if parent is None:
        return
    ptodo = _todo(parent, out)
    for p in ptodo.phases:
        if case.name in p.waits:
            p.waits.remove(case.name)
            m = _next_number(parent, ptodo, p)
            p.items.append(grammar.Item(p.n, m, True, f"снято: {why}", 0,
                                        evidence=[("file", _child_readme_link(parent, case))]))
            p.items[-1].done_by = _child_sign(case, messenger)  # L8: the hand that ended the child, or «unknown» on a repair
    out.absorb(_write_todo(parent, ptodo))
    _write_readme(parent, _readme_text(parent, out), out)  # `ждёт:` of this child is drawn no more (F6)
    out.lines += log(parent, "DECISION", f"снято → {why} · {case.name}/").lines
    out.say(f"parent updated: {parent.name}")


def _deliver_to_parent(root: Path, case: Path, summary: str, out: Outcome, messenger: bool = False) -> None:
    """The parent's half of a close: the awaited phase stops waiting and gets the child's outcome as a done item, the
    parent's journal hears of it. One helper for both ends of a child — done and cancelled («снято: <why>», which the parent
    records as a DECISION) — and for a close whose parent half was cut off (L7): the parent hears the same either way."""
    if summary.startswith("снято: "):
        return _deliver_cancel_to_parent(root, case, summary[len("снято: "):], out, messenger)
    parent = store.parent_case(case, root)
    if parent is None:
        return
    ptodo = _todo(parent, out)
    awaited = False
    for p in ptodo.phases:
        if case.name in p.waits:
            awaited = True
            p.waits.remove(case.name)
            m = _next_number(parent, ptodo, p)
            # the child's outcome lands at the parent as a done item whose evidence is the child itself
            # (F20: the tool does not write a tick without a kind): file → the child's README
            p.items.append(grammar.Item(p.n, m, True, summary, 0,  # the agent's words only; the proof line names the case
                                        evidence=[("file", _child_readme_link(parent, case))]))
            p.items[-1].done_by = _child_sign(case, messenger)  # L8: the hand that ended the child, or «unknown» on a repair
    out.absorb(_write_todo(parent, ptodo))
    _write_readme(parent, _readme_text(parent, out), out)  # `ждёт:` of this child is drawn no more (F6)
    # the child always reports to its parent, however it was created (F18): an awaited child
    # closes the PROBLEM that spawned it, any other child lands as a RESULT
    out.lines += log(parent, "PROBLEM" if awaited else "RESULT",
                     (f"закрыто → {summary} · {case.name}/" if awaited else f"дело закрыто → {summary} · {case.name}/")).lines
    out.say(f"parent updated: {parent.name} — hand returns to the parent")


# ---- the owner closes the top of the tree (the owner's word, 2026-10-08: «yes» to the proposal after the live map) -------
# Items are accepted by a second hand, a phase's scope by the owner — and the case closed by one agent command. On the
# live map a fresh Sonnet accepted 45 items through subagents and closed the owner's «capital order» in eight minutes;
# every line was true, the whole said more than anyone had checked, and no door asked the owner. The truth is the
# owner's (the concept: «structure and freshness — the tool; truth — the owner»): a top case of the two-hands rule ends
# like an item — the agents' `el done` makes it READY, the owner's word closes it. A nested case is closed by its
# parent's acceptance, as before; a case without the rule closes as before.
READY_PREFIX = "ready: "


def _owner_closes(root: Path, case: Path) -> bool:
    return store.parent_case(case, root) is None and _case_two_hands(case)


# N.M in a sentence, or a range N.A-N.B / N.A-B — a full stop after it is the sentence's, a version like 1.78.0 is no step
NEXT_REF_RE = re.compile(r"(?<!\d)(?<!\d\.)(\d+)\.(\d+)(?:\s*[-–]\s*(?:(\d+)\.)?(\d+))?(?!\.?\d)")


# N.M.K in a sentence, or a range of sub-items N.M.A-N.M.B / N.M.A-B; a version 1.78.0 matches the form and names no
# sub-item (sub-items count from 1), so it judges nothing
SUB_REF_RE = re.compile(r"(?<![\w.])(\d+)\.(\d+)\.(\d+)(?:\s*[-–]\s*(?:(\d+)\.(\d+)\.)?(\d+))?(?!\.?\d)")


def _step_over(x: grammar.Item, two: bool) -> bool:
    """Is this step behind the work? Done — and under two hands accepted — or cancelled; with every sub-item so too."""
    if x.cancelled:
        return True
    return x.done and (not two or bool(x.accepted)) and all(_step_over(s, two) for s in x.subs)


def _stale_next_line(case: Path, todo: grammar.Todo, readme_body: str) -> Optional[str]:
    """`next:` is the agent's words, and el does not rewrite them; but when every step it names is over — its phase closed,
    or the item done — el says so (the radio, Codex #29, 2026-11-06: a close resumed phase 315 by itself, the thread showed
    315, and `next:` still offered the finished 318.1)."""
    parsed = grammar.parse_readme(readme_body)
    line = next((ln for ln in parsed.sections.get("State", []) if ln.startswith("- next: ")), "") if not parsed.errors else ""
    named = []  # (phase, item number or None for every item of a range)
    said = line[len("- next: "):]
    two = _two_hands(readme_body)
    over = []
    # sub-items named, one or a range under one item (Codex, acceptance of 71.6, rounds 1–4): the line stands while any of
    # them is not over. N.M.K is also how a version is written («Ship v1.1.1», «1.78.0–1.79.0»), so a sub-item can only
    # hold the line, never call it behind you — a false «over» sends the agent to overwrite a live step
    for n, m, a, n2, m2, b in SUB_REF_RE.findall(said):
        if n2 and (int(n2), int(m2)) != (int(n), int(m)):  # read as numbers: `1.1.1–01.01.2` is one item's (Codex, r5)
            continue  # a range across items is no step el reads — and judges nothing
        phase = todo.phase(int(n))
        if phase is None or phase.done:
            continue  # a closed phase's sub-items are folded into its file: `1.78.0` there may be a version (round 3)
        item = next((x for x in phase.items if x.m == int(m)), None)
        lo, hi = int(a), int(b) if b else int(a)
        if any(not _step_over(x, two) for x in (item.subs if item else []) if lo <= x.k <= hi):
            return None
    for n, a, n2, b in NEXT_REF_RE.findall(said):
        if n2 and n2 != n:
            return None  # a range across phases is not a step el reads
        named.append((int(n), int(a), int(b) if b else int(a)))  # a range names every item between (the second hand:
    if not named:  # «1.1-1.3» was read as 1.1 and 1.3, and 1.2 still open was skipped)
        return None
    for n, a, b in named:
        phase = todo.phase(n)
        if phase is None:
            return None  # a number el cannot place: not a step it can judge
        if phase.done:
            over.append(f"{n}.{a}" if a == b else f"{n}.{a}-{n}.{b}")
            continue
        its = [x for x in phase.items if a <= x.m <= b]
        # under two hands an item ends at its acceptance, not at done (a wall report, 2026-12-03: «next: accept 2.1–2.7 with
        # a fresh session» was called behind you while all seven stood [/] waiting for that very hand); an item is over with
        # its sub-items (Codex, acceptance of 71.6: [x] 1.1 over a [/] 1.1.1 was called behind you)
        if not its or any(not _step_over(x, two) for x in its):
            return None  # a named step still open or awaiting its second hand, or one el cannot find: the line stands
        over.append(f"{n}.{a}" if a == b else f"{n}.{a}-{n}.{b}")
    flight = _flying(case, todo)
    step = next((it for it in (flight.items if flight else []) if not it.done and not it.held), None)
    return (f"next: names {', '.join(dict.fromkeys(over))} — over ({'accepted' if two else 'done'}, or its phase closed); "
            f"the step it names is behind "
            f"you → el readme set next \"…\"" + (f" (in flight: {step.ref} «{order._short(step.text, 50)}»)" if step else ""))


def _ready_value(readme_body: str) -> str:
    parsed = grammar.parse_readme(readme_body)
    line = next((ln for ln in parsed.sections.get("State", []) if ln.startswith(f"- {READY_PREFIX}")), "") if not parsed.errors else ""
    return line[len(f"- {READY_PREFIX}"):].strip()


def _ready_words(value: str) -> str:
    """The agents' outcome on the `ready:` line, without its date and el's acceptance tail."""
    return re.sub(r"^\d{4}-\d{2}-\d{2} · ", "", grammar.CLOSED_TALLY_RE.sub("", value).strip())


def _case_promise_gate(case: Path, todo: grammar.Todo, readme_body: str) -> Optional[str]:
    """The case's own promise (L6) that holds its close — the refusal `el done` gives, or None. One owner for `done` and for
    the Order line that offers it (Codex, 2026-10-29: Order printed «el done "what came out"» over a promise no phase
    proved, and the printed command was refused)."""
    groups = _case_promise_groups(case, todo, readme_body)
    unproved = [members for members, st in groups if st != "proved"]
    if unproved and len(unproved[0]) > 1:  # a fork: either side proved in a phase closes it (the owner's word, 2026-10-09)
        fork = _fork_text([m[0] for m in unproved[0]])
        free = max((p.n for p in todo.phases), default=0) + 1
        return (f"cannot close the case: it promised the fork {fork} in Context and neither side is proved inside a phase "
                         f"→ prove one: a phase whose goal carries it, closed with its proof ({_carry_command(free, fork)}) · or "
                         f"correct the promise to what was proved, in the owner's words: {_promise_fix(unproved[0][0][1])}")
    unproved = [members[0] for members in unproved]
    if unproved:  # L6: the case's own promise holds its close, as a phase's goal holds the phase's (F12)
        (kind, what), where, status, refs = unproved[0]
        near = _near_promises(case, todo, kind, what)
        more = f" (+{len(unproved) - 1} more promise(s) unproved)" if len(unproved) > 1 else ""
        why = (f"phase {refs} carries it and did not prove it" if status == "promised"
               else "no phase proves it" + (f" — the phases promised {near}: the same in other words?" if near else ""))
        free = max((p.n for p in todo.phases), default=0) + 1
        return (f"cannot close the case: it promised {_slot(kind, what)} in Context and {why} → prove it: a phase whose "
                         f"goal carries {_slot(kind, what)}, closed with its proof ({_carry_command(free, _slot(kind, what))}) · or correct "
                         f"the promise to what was proved, in the owner's words: {_promise_fix(where)}{more}")
    return None


def _case_problems_unanswered(journal: grammar.Journal) -> List[grammar.Event]:
    """PROBLEMs no recipe answers, phase by phase — and a case's own `howto:` (written by `el done` outside every phase,
    p0) answers every PROBLEM of the case before it (a live wall report, 2026-11-05: the agents' done took --howto for
    the PROBLEMs it named, and the owner's close was refused on three of other phases it had never named)."""
    case_howto = next((k for k, e in enumerate(journal.entries) if e.phase == "p0"
                       and any(ev.type == "DECISION" and ev.text.startswith("howto:") for ev in e.events)), None)
    by_phase: Dict[str, List[grammar.Event]] = {}
    for k, e in enumerate(journal.entries):
        if case_howto is not None and k > case_howto:
            break  # entries run newest first: everything below the case's howto is answered by it
        by_phase.setdefault(e.phase, []).extend(e.events)
    return [ev for evs in by_phase.values() for ev in _unanswered_problems(evs)]


# ---- .someday: the ideas a case did not get to ------------------------------------------------------------------------
# The owner's word, 2026-11-12: «not every Later line is done in the case … when a case closes they just go to the store
# of ideas»; «a sub-case closes — its Later lines go to the case above; that one closes — they go up, to the level where
# .howto lies … a file per idea: why it came, its context — you read the list of files and you see the ideas»; «on start
# it walks the old cases and gathers them»; «.someday, beside .howto». Measured the same day: 93 closed cases on disk, 15
# of them still held open Later lines that `el done` had left `[ ]` — 8 different ideas, nobody to open them again.
SOMEDAY_DIR = ".someday"
SOMEDAY_FROM_RE = re.compile(r"(?m)^from: \[([^\]]+)\]\([^)]*\) · (L\d+) ·")
SOMEDAY_TITLE_RE = re.compile(r"(?m)^# (.*)$")


def _someday_dir(root: Path) -> Path:
    """`.someday/` beside `.howto/` — in the project that holds `.cases/` (`root` is that `.cases/`)."""
    return root.parent / SOMEDAY_DIR


def _case_key(root: Path, case: Path) -> str:
    """The name an idea's origin carries: the case's path under `.cases/` — nested cases of one name stay apart."""
    try:
        return case.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return case.name


def _ideas_carried(sd: Path) -> set:
    """(case, Lk) of every idea already in `.someday/` — what an idea is, whatever its file is called: a repeat of the
    close or of the gather finds it and writes nothing twice."""
    keys = set()
    for f in sorted(sd.glob("*.md")) if sd.is_dir() else []:
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        title = SOMEDAY_TITLE_RE.search(text)  # its words too: a number el once gave twice must not hide a new idea
        keys.update((c, k, title.group(1).strip() if title else "") for c, k in SOMEDAY_FROM_RE.findall(text))
    return keys


def _idea_title(it: grammar.Item, base: Path, sd: Path) -> str:
    """The idea's title as its file carries it — its words, links re-based into `.someday/`."""
    return _rewrite_links(it.text, base, new_base=sd)[0].strip()


def _write_idea(sd: Path, it: grammar.Item, key: str, readme: Path) -> Path:
    """One file per idea: its words as the title, where it came from (a link to the case), since when, why, its notes."""
    base = (_slug(it.text)[:60].strip("-") or "idea")
    f, k = sd / f"{base}.md", 2
    while f.exists():
        f, k = sd / f"{base}-{k}.md", k + 1
    rel = Path(os.path.relpath(readme, sd)).as_posix()
    moved = lambda t: _rewrite_links(t, readme.parent, new_base=sd)[0]  # its links follow it out of the case, re-based —
    # copied as written they would lead nowhere from .someday/ (a live copy, 2026-11-12: `[concept](../../X.md)`)
    lines = [f"# {_idea_title(it, readme.parent, sd)}", "", f"from: [{key}]({rel}) · L{it.m} · since {it.since or '?'} · carried {_now()[0]}"]
    lines += ([f"why: {moved(it.why)}"] if it.why else []) + [f"note: {moved(n)}" for n in it.notes]
    store.make_dirs(sd)
    store.write_file(f, "\n".join(lines) + "\n")
    return f


def _carry_later(root: Path, case: Path, out: Outcome) -> None:
    """At the close, the case's open Later lines go up the tree: a nested case gives them to its parent's general list
    (where they wait for the parent's boundaries, with where they came from), a top case writes each as a file into
    `.someday/`. The lines leave the closing case — no `[ ]` stays in a case nobody opens again — and its journal says
    where each went. Part of the close command: a refused close puts it all back."""
    todo = _todo(case, out)
    ideas = [it for it in todo.later if not it.done]
    if not ideas:
        return
    parent = store.parent_case(case, root)
    went: List[str] = []
    if parent is not None:
        for it in ideas:
            k = _next_later(parent, _todo(parent))
            origin = f"from [{case.name}]({Path(os.path.relpath(case / 'README.md', parent)).as_posix()}) L{it.m}" \
                     f" · since {it.since or '?'}"
            moved = lambda t: _rewrite_links(t, case, new_base=parent)[0]  # a link re-based into the parent's folder
            _add_later(parent, moved(it.text), None, moved(it.why) if it.why else "", [moved(n) for n in it.notes] + [origin],
                       "", "")
            went.append((it, f"{parent.name} L{k}"))
        out.say(f"carried {len(ideas)} Later line(s) to {parent.name}, its general list: "
                + ", ".join(w for _, w in went) + " — they wait for its boundaries")
    else:
        sd = _someday_dir(root)
        key, carried = _case_key(root, case), _ideas_carried(sd)
        files = []
        for it in ideas:
            if (key, f"L{it.m}", _idea_title(it, case, sd)) in carried:  # a repeat of a close cut off after the file
                went.append((it, ".someday/ (there already)"))
                continue
            f = _write_idea(sd, it, key, store.file_path(case, "README.md"))
            files.append(f.name)
            went.append((it, f".someday/{f.name}"))
        total = len(list(sd.glob("*.md"))) if sd.is_dir() else 0
        named = ", ".join(files[:3]) + (f" +{len(files) - 3} more" if len(files) > 3 else "")  # alike: a count, not a wall
        out.say(f"carried {len(ideas)} Later line(s) to .someday/: {named or 'there already'} — "
                f"{total} idea(s) there: ls .someday/ · el someday")
    todo.later = [it for it in todo.later if it not in ideas]
    out.absorb(_write_todo(case, todo))
    # the record in the form _next_later reads (`L3 «…»`), so a reopened case never gives a number twice (the second
    # hand, 2026-11-12: a new idea took L1 again and the close took it for «there already»); the body is bounded — the
    # first lines and the highest number always (fifteen lines made a DECISION past its limit, the close refused)
    rows = [order._short(f"L{it.m} «{order._short(it.text, 40)}» → {dest}", 150) for it, dest in went]  # under the wrap
    top = max(went, key=lambda w: w[0].m)
    shown = rows if len(rows) <= grammar.EVENT_BODY_LINES else (
        rows[:grammar.EVENT_BODY_LINES - 1] + [f"… +{len(rows) - grammar.EVENT_BODY_LINES + 1} · "
                                               f"L{top[0].m} «{order._short(top[0].text, 30)}» → {top[1]}"])
    log(case, "DECISION", f"на потом: {len(ideas)} идей ушли вверх по дереву, последняя L{top[0].m} "  # the headline is
        f"«{order._short(top[0].text, 24)}»\n" + "\n".join(shown), "p0")  # what _next_later reads; short — it never spills
    # into the body (the second hand, round 2: long titles pushed a sixth body line and the close was refused)


def _uncarried(root: Path) -> List[Tuple[Path, List[grammar.Item]]]:
    """Closed cases of the space whose open Later lines are not in `.someday/` — what an older el left `[ ]` at a close.
    Read without a write: the files are parsed as they lie, never through the stamp door."""
    carried, found = _ideas_carried(_someday_dir(root)), []
    for c in store.all_cases(root):
        try:
            if order.child_status(c)[0] != "closed":
                continue
            body, _ = stamp.split(store.file_path(c, "TODO.md").read_text(encoding="utf-8", errors="replace"))
            todo = grammar.parse_todo(body)
        except (OSError, StoreError, ValueError):
            continue
        if todo.errors:
            continue
        key, sd = _case_key(root, c), _someday_dir(root)
        left = [it for it in todo.later if not it.done and (key, f"L{it.m}", _idea_title(it, c, sd)) not in carried]
        if left:
            found.append((c, left))
    return found


def someday_order_line(root: Path) -> List[str]:
    """The entry's one line while ideas wait in closed cases: their count and the door that files them — the owner's
    «on start it walks the old cases and gathers them», said where it is seen, written by the command the agent runs."""
    try:
        left = _uncarried(root)
    except Exception:  # noqa: BLE001 — a line of the entry never breaks the entry
        return []
    n = sum(len(its) for _, its in left)
    return [f"{n} Later line(s) wait in {len(left)} closed case(s) — ideas not in .someday/ yet → el someday gather"] if n else []


def someday(root: Path, action: Optional[str] = None) -> Outcome:
    """`el someday` — the ideas in `.someday/`, a line each; `el someday gather` — the open Later lines of closed cases
    filed there, once each (the closed cases are not written: the file keeps where the idea came from)."""
    out = Outcome()
    sd = _someday_dir(root)
    if action not in (None, "", "gather"):
        raise StoreError(f"`{action}` — el someday lists the ideas in .someday/; el someday gather files the ideas of "
                         f"closed cases there", 2)
    if action == "gather":
        left = _uncarried(root)
        if not left:
            out.say("nothing to gather: no open Later line waits in a closed case outside .someday/")
            return out
        files = [_write_idea(sd, it, _case_key(root, c), store.file_path(c, "README.md")).name for c, its in left for it in its]
        named = ", ".join(files[:3]) + (f" +{len(files) - 3} more" if len(files) > 3 else "")
        out.say(f"gathered {len(files)} idea(s) from {len(left)} closed case(s) into .someday/: {named} — "
                f"the closed cases are not written; each file says where it came from")
        return out
    names = sorted(f for f in sd.glob("*.md")) if sd.is_dir() else []
    if not names:
        out.say("no ideas in .someday/ yet — a closing case carries its open Later lines there (el help someday)")
        return out
    out.say(f".someday/ — {len(names)} idea(s):")
    for f in names:
        try:
            head = next((ln[2:].strip() for ln in f.read_text(encoding="utf-8", errors="replace").splitlines()
                         if ln.startswith("# ")), "")
        except OSError:
            head = ""
        out.say(f"- {f.name} — {order._short(head, 90)}" if head else f"- {f.name}")
    out.say("an idea taken into work: el todo add later \"…\" in its case, or a phase; its file stays as the record")
    return out


def done(root: Path, case: Path, summary: str, howto: Optional[str] = None, by: Optional[str] = None) -> Outcome:
    out = Outcome()
    if by is not None and by != "owner":
        raise StoreError(f"`--by {by}` — a case is closed by the owner's word alone: el done --by owner \"his words\"; "
                         f"the agents' part ends at el done \"what came out\"", 2)
    recorded = _closed_words(_readme_text(case, out))
    if recorded:  # closed already: the only thing left to do is the parent's half, if it was cut off (L7)
        parent = store.parent_case(case, root)
        if parent is None or not any(case.name in p.waits for p in _todo(parent, out).phases):
            raise StoreError(f"{case.name} is closed already «{recorded}» — nothing to close, and no parent waits for it", 4)
        _deliver_to_parent(root, case, recorded, out, messenger=True)
        out.say(f"{case.name} was closed already — its outcome as recorded «{recorded}» is delivered to the parent; "
                f"nothing in {case.name} was written again")
        return out
    howto_text = _howto_text(case, howto) if howto else None
    todo = _todo(case, out)
    open_phases = [p for p in todo.phases if not p.done]
    if open_phases:
        raise StoreError("cannot close the case: open phases " + ", ".join(f"{p.n} {p.name}" for p in open_phases), 4)
    live = [(k.name, order.child_status(k)[0]) for k in order.child_cases(case, _is_project(case))]
    live = [f"{n} ({st})" for n, st in live if st != "closed"]
    if live:  # F20: a parent closes only when every child is done or cancelled; BROKEN holds it open (F18)
        raise StoreError("cannot close the case: nested cases still open — " + ", ".join(live) +
                         " → close each (el --case <name> done \"…\") or cancel it with a reason", 4)
    gate = _case_promise_gate(case, todo, _readme_text(case, out))
    if gate:
        raise StoreError(gate, 4)
    groups = _case_promise_groups(case, todo, _readme_text(case, out))  # a fork proved by one side says which, below
    words = " ".join(summary.split())
    _child_item_check(root, case, words, words, "summary", f"el done \"<the outcome in at most "
                      f"{grammar.TODO_ITEM_CHARS} chars>\"")
    owner_closes = _owner_closes(root, case)
    ready = _ready_value(_readme_text(case, out))
    if by == "owner" and not owner_closes:  # before the recipe question: an answer to it would not open this door
        raise StoreError(f"{case.name} closes by el done \"what came out\" — the owner's word closes a top case that asks "
                         f"two hands, once its agents made it ready", 2)
    if by == "owner" and not ready:  # (the second hand, 2026-11-06: the recipe door was printed first, then this refused)
        raise StoreError(f"the agents' part comes first — el done \"what came out\" makes {case.name} ready; then the "
                         f"owner's word closes it: el done --by owner \"his words\"", 4)
    journal = _journal(case, out)
    unanswered = _case_problems_unanswered(journal)
    if unanswered and not howto_text:  # P8 at the size of the case: what no phase close answered is asked once
        raise StoreError(f"cannot close the case: {len(unanswered)} PROBLEM(s) no recipe answers — «{order._short(unanswered[0].text, 60)}»: "
                         f"{HOWTO_ASK}: el done {_q(' '.join(summary.split()))}" + (f" --by {_q(by)}" if by else "")
                         + " --howto \"none: why\" (or the recipe path) — the call as given, with the question answered", 4)
    summary = " ".join(summary.split())
    if owner_closes and by is None:
        if ready:
            raise StoreError(f"{case.name} is ready since {ready.split(' · ', 1)[0]} and awaits the owner's word — tell him "
                             f"what came out; his word said to you: el done --by owner \"his words\" · work goes on: open "
                             f"a phase and the ready line goes by itself", 4)
        if howto_text:
            out.lines += log(case, "DECISION", f"howto: {howto_text}", "p0").lines  # the case's, not a phase's
        date, _ = _now()
        tally = _case_tally(case, todo, out)
        out.lines = log(case, "PHASE", f"дело готово, ждёт слова владельца → {summary}").lines + out.lines  # before the
        text = _set_state_line(_readme_text(case, out), READY_PREFIX,  # README: State is current as of this event
                               f"{date} · {summary}" + (f" · acceptance: {tally}" if tally else ""))
        text = _set_state_line(text, "next: ", None)  # what is next is the owner's word, said by the ready line
        _write_readme(case, text, out, anchor=True)
        out.say(f"ready: {case.name} — the agents' part is done; the owner closes it (this case's rule: two hands)",
                f"tell the owner what came out — his word said to you closes it: el done --by owner \"his words\"")
        return out
    owner_words = ""
    if by == "owner":  # the owner's word closes what the agents made ready: their outcome stays, his words are quoted
        owner_words = summary
        if not owner_words:
            raise StoreError("the owner's words, as he said them: el done --by owner \"…\"", 2)
        summary = _ready_words(ready) or summary
    if howto_text:
        out.lines += log(case, "DECISION", f"howto: {howto_text}", "p0").lines  # the case's, not a phase's
    date, _ = _now()
    tally = _case_tally(case, todo, out)
    _carry_later(root, case, out)  # the ideas it did not get to go up the tree — at the close itself, not at ready
    # the case's own line carries how its work was accepted; the parent draws its line about the child from it
    closed, shown = _closed_line(f"{date} · {summary}" + (f" · acceptance: {tally}" if tally else "")
                                 + (f" · closed by the owner: «{owner_words}»" if owner_words else ""))
    text = _set_state_line(_readme_text(case, out), "closed: ", shown)
    text = _set_state_line(text, "next: ", None)  # a closed case has no next step — the line would be a lie (2026-09-14)
    text = _set_state_line(text, READY_PREFIX, None)  # ready is over: the owner closed it
    text = _set_state_line(text, OWNER_PREFIX, None)  # nothing waits for the owner of a closed case (Codex, 2026-10-29)
    _write_readme(case, text, out, anchor=True)
    out.lines = log(case, "PHASE", f"дело закрыто → {summary}" + (f" · слово владельца: «{owner_words}»" if owner_words else "")).lines + out.lines
    _deliver_to_parent(root, case, summary, out)
    out.say(f"closed: {case.name}")
    if groups:  # a fork says its side
        def side(members):
            won = next(m for m in members if m[2] == "proved")
            head = _slot(*won[0]) if len(members) == 1 else f"the fork {_fork_text([m[0] for m in members])} — {_slot(*won[0])}"
            return head + (f" by phase {won[3]}" if won[3] else "")
        out.say(f"case promises: {len(groups)} of {len(groups)} proved — " + " · ".join(side(m) for m, _ in groups))
    if tally:
        out.say(f"acceptance: {tally} → the closed: line, drawn at the parent")
    return out


def case_reopen(root: Path, case: Path, why: str) -> Outcome:
    """A closed case goes on (the owner's word, 2026-10-14: «a new phase in a closed case is refused, it says to open the
    case; when the case is open, the phase is added»): the `closed:` line goes, a DECISION says why, and the case takes new
    phases again; it closes later the way it closed before. The parent draws its line about it from its README — open
    again; a closed parent is opened first, so that nothing open lies under a closed node."""
    out = Outcome()
    why = " ".join(why.split())
    recorded = _closed_words(_readme_text(case, out))
    if not recorded:
        raise StoreError(f"{case.name} is open — nothing to reopen; new work: el phase plan N \"Name\" --goal \"…\"", 4)
    if not why:
        raise StoreError("reopen needs a reason: el case reopen \"why the case goes on\"", 2)
    parent = store.parent_case(case, root)
    if parent is not None and _closed_words(_readme_text(parent, out)):
        raise StoreError(f"the parent {parent.name} is closed — open it first, then this one: el --case {store.case_arg(parent, root)} case "
                         f"reopen \"why it goes on\"", 4)
    text = _set_state_line(_readme_text(case, out), "closed: ", None)
    _write_readme(case, text, out, anchor=True)
    out.lines = log(case, "DECISION", f"дело открыто заново → {why} (было закрыто: «{recorded}»)").lines + out.lines
    if parent is not None:
        _refresh_readme(parent, out)
    out.say(f"reopened: {case.name} — the closed line is history in the journal; new work: el phase plan N \"Name\" --goal "
            f"\"…\" · el phase open N")
    return out


# ---- rename: the name follows the work, on the owner's word ------------------------------------------------------------
# A report of 2026-12-04: a case opened about one person's pension widened to a couple's whole retirement; its name said the
# narrow thing at the first line of every entry, and no door renamed it — the way round was `mv` by hand and a README
# rewritten past el. The owner's word the same day: a case is renamed only on his direct word to THIS rename — «yes, rename
# it», never a general one. el cannot hear the owner, and does not judge words: it names the rename as a question the
# owner answers, takes the answer as said (`--by owner "…"`), and the journal keeps the rename and the words side by side,
# where the owner reads them. The folder keeps its date of birth; links into it follow it — in every case of the space and
# in `.someday/` — and so does every session's hand; a file el does not write (CLAUDE.md, a recipe, a person's card) is named.
RENAME_GENERAL = "a general word is not one — «do everything», a standing goal, an approve of other work"
RENAME_PLACEHOLDER_RE = re.compile(r"^(?:…|\.\.\.|<[^<>]*>)$")
# The owner's word to a rename (his rule, 2026-12-04: «a direct confirmation — something like „yes, rename“ — never a general
# word»). el cannot hear him and does not read meaning; it holds a closed form, as the kinds of a proof are closed. The
# question is el's — it names the old name and the new one; `--by owner` carries his ANSWER to it, and the answer
#   · begins with a plain yes (RENAME_YES), and
#   · speaks of the rename — the verb (rename · переименуй …) or the new name itself.
# «да, переименуй» is the owner's own example. A general word does not begin with a yes or does not speak of a rename
# («do everything», «yes, do everything», «you may rename any case»); a no, a doubt, a question do not begin with a yes.
# Ten rounds of Codex's acceptance (2026-12-04) found a new phrasing past every reading of a question and its answer inside
# the words — names with `?` and dots, quotes, «？», a no after a question — so the words are no longer parsed for one: the
# question is el's own, said in its refusal. The bound, said in the journal: a yes taken back further on, or a yes to
# another name, passes as forged words would — the answer stands quoted beside the rename, where the owner reads it. The
# list grows from live cases, never from a guess.
RENAME_YES = ("yes", "yeah", "yep", "да", "ага", "угу", "конечно", "согласен", "согласна")
RENAME_NO_RE = re.compile(r"(?<![\w'])(?:no|not|nope|never|cannot|dont|нет|не|ни|никак|нельзя)(?![\w'])|\w+n't(?!\w)", re.I)
RENAME_VERB_RE = re.compile(r"re[-–—]?nam|переимен", re.I)  # `re–name` with a dash too (Codex, r34)  # `re-name`, any hyphen read as `-` first (Codex, r11, r14, r15)


_PLAIN = str.maketrans({"’": "'", "ʼ": "'", "‘": "'", "‐": "-", "‑": "-", "‒": "-", "－": "-", "−": "-", "﹣": "-",
                        "／": "/", "⁄": "/", "∕": "/",  # a slash of any keyboard (`Yes／no` — Codex, r16)
                        "\u00ad": None, "\u200b": None, "\u200c": None, "\u200d": None, "\u2060": None, "\ufeff": None})
# invisible marks (a soft hyphen in `re\u00adname` — r16) are not letters of a word


def _plain_quotes(text: str) -> str:
    """Apostrophes, hyphens and slashes read alike, whatever the keyboard typed (`What’s`, `re‑name`, `re－name`, `Yes／no`
    — Codex, r5, r14–r16); every invisible format mark goes — a soft hyphen, a direction mark, a zero-width space (Unicode
    category Cf; r16, r18), by its class, not by a list; the dashes that separate clauses (— –) stay what they are."""
    text = unicodedata.normalize("NFC", text)  # one spelling of a letter: `é` composed or not (Codex, r20)
    return "".join(ch for ch in text.translate(_PLAIN) if unicodedata.category(ch) != "Cf")


def _is_question_mark(ch: str) -> bool:
    """Any question mark Unicode knows — `?`, `？`, `﹖`, `¿`, `؟` … (Codex, r18) — by its name, not by a list."""
    return "QUESTION MARK" in unicodedata.name(ch, "")


def _masked_names(words: str, names: Sequence[str], start: int = 0) -> str:
    """The words as plain text with the names masked in place, same length — what is left is the answer's own words: a
    `?`, a dot, a «No» inside a name (`No More Delays`, `Where next?`) are the name's (Codex, r4–r9, r30). `names` is
    (new title, new folder, old title, old folder): the new name is the answer's subject and is masked wherever it stands
    after the answer's first word (`Yes?` renamed «Yes?» is a question, not a yes and a name at once — r34), its slug too
    (`no-more-delays`); a name that is nothing but a «no» is never masked — it would hide a real one (r34; «Yes, rename
    it» answers such a rename). The old name enters an answer only from el's question, quoted — masked there only (r9, r32)."""
    plain = _plain_quotes(words)
    head, masked = plain[:start], plain[start:]
    hide = lambda m: "x" * len(m.group(0))
    named = [_plain_quotes(x) for x in names if x]
    anywhere = {n for n in named[:2] if not _only_a_no(n)}
    anywhere |= {_slug(n) for n in list(anywhere) if _slug(n)}
    quoted = set(named[2:]) - set(named[:2])
    for n in sorted(quoted, key=len, reverse=True):
        masked = re.sub(rf"([\"«“'‘]){re.escape(n)}([\"»”'’])", hide, masked, flags=re.I)
    for n in sorted(anywhere, key=len, reverse=True):  # as a whole word: a name «O» is not the `o` of «no» (Codex, r35)
        masked = re.sub(rf"(?<![^\W_]){re.escape(n)}(?![^\W_])", hide, masked, flags=re.I)
    return head + masked


def _only_a_no(name: str) -> bool:
    """Is the name nothing but negation words (`No`, `Нет`)?"""
    ws = re.findall(r"[^\W_]+", name)
    return bool(ws) and all(RENAME_NO_RE.fullmatch(w) for w in ws)


def _rename_yes_word(words: str, names: Sequence[str] = ()) -> Optional[re.Match]:
    """The answer's first word when it is a plain yes standing on its own — not `Yes/no`, `Yes?`, `yes or …` (Codex, r11–r20);
    what follows it is read with the names masked."""
    plain = _plain_quotes(words)
    # the word ends at anything but a letter, a `/` or a question mark — `Yes… rename it`, `Yes． Rename it` (r12, r13)
    m = re.match(r"[\W_]*([^\W_]+)(?=[^\w/]|$)", plain)
    if not m or m.group(1).casefold() not in RENAME_YES:
        return None
    after = plain[m.end():m.end() + 2]  # a dash of any kind (Unicode Pd) joining more letters makes another word —
    if len(after) == 2 and unicodedata.category(after[0]) == "Pd" and after[1].isalpha():  # `Yes-ish`, `Yes–ish`,
        return None                                                                         # `Yes―ish` (r37, r38, r40)
    rest = _masked_names(words, names, m.end())[m.end():]  # «yes or …», «Yes / …», «Yes ?» are no yes — read past the
    # spaces, quotes and brackets that close the yes, by their Unicode class (Z, Pi, Pf, Pe, and the plain " '):
    # «“Yes” / “maybe”», «„Да“ / „может быть“» (Codex, r39, r40)
    k = 0
    while k < len(rest) and (rest[k] in "\"'" or unicodedata.category(rest[k])[0] == "Z" or rest[k].isspace()
                             or unicodedata.category(rest[k]) in ("Pi", "Pf", "Pe")):
        k += 1
    lead = rest[k:]
    if (re.match(r"[\W_]*(?:or|или|либо)\b", rest, re.I) or lead.startswith("/")
            or (lead[:1] and _is_question_mark(lead[0]))):
        return None
    return m


def _rename_says_yes(words: str, names: Sequence[str] = ()) -> bool:
    """Does the owner's answer begin with a plain yes — and hold no question and no «no» anywhere outside the names? Where
    a question or a «no» stands in a sentence cannot be read without reading meaning (Codex, rounds 12–15 and 28–29:
    «Yes, or no?», «„Да“ или „нет“?», «Yes and… no»), so their presence refuses: a yes with a question or a «but not …»
    is quoted alone — a false refusal costs one call, a question or a no taken for a yes moves the case without his word."""
    m = _rename_yes_word(words, names)
    if m is None:
        return False
    masked = _masked_names(words, names, m.end())
    return not any(_is_question_mark(ch) for ch in masked) and not RENAME_NO_RE.search(masked)


def _names_the_rename(words: str, title: str, folder: str = "") -> bool:
    """Does the answer speak of the rename after its yes — the verb, or the new name as whole words (as el spells it into
    the folder, or as written where it spells none: `新案内` — r9)? The yes itself is not the name (`Yes` for a case
    renamed «Yes» — r11), and a name inside a longer word is not the name (`cafeteria` for «Cafe» — r11)."""
    m = _rename_yes_word(words)
    rest = _plain_quotes(words)[m.end():] if m else words
    if RENAME_VERB_RE.search(rest):
        return True
    named = _slug(title)
    if named and f"-{named}-" in f"-{_slug(rest)}-":
        return True
    if folder and f"-{folder.lower()}-" in f"-{_slug(rest)}-":  # the new folder as el's question prints it — its date is the
        return True  # case's own, not the title's (`2025-01-01 Bakery` → `2026-12-04-bakery`; Codex, r33)
    fold = lambda t: " ".join(unicodedata.normalize("NFC", _plain_quotes(t)).casefold().split())
    return bool(fold(title)) and re.search(rf"(?<!\w){re.escape(fold(title))}(?!\w)", fold(rest)) is not None


def _rename_folder(case: Path, name: str) -> str:
    """The folder of the renamed case: its own date of birth, the new words transliterated (L2) — a date the words begin
    with belongs to the name, the folder keeps the date the case was born with. Letters only in another case than the
    folder has (a legacy `2026-01-01-Shop` → «shop»): the folder stays — existing folders are not respelled (L2)."""
    m = re.match(r"^(\d{4}-\d{2}-\d{2})[\s_:–—-]+(?=\S)", name.strip())
    words = name.strip()[m.end():] if m else name
    folder = f"{case.name[:10]}-{_slug(words)}"
    if not store.CASE_NAME_RE.match(folder):
        raise StoreError(f"`{name.strip()}` leaves no folder name: nothing in it became letters or digits (L2) — nothing "
                         f"was written", 2, recovery='name it in words: el case rename "contract with the builder" --by owner "…"')
    return case.name if folder.lower() == case.name.lower() else folder


def _retitled(text: str, line: str) -> str:
    """The file with `line` as its first line, `# <title>` (F0) — the rest as it is."""
    _, sep, rest = text.partition("\n")
    return line + (sep + rest if sep else "\n")


def _folder_parts(path: str, base: Path, folder: Path) -> List[int]:
    """The parts of a link's path, as written from `base`, that name `folder` — each one whose own folder is the folder's
    real parent and whose name is the folder's in a spelling the file system reads as it (`…-SHOP`, `/var` for
    `/private/var`): asked of the file system before the move, the parts before it read as the system reads them, never
    normalized by hand (Codex, acceptance of 72.1, r7: `alias/../source.md` normalized by hand named another file). Every
    such part, not the first only (`<old>/../<old>/README.md` — r8). Empty: no part does."""
    real = Path(os.path.realpath(folder))
    fold = lambda n: unicodedata.normalize("NFC", n).casefold()
    parts = path.split("/")
    start = Path("/") if path.startswith("/") else base
    found = []
    for i, part in enumerate(parts):
        if not part or part in (".", "..") or fold(part) != fold(real.name):
            continue
        before = start.joinpath(*parts[:i]) if i else start
        try:  # the folder's parent asked of the file system too: `.CASES` on one that reads letters' case as one (r9)
            if os.path.samefile(before, real.parent) and os.path.samefile(before / part, real):
                found.append(i)
        except (OSError, ValueError):
            continue
    return found


def _rebase_case_links(text: str, base: Path, old: Path, new: Path, names: Dict[str, str],
                       journal: bool = False) -> Tuple[str, int]:
    """Links in `text` (a file lying in `base`, before the move) that lead into the renamed case `old` take its new name in
    the one part of their path that names the folder — everything else stays as written: the folder keeps its place, so
    the same path with the new name leads to the same file from wherever the link lies, inside the case or out (Codex,
    acceptance of 72.1, r7: a path rebuilt from its normalized target led to another file through a link folder). A link
    whose name spelled the case — `[<folder>](<folder>/README.md)` as el draws a case, a nested case's `parent:` line,
    `[<path in .cases>](…)` in `.someday/` — takes the new spelling (`names`); a name in other words is the writer's and
    stays. Returns (text, links rewritten). URLs, anchors and links in code are left alone, as `mv` leaves them."""
    real = os.path.realpath(old)
    edits, count = [], 0
    for x in order.links(text, journal):
        t = order.link_parts(x.target, base)
        if t is None:
            continue
        ks = _folder_parts(t.path, base, old)
        path = t.path
        if ks:
            parts = path.split("/")
            for k in ks:
                parts[k] = new.name
            path = "/".join(parts)
        name = text[slice(*x.name)] if x.name else None
        named = name
        if name is not None and (ks or _leads_into(base / t.path, real)):
            named = names.get(name) or next((v + name[len(q):] for q, v in names.items() if name.startswith(q + "/")), name)
        edits += [(x.start, x.end, t.with_path(path, x.definition))] if path != t.path else []
        edits += [(*x.name, named)] if named != name else []
        count += path != t.path or named != name
    return order.edited(text, edits), count


def _leads_into(p: Path, real: str) -> bool:
    """Does `p` lead into the folder whose real path is `real` — read by the file system (a nested case's `../README.md`)?"""
    try:
        to = os.path.realpath(p)
    except (OSError, ValueError):
        return False
    return to == real or to.startswith(real + os.sep)


def _inside(target: Path, folder: Path) -> Optional[Path]:
    """`target` relative to `folder` when its path leads into it — the folder spelled in any letters' case or Unicode form
    where the file system reads them as one (`…-SHOP/README.md` on macOS is inside `…-shop`; Codex, acceptance of 72.1),
    asked of the file system, never assumed. An alias under another name is not the folder's spelling. None otherwise."""
    try:
        return target.relative_to(folder)
    except ValueError:
        pass
    depth = len(folder.parts)
    if len(target.parts) < depth or Path(*target.parts[:depth - 1]) != folder.parent:
        return None
    head = folder.parent / target.parts[depth - 1]
    fold = lambda n: unicodedata.normalize("NFC", n).casefold()
    try:
        if fold(head.name) == fold(folder.name) and head.exists() and os.path.samefile(head, folder):
            return Path(*target.parts[depth:]) if len(target.parts) > depth else Path(".")
    except (OSError, ValueError):
        pass
    return None


def _links_old_place(text: str, old_name: str) -> bool:
    """Does `text` still hold a link into the old folder after el's rewrite — in a form el's link reader does not rewrite
    yet: a target with a space or a title, a reference definition (L15, L23; Codex, acceptance of 72.1, r6: a `file:` proof
    with a space in its path)? Code is an example, not a link."""
    o = re.escape(old_name)
    prose = "".join(seg for seg, code in order.outside_code(text) if not code)
    return bool(re.search(rf"\]\(\s*<?[^)\n]*?(?<![\w-]){o}(?![\w-])", prose, re.I)
                or re.search(rf"^\s*\[[^\]\n]+\]:\s*<?\S*?(?<![\w-]){o}(?![\w-])", prose, re.I | re.M))


def _dangles_after(q: Path, folder: Path, new: Path) -> bool:
    """Does the link `q` lead nowhere once `folder` moves to `new`? Read before the move, by the file system, with the one
    reader of a path's parts the links of documents follow (`_folder_part`): a link whose path names the folder — absolute,
    or relative through its name, in any spelling the file system reads as it — names a place that will be gone; a link
    outside the folder that resolves into it through an alias dangles with the alias (Codex, 72.1, r2–r7). A relative link
    inside that does not name the folder moves with what it names."""
    try:
        said = os.readlink(q)
    except OSError:
        return False
    if _folder_parts(said, q.parent, folder):
        return True
    real = os.path.realpath(folder)
    return not _leads_into(q.parent, real) and _leads_into(q, real)


def _project_markdown(project: Path, cases: Optional[set] = None) -> List[Path]:
    """Markdown files of the project that no case holds — beside the cases (`.cases/RULES.md`), in the project's folders
    (`docs/handbook.md`), the recipes, the people cards — and the agent's instruction files anywhere, a case's hidden
    folder too. Never inside `.git`, a dependency tree or a case's own documents (the rename reads those itself)."""
    found: List[Path] = []
    stack = [(project, False)]
    while stack:
        d, in_case = stack.pop()
        try:
            entries = list(os.scandir(d))
        except OSError:
            continue
        for e in entries:
            try:
                if e.is_dir(follow_symlinks=False):  # a case is what el finds as one — a dated folder under docs/ is a
                    if e.name != ".git" and e.name not in store.DEPENDENCY_DIRS:  # folder (Codex, r28)
                        here = os.path.realpath(e.path)
                        stack.append((Path(e.path), in_case or (here in cases if cases is not None else
                                                                store.is_case_dir(Path(e.path)))))
                elif e.is_file() and e.name.lower().endswith(".md") and (not in_case or e.name.lower() in INSTRUCTION_NAMES):
                    found.append(Path(e.path))
            except OSError:
                continue
    return found


def _project_links(project: Path) -> List[Path]:
    """Every symbolic link in the project that opens now — the cases (hidden folders too), `.someday/`, the project's own
    folders (`tools/alias` — Codex, 72.1, r8); never inside `.git` or a dependency tree. One cheap walk: a link is told by
    its directory entry."""
    found: List[Path] = []
    stack = [project]
    while stack:
        d = stack.pop()
        try:
            entries = list(os.scandir(d))
        except OSError:
            continue
        for e in entries:
            try:
                if e.is_symlink():
                    if os.path.exists(e.path):
                        found.append(Path(e.path))
                elif e.is_dir(follow_symlinks=False) and e.name != ".git" and e.name not in store.DEPENDENCY_DIRS:
                    stack.append(Path(e.path))
            except OSError:
                continue
    return found


def _dangling_now(links: List[Path], old: Path, new: Path) -> List[Path]:
    """Of the links that opened before the move, those that open no more — each where it lies now. Measured, not
    predicted: a chain (`chain → direct → <old>`), an alias, a link through another spelling of the path all show here
    the same way (Codex, acceptance of 72.1, r2–r8). el names them and writes no link of anyone's."""
    gone = []
    for q in links:
        now = _under_moved(q, old, new)
        if now.is_symlink() and not os.path.exists(now):
            gone.append(now)
    return gone


def _absolute_case_files(case: Path, new: Path) -> List[Path]:
    """The three files of the renamed case, or of a case inside it, that are links leading nowhere once the folder moves —
    by an absolute path, or a relative one through the old name (Codex, acceptance of 72.1, r4, r6): the rename would fail
    half-way, so it is refused first."""
    found = []
    for c in [case] + [d for d in store.scan(store.find_root(case))[0] if case.resolve() in d.resolve().parents]:
        for fname in store.FILES:
            f = store.file_path(c, fname)
            if f.is_symlink() and _chain_dangles(f, case, new):
                found.append(f)
    return found


def _chain_dangles(f: Path, folder: Path, new: Path, depth: int = 0) -> bool:
    """Does a link lead nowhere after the move through any link on its way — a link of the chain (`TODO.md → data/alias →
    <old>/…` — Codex, 72.1, r16) or a folder link inside a path it names (`alias/plan.md`, `alias → <old>/data` — r17)?
    Each link is asked as `_dangles_after` asks one."""
    q, seen = f, set()
    for _ in range(40):
        if depth > 8 or not q.is_symlink() or q in seen:
            return False
        seen.add(q)
        if _dangles_after(q, folder, new):
            return True
        try:
            nxt = Path(os.path.join(q.parent, os.readlink(q)))
        except OSError:
            return False
        for k in range(1, len(nxt.parts)):  # the folders on the way, a link among them asked the same way
            part = Path(*nxt.parts[:k])
            if part.is_symlink() and _chain_dangles(part, folder, new, depth + 1):
                return True
        q = nxt
    return False


def _rename_owned(c: Path, name: str, text: str, old: Path, new: Path, names: Dict[str, str],
                  is_parent: bool = False) -> Tuple[str, str, int]:
    """One of the three files of case `c` with what it says of the renamed case following it: (with the names, with the
    old names kept, how many places changed) — its links, and what names the case by its folder alone: the bare names el
    wrote before 1.31.0 and an item's `— after: <case>` (F19). A bare name is the parent's to read — another case with a
    child of the same folder name means its own child (Codex, acceptance of 72.1, r27): only the parent's file changes."""
    plain = grammar.mend_cuts(text) if name == "JOURNAL.md" else text  # a link el once cut is found whole (2026-10-15)
    parts = order.journal_parts(plain) if name == "JOURNAL.md" else [plain]  # the journal event by event, as Order reads it
    event = name == "JOURNAL.md"
    full_parts = [_rebase_case_links(part, c, old, new, names, event) for part in parts]  # (Codex, acceptance of 76: a backtick
    full, n = "".join(x for x, _ in full_parts), sum(k for _, k in full_parts)  # left open crossed into the next event)
    bare = "".join(_rebase_case_links(part, c, old, new, {}, event)[0] for part in parts)
    link = _case_link(new.name, _is_project(c))
    subs = []
    if name == "README.md":  # the child's `parent:` and the parent's `ждёт:`, as bare names
        if c.parent.resolve() == old.resolve():
            subs.append((rf"^- parent: {re.escape(old.name)}( · .*)?$", lambda m: f"- parent: [{new.name}](../README.md){m.group(1) or ''}"))
        if is_parent:
            subs.append((rf"^- ждёт: {re.escape(old.name)}$", lambda m: f"- ждёт: {link}"))
    if name == "TODO.md" and is_parent:
        subs.append((rf"^  - waits: {re.escape(old.name)}$", lambda m: f"  - waits: {link}"))
        # an item that waits for the child by its folder name (`el todo after 1.1 <case>`) waits for it under its new one
        subs.append((rf"^(.* — after: (?:[^—\n]*?, )?){re.escape(old.name)}((?:, [^—\n]*)?(?: — .*)?)$",
                     lambda m: f"{m.group(1)}{new.name}{m.group(2)}"))
    for pattern, repl in subs:
        full, k = re.subn(pattern, repl, full, flags=re.M)
        bare = re.sub(pattern, repl, bare, flags=re.M)
        n += k
    if name == "JOURNAL.md" and n:
        full, bare = _rewrap_events(full), _rewrap_events(bare)  # a headline el's rewrite pushed past F7 wraps
    return full, bare, n


INSTRUCTION_NAMES = {n.lower() for n in onboarding.FILES}  # CLAUDE.md · AGENTS.md · GEMINI.md, in any letters' case


def _from_before_el(c: Path) -> bool:
    """Is `c` a case el does not write into until migrated — a file outside the grammar, or one el cannot read as text at
    all? One reader for every place the rename asks (Codex, acceptance of 72.1, r24: the case's own files; r25: its
    parent's — the same question asked a second time, without the guard)."""
    for n in store.FILES:
        f = store.file_path(c, n)
        try:
            if f.exists():
                f.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            return True  # not text el reads: el writes nothing into it
        except OSError:
            return True
    return any(migrate.legacy_reason(c, n) for n in store.FILES)


def _read_loose(f: Path) -> str:
    """A file el only reads to name it — lower-cased, bad bytes replaced, "" when it cannot be read."""
    try:
        return f.read_bytes().decode("utf-8", errors="replace").lower()
    except OSError:
        return ""


def _other_names(f: Path) -> bool:
    """Does the file have another name (a hard link)? Written, the other name — anywhere — would change with it."""
    try:
        return f.stat().st_nlink > 1
    except OSError:
        return False


def _doc_case(root: Path, f: Path) -> Optional[Path]:
    """The case a document lies in — the innermost case folder above it; the project case of root mode for a document of
    the project (Codex, acceptance of 72.1, r2: its proof read as changed); None elsewhere (`.someday/`)."""
    for d in f.parents:
        if d == root:
            return None
        if d == root.parent:
            return store.project_case(root)
        if store.is_case_dir(d):
            return d
    return None


def _under_moved(p: Path, old: Path, new: Path) -> Path:
    """Where `p`, taken before `old` moved to `new`, lies now — its folders resolved, `p` itself not: a link inside the case
    moves with it, whatever it points at (Codex, acceptance of 72.1, r3)."""
    real, frm = Path(os.path.realpath(Path(p).parent)) / Path(p).name, Path(os.path.realpath(old))
    try:
        return new / real.relative_to(frm)
    except ValueError:
        return p


def _names_left_outside(root: Path, old_name: str) -> List[str]:
    """Files el does not write that still spell the old folder — `path:line`, from where el runs: the project's top markdown
    files (CLAUDE.md, AGENTS.md, a README of the project), its recipes in `.howto/`, the people cards (el writes nothing into
    a card, L10). el names them; the agent edits them."""
    project = root.parent
    pc = store.project_case(root)
    own = {store.file_path(pc, n).resolve() for n in store.FILES} if pc is not None else set()
    cases = {os.path.realpath(c) for c in store.all_cases(root) if not _is_project(c)}
    candidates = [f for f in _project_markdown(project, cases) if f.resolve() not in own]  # every markdown file outside the
    # cases — `docs/handbook.md`, `.cases/RULES.md` (Codex, r27) — and instruction files anywhere, in any letters' case
    howto = project / ".howto"
    if howto.is_dir():
        candidates += sorted(f for f in howto.rglob("*.md") if f.is_file())
    candidates += store.people_cards(root)
    found: List[str] = []
    for f in candidates:
        try:  # bad bytes replaced: a file el only reads to name it is named whatever else it holds (Codex, r19)
            lines = f.read_bytes().decode("utf-8", errors="replace").split("\n")
        except OSError:
            continue
        spelled = re.compile(rf"{re.escape(old_name)}(?![\w-])", re.I)  # the folder in any letters' case (r17), not a
        # longer name that begins with it
        found += [f"{_from_cwd(f)}:{i}" for i, ln in enumerate(lines, 1) if spelled.search(ln)]
    return found


def _from_cwd(path: Path) -> str:
    try:
        return Path(os.path.relpath(path, Path.cwd())).as_posix()
    except ValueError:
        return str(path)


def case_rename(root: Path, case: Path, name: str, by: Optional[str], said: str) -> Outcome:
    """The case's name follows its work (a report and the owner's word, 2026-12-04): the README title and the titles of
    TODO and JOURNAL say the new name, the folder takes it with its date of birth kept, every link into the case follows it
    — in each case of the space, in `.someday/` — and so does every session's hand on it; the journal keeps the old name,
    the new one and the owner's words. Only on the owner's direct word to this rename: without it, el asks nothing of the
    files and prints the question to put to him. The project case of root mode is the project's folder: its title only."""
    out = Outcome()
    title = " ".join((name or "").split())
    if not title:
        raise StoreError("usage: el case rename \"<the new name>\" --by owner \"<the owner's words to this rename>\"", 2)
    readme_body = _readme_text(case, out)
    first = readme_body.split("\n", 1)[0]
    old_title = first[2:].strip() if first.startswith("# ") else case.name
    project = _is_project(case)
    folder = case.name if project else _rename_folder(case, title)
    if grammar.is_closed(readme_body):
        arg = store.case_arg(case, root)
        raise StoreError(f"{case.name} is closed — el renames an open case; it goes on? el --case={_word(arg)} case reopen "
                         f"\"why it goes on\", then the rename", 4)  # a name with a space, quoted (Codex, r12)
    if folder == case.name and title == old_title:
        raise StoreError(f"the case is named «{title}» already, folder {case.name} — nothing to rename, nothing was written", 4)
    new = case.parent / folder
    moves = folder != case.name
    if moves and (new.exists() or new.is_symlink()):
        raise StoreError(f"{_from_cwd(new)} already exists — another name, or that folder moved away first; nothing was "
                         f"written", 4)
    question = (f"rename the case \"{old_title}\" to \"{title}\"" + (f" — folder {case.name} → {folder}" if moves else "")
                + "?")
    by = (by or "").strip()
    words = " ".join((said or "").split())
    # the case named on the door itself: run as printed from another hand, it renames this case and no other (Codex, 72.1)
    here = f"el --case={_word(store.case_arg(case, root))} case"
    # a name that begins with a dash is read as an option: the options go first and `--` ends them — the one order the
    # argparse of Python 3.9 reads too (Codex, acceptance of 72.1, r2)
    door = (f"{here} rename {_q(title)} --by owner \"<the owner's words, as said>\"" if not title.startswith("-") else
            f"{here} --by owner rename -- {_q(title)} \"<the owner's words, as said>\"")
    if by.lower() != "owner" or not words:
        who = (f"--by {by} is not the owner's word; " if by and by.lower() != "owner" else
               "the owner's words are missing; " if by else "")
        raise StoreError(f"a case is renamed only on the owner's direct word to this rename — {who}nothing was written\n"
                         f"  ask the owner, and wait for the answer: {question}\n"
                         f"  {RENAME_GENERAL}; the answer, as said:", 4, recovery=door)
    if RENAME_PLACEHOLDER_RE.match(words):
        raise StoreError(f"«{words}» is the place for the owner's words, not his words — ask: {question} — nothing was "
                         f"written", 4, recovery=door)
    # every name el prints in its question — the folders too, when the folder moves (Codex, r31; root mode prints none — a
    # project folder «Yes?» hid the answer's question, r33): the new ones first, masked anywhere; the old ones where quoted
    known = (title, folder if moves else "", old_title, case.name if moves else "")
    yes = _rename_says_yes(words, known)
    if not yes or not _names_the_rename(words, title, folder if moves else ""):
        what = ("does not speak of the rename" if yes else "holds a question or a no"
                if _rename_yes_word(words, known) is not None else "does not begin with a yes")
        raise StoreError(f"«{words}» {what} — the owner's rule (2026-12-04): his direct yes to THIS rename, «yes, rename "
                         f"it», never a general word; a no, a doubt, a question are not his yes — nothing was written\n"
                         f"  ask the owner: {question}\n"
                         f"  his answer, quoted — a plain yes first (yes · да · ага · согласен …), the rename in it "
                         f"(rename · переименуй, or the new name), no question and no «no»: --by owner \"да, "
                         f"переименуй\"", 4,
                         recovery=door)
    parent = store.parent_case(case, root)
    touched: List[str] = []
    base = store._hands_base()
    if moves and base is not None and _inside(Path(os.path.realpath(base)), Path(os.path.realpath(case))) is not None:
        raise StoreError(f"el keeps its sessions' memory inside this case ({base}, EL_HANDS_DIR) — the move would carry it "
                         f"away and every hand with it; nothing was written: keep it outside the cases (unset EL_HANDS_DIR, "
                         f"or point it elsewhere), then the rename", 4)  # Codex, acceptance of 72.1, r19
    stuck = _absolute_case_files(case, new) if moves else []
    if stuck:
        def rel(f: Path) -> str:  # a target that begins with a dash reads as an option to ln (Codex, 72.1, r10); read
            r = os.path.relpath(os.path.realpath(f), os.path.realpath(f.parent))  # from the real folder: `.cases` may
            # itself be a link (r19)
            return r if not r.startswith("-") else f"./{r}"
        fixes = " && ".join(f"ln -sfn {_word(rel(f))} {_word(_from_cwd(f))}" for f in stuck)
        raise StoreError(f"{', '.join(_from_cwd(f) for f in stuck)}: a case file that is a link through the old folder's "
                         f"path leads nowhere once the folder moves — nothing was written; make it relative first:\n"
                         f"  {fixes}", 4, recovery=door.replace("\"<the owner's words, as said>\"", _q(words)))
    if moves:
        names = {case.name: folder, _case_key(root, case): _case_key(root, new)}
        changed: List[Tuple[Path, str]] = []  # documents whose links follow: (file, new text)
        owned: List[Tuple[Path, str, str, str]] = []  # (case, file name, with names, without)
        heads = {"README.md": f"# {title}", "TODO.md": f"# TODO — {title}", "JOURNAL.md": f"# JOURNAL — {title}"}
        left_inside: List[Path] = []  # files in the cases el leaves as they are and names: a link elsewhere, a legacy file
        unread: List[Path] = []  # files whose link into the case has a form el does not rewrite yet (L15, L23)
        spelled = case.name.lower()  # a link into the case spells its folder — in any letters' case (Codex, 72.1)
        for c in store.all_cases(root):
            legacy = _from_before_el(c)  # from before el: nothing is
            for f in store.case_files(c, ".md"):  # written into it until migrated — named (Codex, 72.1, r2: docs changed)
                if f.parent == c and f.name.lower() in {n.lower() for n in store.FILES}:
                    continue  # the project case's documents too, as `el mv` reads them in root mode
                if f.is_symlink():  # a link — to a file elsewhere, to itself — is never written and never resolved to judge
                    if spelled in _read_loose(f):  # whose it is: a loop raised on Python 3.9 (Codex, 72.1, r21)
                        left_inside.append(f)
                    continue
                try:
                    project_file = _is_project(c) and not _versioned(c, f) and not _el_writes(c, f)  # root mode: code and
                    # its docs (`src/README.md`) are the project's; el's own phase files are the case's (Codex, r18)
                except (OSError, RuntimeError):
                    project_file = _is_project(c)
                if f.name.lower() in INSTRUCTION_NAMES or project_file:  # the project's, as the agent's instruction file
                    # is, in any letters' case (`docs/claude.md` — r15) —
                    if spelled in _read_loose(f):  # named, never written, wherever they lie (Codex, 72.1, r10–r12, r19)
                        left_inside.append(f)
                    continue
                try:
                    text = store.read_doc(f)
                except OSError:
                    continue
                if spelled not in text.lower():
                    continue
                new_text, n = _rebase_case_links(text, f.parent, case, new, names)
                if f.is_symlink() or legacy or _other_names(f):  # a link to a file elsewhere, a file with another name
                    # (a hard link — CLAUDE.md beside it: Codex, r14): written, it would change that file too; old:
                    # that file; a case from before el takes no write — named whenever it leads into the old place (r7)
                    if n or _links_old_place(new_text, case.name):
                        left_inside.append(f)
                    continue
                if _links_old_place(new_text, case.name):
                    unread.append(f)
                if n:
                    changed.append((f, new_text))
            for fname in ("README.md", "TODO.md", "JOURNAL.md"):
                f = store.file_path(c, fname)
                if not f.exists():
                    continue
                if legacy:  # what names the old folder in it is named, as a file el does not write
                    try:
                        if spelled in f.read_text(encoding="utf-8", errors="replace").lower():
                            left_inside.append(f)
                    except OSError:
                        pass
                    continue
                text, _ = stamp.split(store.read(c, fname))
                seen = grammar.mend_cuts(text) if fname == "JOURNAL.md" else text  # a link el once cut across lines is
                if c != case and spelled not in seen.lower():  # found whole before it is looked for (Codex, r27)
                    continue
                full, bare, n = _rename_owned(c, fname, text, case, new, names,
                                              is_parent=parent is not None and c.resolve() == parent.resolve())
                if _links_old_place(full, case.name):
                    unread.append(f)
                if c == case:
                    full, bare = _retitled(full, heads[fname]), _retitled(bare, heads[fname])
                elif not n:
                    continue  # nothing of the renamed case in it: another case's file is not written for el's own reasons
                if full != text:
                    owned.append((c, fname, full, bare))
        sd = _someday_dir(root)
        sd_away = sd.is_symlink() or (sd.is_dir() and not _leads_into(sd, os.path.realpath(root.parent)))  # a link:
        for f in sorted(sd.glob("*.md")) if sd.is_dir() else []:  # its files are not the project's (Codex, 72.1, r13)
            try:
                text = store.read_doc(f)
            except OSError:
                continue
            if spelled not in text.lower():
                continue
            new_text, n = _rebase_case_links(text, sd, case, new, names)
            if sd_away or f.is_symlink() or _other_names(f) or f.name.lower() in INSTRUCTION_NAMES:  # kept elsewhere — `.howto`
                # behind a `.someday` link (Codex, r14) — or an instruction file:
                if n or _links_old_place(new_text, case.name):  # named, never written (Codex, 72.1, r12)
                    left_inside.append(f)
                continue
            if _links_old_place(new_text, case.name):
                unread.append(f)
            if n:
                changed.append((f, new_text))
        owners = list(dict.fromkeys(o for f, _ in changed for o in [_doc_case(root, f)] if o is not None))
        fresh = [x for o in owners for x in _fresh_proofs(o)]  # L8: el's rewrite of a document is not a change of content
        shown: List[Path] = []
        for f, new_text in changed:
            store.write_file(f, new_text)
            shown.append(f)
        for c, fname, full, bare in owned:
            try:
                out.absorb(store.write(c, fname, full))
            except StoreError as e:  # a renamed link made a line of the agent's too long: its name stays, the path follows
                if e.code != 3 or full == bare:
                    raise
                out.absorb(store.write(c, fname, bare))
                out.warn(f"{c.name}/{fname}: link names kept as they were — the new name would break a limit; the paths follow")
            if c != case:
                shown.append(store.file_path(c, fname))
        old_rel = os.path.relpath(os.path.realpath(case), os.path.realpath(root.parent))
        fresh = [(_under_moved(o, case, new), keys) for o, keys in fresh]  # taken before the move: where each owner lies now
        shown = [_under_moved(f, case, new) for f in shown]
        left_inside = [_under_moved(f, case, new) for f in left_inside]
        links_before = _project_links(root.parent)  # what opens now, checked again after the move
        unread = list(dict.fromkeys(_under_moved(f, case, new) for f in unread))
        env = os.environ.get("EL_CASE")
        try:  # the case EL_CASE picks, where it lies after the move — a nested one too (Codex, acceptance of 72.1)
            env_case = _under_moved(store.resolve_case(root, env), case, new) if env else None
        except StoreError:
            env_case = None  # it picked no single case before; after the move it may pick one (Codex, r24)
        store.move_dir(case, new)
        new_rel = os.path.relpath(os.path.realpath(new), os.path.realpath(root.parent))
        old_case, case = case, new
        hands, unfollowed, unread_hands = store.follow_rename(root, old_rel, new_rel)
        left_inside += _dangling_now(links_before, old_case, case)
        old_spelled = re.compile(rf"{re.escape(old_case.name)}(?![\w-])", re.I)  # measured after the writes: a link to a
        left_inside = [f for f in left_inside if not (f.is_symlink() and os.path.exists(f)  # document el rewrote reads the
                                                      and not old_spelled.search(_read_loose(f)))]  # new name (r39)
        touched = [_from_cwd(f) for f in shown]
    else:
        old_case, hands, unfollowed, left_inside, env, env_case, unread, unread_hands = case, 0, [], [], None, None, [], ""
        for fname, head in (("README.md", f"# {title}"), ("TODO.md", f"# TODO — {title}"), ("JOURNAL.md", f"# JOURNAL — {title}")):
            if store.file_path(case, fname).exists():
                text, _ = stamp.split(store.read(case, fname))
                if not text.startswith(head + "\n"):
                    out.absorb(store.write(case, fname, _retitled(text, head)))
        fresh = []
    # the meaning in the headline the entry shows — the rename and the owner's words; the folders, a detail, in the body
    text = f"дело переименовано: «{old_title}» → «{title}» · ответ владельца на вопрос el: «{words}»" + (
        f"\nпапка: {old_case.name} → {folder}" if moves else "")
    out.lines = log(case, "DECISION", text, phase="0").lines + out.lines
    if parent is not None and _from_before_el(parent):
        parent = None  # a parent from before el: nothing is written into it until migrated
    if moves and parent is not None:  # its journal names the old folder in history: where it went, in its own story
        out.lines = log(parent, "DECISION", f"вложенное дело переименовано: {old_case.name} → "
                                            f"{_case_link(folder, _is_project(parent))}", phase=_phase_of(_todo(parent), parent)
                        ).lines + out.lines
    _write_readme(case, _readme_text(case, out), out)  # Links and the drawn lines from the files where they are now
    if parent is not None:
        _refresh_readme(parent, out)  # its cases block and `ждёт:` from the folder on disk
    _carry_versions(fresh, out)
    out.say(f"renamed: «{old_title}» → «{title}» · " + (f"folder {old_case.name} → {folder}" if moves else
            ("the project case is the project's folder: its title only" if project else f"folder stays {folder}")))
    if touched:
        out.say(f"  links into it followed: {', '.join(touched[:8])}" + (f" … +{len(touched) - 8}" if len(touched) > 8 else ""))
    if moves:
        if hands:
            out.say(f"  hand: {hands} session(s) holding it hold it under the new name")
        if unread_hands:  # the sessions' memory could not be listed: no hand followed, and el says so (Codex, r16)
            hands_dir = _word(str(store._hands_base()))  # the folder itself, never cut out of a message (r37: `Hands: Team`)
            out.say(f"  hands NOT followed — el could not read its sessions' folder ({unread_hands}): once el may (chmod "
                    f"u+rwx {hands_dir}), a session that held this case, or a case inside it, takes it again — el case use "
                    f"{_word(store.case_arg(case, root))} · or the case inside it it held")  # r36: the door passes the wall
        if unfollowed:  # a hand el could not rewrite still names the old folder: its session's next bare command guesses
            held_now = list(dict.fromkeys(_word(store.case_arg(root.parent / rel, root)) if rel and (root.parent / rel).is_dir()
                                          else f"{_word(store.case_arg(case, root))} (el could not read which it held: this "
                                               f"case or one inside it)" for _, rel in unfollowed))  # r36
            fix = " ".join(_word(str(f)) for f, _ in unfollowed)  # the door el prints must pass the same wall (r35)
            out.say(f"  hand NOT followed — {len(unfollowed)} session file(s) el may not write "
                    f"({', '.join(str(f) for f, _ in unfollowed[:3])}): once el may write them (chmod u+rw {fix}), such a "
                    f"session takes its case again — " + " · ".join(f"el case use {a}" for a in held_now))
        if env:  # what EL_CASE picks now, said whenever it differs from what it picked before the rename
            try:
                now = store.resolve_case(root, env)
            except StoreError:
                now = None
            if env_case is None and now is not None:  # no single case before, one now: bare writes land there (r24)
                out.say(f"  EL_CASE={env} is set in this shell and picked no single case before — the rename left it one: "
                         f"bare commands go to {store.case_arg(now, root)} now; another: export EL_CASE=<case>")
            elif env_case is not None and (now is None or now.resolve() != env_case.resolve()):  # a suffix may pick another
                # case now (Codex, r7)
                ours = _inside(Path(os.path.realpath(env_case)), Path(os.path.realpath(case))) is not None
                went = (f"bare commands go to {store.case_arg(now, root)} now" if now is not None
                        else "bare commands refuse")
                why = ("named the old folder" if ours else
                       "picked another case, and the new name now matches it too")  # Codex, r17: it never named this one
                out.say(f"  EL_CASE={env} is set in this shell and {why} — {went}: "
                        f"export EL_CASE={_word(store.case_arg(env_case, root))}")
        # what the agent has to edit is printed whole, one per line — a «+2» hides the two it needs (Codex, 72.1, r9)
        if unread:  # a link el's reader does not rewrite yet leads nowhere now: named, never silent (Codex, 72.1, r6)
            out.say(f"  a link into the old folder in a form el does not rewrite yet (a space or a title in its path, a "
                    f"reference definition — Later L15, L23) leads nowhere now; edit it ({len(unread)}):",
                    *[f"    {_from_cwd(f)}" for f in unread])
        written = {os.path.realpath(store.file_path(c, n)) for c in store.all_cases(root) for n in store.FILES}
        outside = [x for x in _names_left_outside(root, old_case.name)  # a recipe a case file links to IS that case file:
                   if os.path.realpath(x.rsplit(":", 1)[0]) not in written]  # written by el, not left (Codex, r11)
        lined = {x.rsplit(":", 1)[0] for x in outside}  # a file named with its line, once
        left = list(dict.fromkeys([x for x in (_from_cwd(f) for f in left_inside) if x not in lined] + outside))
        if left:
            out.say(f"  still naming the old folder — el leaves these as they are (outside the cases, a person's card, a "
                    f"link to a file elsewhere or to the folder, a case from before el); edit them ({len(left)}):",
                    *[f"    {x}" for x in left])
    out.say("  the owner's words are in the journal beside the rename (DECISION)")
    return out


def case_cancel(root: Path, case: Path, why: str) -> Outcome:
    """The whole case is not needed (F20): open phases collapse with the reason, the case closes as
    «снято», the parent gets one line. Nested cases must already be closed or cancelled."""
    out = Outcome()
    why = " ".join(why.split())
    if not why:
        raise StoreError("cancel needs a reason: el case cancel \"why the case is no longer needed\"", 2)
    todo = _todo(case, out)
    if grammar.is_closed(_readme_text(case, out)):
        raise StoreError(f"{case.name} is already closed", 4)
    live = [f"{k.name} ({order.child_status(k)[0]})" for k in order.child_cases(case, _is_project(case)) if order.child_status(k)[0] != "closed"]
    if live:
        raise StoreError("cannot cancel the case: nested cases still open — " + ", ".join(live) + " → close or cancel each first", 4)
    _child_item_check(root, case, f"снято: {why}", why, "reason", "el case cancel \"<the reason, shorter>\"")
    for p in todo.phases:
        if not p.done:
            out.lines += log(case, "DECISION", _cancel_phase(case, todo, p, why, out), f"p{p.n}").lines
    out.absorb(_write_todo(case, todo))
    date, _ = _now()
    tally = _case_tally(case, todo, out)  # the work done before the cancel was accepted somehow — the line says how
    text = _set_state_line(_readme_text(case, out), "closed: ",
                           _closed_line(f"{date} · снято: {why}" + (f" · acceptance: {tally}" if tally else ""))[1])
    text = _set_state_line(text, "next: ", None)  # nothing is next for a cancelled case
    text = _set_state_line(text, READY_PREFIX, None)  # a cancel ends the wait for the owner too (Codex, 2026-10-08)
    text = _set_state_line(text, OWNER_PREFIX, None)  # and the agent's words about it
    _write_readme(case, text, out, anchor=True)
    out.lines = log(case, "DECISION", f"дело снято → {why}").lines + out.lines
    _deliver_to_parent(root, case, f"снято: {why}", out)
    out.say(f"cancelled: {case.name} — closed as «снято», reason in the journal")
    return out


# ---- doctor -------------------------------------------------------------------------------------
def doctor() -> Outcome:
    """Read-only diagnostics: what el sees from here. Never writes, never rebuilds (feedback #4)."""
    from . import __version__

    out = Outcome()
    out.say(f"el {__version__} · python OK · cwd: {Path.cwd()} (el never changes your cwd)")
    try:
        root = store.find_root()
    except StoreError as e:
        out.say(f"root: NOT FOUND — {e}", f"  recovery: {e.recovery}")
        return out
    out.say(f"root: {root}")
    cases = store.all_cases(root)
    rejected = store.scan(root)[1]
    out.say(f"cases: {len(cases)} ({sum(store.is_open(c) for c in cases)} open)")
    for path, reason in rejected:
        out.say(f"  ! not a case, ignored: {path.relative_to(root)} — {reason}")
    try:
        case = store.hand(root)
        out.say(f"hand: {' › '.join(store.chain(case, root))}")
        for name in store.FILES:
            f = store.file_path(case, name)
            if not f.exists():
                out.say(f"  ! {name}: MISSING (L3)")
                continue
            _, state = stamp.verify(f.read_text(encoding="utf-8"))
            note = {"ok": "stamp ok", "missing": "no stamp yet (set on first el write)",
                    "mismatch": "stamp MISMATCH — edited bypassing Elephant; next el write will rebuild (S4)",
                    "not-last": "stamp NOT LAST — something appended after it; next el write will rebuild (S4)"}[state]
            out.say(f"  {f.name}: {note}")
        for name, why in store.legacy_files(case):
            out.say(f"  ! {name}: legacy — {why}; outside the grammar and never stamped → {store.MIGRATE_HINT}")
        for rec in store.recover_files(case):
            out.say(f"  ! pending {rec.name} — re-enter its lines with el, then: rm '{rec}'")
        if case != store.project_case(store.find_root()):
            for stray in store.stray_files(case):
                out.say(f"  ! extra file in the case root: {stray.name} — move into a folder by kind (L4)")
    except StoreError as e:
        out.say(f"hand: — ({e})", f"  recovery: {e.recovery}")
    out.say("read-only: doctor changed nothing")
    return out


# ---- feedback -----------------------------------------------------------------------------------
def feedback_dir() -> Path:
    """Feedback pool lives in the elephant-cli clone of the machine the agent works on (env EL_FEEDBACK_DIR overrides,
    e.g. in tests). The reports do not travel by git: `feedback/*` is ignored, so a report with the details of a live
    case never lands in a commit, and anyone may clone the tool while only the maintainer pushes — the owner carries
    the files to the maintainer's clone by hand (the owner's word, 2026-09-25)."""
    import os as _os

    override = _os.environ.get("EL_FEEDBACK_DIR")
    return Path(override) if override else Path(__file__).resolve().parent.parent / "feedback"


def feedback(title: str, expected: str, actual: str, why: str, acceptance: str, repro: str,
             onboarding: str = "") -> Outcome:
    """A report for the maintainer. Every report carries a word on the onboarding block (the owner's word, 2026-09-27):
    the block is the first dose, read before el says anything, and the reporting agent is the only one who lives with
    it — every rewrite of the block so far followed the owner's eye or a rule change, none came from an agent telling
    what the block did to its start, and the last one was never checked by a cold agent. «enough» is a full answer;
    silence would read as one."""
    out = Outcome()
    title = " ".join(title.split())
    missing = [name for name, value in (("a title", title), ("--actual", actual), ("--expected", expected),
                                        ("--onboarding", onboarding.strip())) if not value]
    if missing:
        raise StoreError(f"feedback needs {', '.join(missing)} — title, --actual, --expected and --onboarding are required; "
                         "--onboarding is a word on the Elephant block in your instruction file (el onboarding --show "
                         "prints it): «enough», or the line to add, change or drop; add --repro/--why/--acceptance "
                         "when you can", 2, recovery="el help feedback")
    d, t = _now()
    # the title transliterated like a case name, and a file never overwritten (feedback 2026-09-22: two Cyrillic
    # titles in one minute both became `…-feedback.md`, the second silently erased the first)
    slug = _slug(title)[:60].strip("-") or "feedback"
    folder = feedback_dir()
    store.make_dirs(folder)  # a refused report leaves no folder it made
    stem, n = f"{d}-{t.replace(':', '')}-{slug}", 1
    while True:
        path = folder / (f"{stem}.md" if n == 1 else f"{stem}-{n}.md")
        try:
            with path.open("x", encoding="utf-8"):
                store.remember_created(path)  # ours now: a refusal below takes it away
                break
        except FileExistsError:
            n += 1
    from . import __version__
    # no case name in the header: the pool travels through git, and a case name is the owner's business data
    # (the owner's word 2026-09-22 — a folder name carried a ticket number and an internal API into the pool)
    sections = [f"# {title}", "", f"date: {d} {t} · el {__version__}", ""]
    for heading, text_ in (("Reproduction", repro), ("Actual", actual), ("Expected", expected),
                           ("Why", why), ("Acceptance", acceptance), ("Onboarding", onboarding)):
        if text_:
            sections += [f"## {heading}", text_.strip(), ""]
    path.write_text("\n".join(sections), encoding="utf-8")
    out.say(f"feedback written: {path}")
    # the report is a pause, not the end of the work (the owner's word, 2026-10-06: stop, write, go on, tell at the end)
    out.say(f"go on by your workaround · in your case: el log PROBLEM {_q(f'el: {title} — workaround: …')} · "
            "at the end tell the owner the report is there")  # quoted as the shell keeps it: a title may carry "…" (Codex)
    return out


WALLS_SHOWN = 20  # refusals a wall report and the wall listing show: the newest, the rest counted


def feedback_wall(which: str, expected: str, title: Optional[str], why: str = "", onboarding: str = "") -> Outcome:
    """`el feedback --wall [K] --expected "…"` — a report from a refusal el kept this session (the polygon, 2026-10-07:
    thirty-odd walls in nineteen sessions and not one report; the agents told the owner, and a report cost a title, the
    verbatim output, the exit code and a word on the block — all of which el had just printed itself). el writes what it
    printed and the commands; the agent writes the one thing el cannot know — what it expected."""
    out = Outcome()
    full = ('the full form: el feedback "title" --actual "…" --expected "…" --onboarding "…" (el help feedback)')
    if store.session_id() == "":
        raise StoreError("el keeps walls per session and sees no session here — " + full, 4)
    walls = store.session_walls()
    if not walls:
        raise StoreError("no refusal kept in this session — nothing to attach; " + full, 4)
    listing = [f"  {k} [exit {w.get('code')}] {_wall_head(w)}  ← {_wall_command(w)[:90]}"
               for k, w in enumerate(walls, 1)]
    if len(listing) > WALLS_SHOWN:  # a long session keeps hundreds: the newest, and the count with the door to the rest
        listing = ([f"  … {len(listing) - WALLS_SHOWN} earlier (1–{len(listing) - WALLS_SHOWN}) — name one by its number: "
                    f"el feedback --wall 1 --expected \"…\""] + listing[-WALLS_SHOWN:])
    if which == "last":
        k = len(walls)
    elif re.fullmatch(r"[0-9]{1,6}", which) and 1 <= int(which) <= len(walls):  # `²` is a digit to isdigit() (Codex)
        k = int(which)
    else:
        raise StoreError(f"--wall {which}: no such wall — this session kept {len(walls)} wall(s), numbered below\n"
                         + "\n".join(listing), 2,
                         recovery=f"el feedback --wall {len(walls)} --expected \"…\" (any number from 1 to {len(walls)})")
    if not expected.strip():  # a question: which walls are there, and the one line el needs
        out.say(f"walls el kept this session ({len(walls)}):", *listing,
                f"report one: el feedback --wall {k} --expected \"what you expected instead\" — el writes what it printed "
                f"and the commands; --why, --onboarding and a title of yours are welcome, not required")
        return out
    w = walls[k - 1]
    head = _wall_head(w)
    command = _wall_command(w)
    said = ("a crash of el as el said it, with what its rollback did" if w.get("code") == 1 else
            "the refusal as el raised it, without what el printed around it (the same-wall question, the files put back)")
    actual = (f"{command}\n\n```\n{w.get('text', '').rstrip()}\n```\nexit {w.get('code')} — written by el from its own "
              f"record of the session — {said}; it may carry the project's words, nothing of it goes into git as is")
    lo, hi = 1, len(walls)
    if len(walls) > WALLS_SHOWN + 1:  # a long session kept hundreds, and a report carried all of them (a Codex report,
        lo, hi = max(1, k - WALLS_SHOWN), min(len(walls), k + 5)  # 2026-11-06: 224 refusals, 62 KB): what led there and
    left = [f"{lo - 1} earlier" if lo > 1 else "", f"{len(walls) - hi} later" if hi < len(walls) else ""]  # what followed
    left = " and ".join(x for x in left if x)
    repro = ("the refusals el kept this session, in order (el keeps refusals, not every command); the reported one is "
             f"{k}" + (f" — {left} left out" if left else "") + ":\n"
             + "\n".join(f"{i}. {_wall_command(x)}  → exit {x.get('code')}" + ("   ← reported" if i == k else "")
                          for i, x in enumerate(walls, 1) if lo <= i <= hi))
    seen = sum(1 for x in walls if store.wall_kinds(x) == store.wall_kinds(w))
    if seen > 1:
        repro += f"\n(the same wall {seen} times this session)"
    # the PROBLEM line acts on the call's --case (carried by main) or the case in hand — the case the wall was met in is not
    # guessed: from argv or a kept name it was ambiguous for nested cases and suffixes (Codex rounds 4–5, 2026-10-12)
    written = feedback(title or f"refused: {head}"[:90], expected, actual, why, "", repro,
                       onboarding or "not said — a quick wall report (el feedback --wall)").lines
    if len(walls) > 1:  # which wall went in, in words (a live wall report, 2026-10-11: the agent's words were about wall 67,
        # the bare --wall attached 73 — a cascade it caused — and the report's title, Actual and «reported» named 73)
        other = k - 1 if k > 1 else k + 1  # a number that runs as printed, not a placeholder (Codex, 2026-10-12)
        out.say(f"attached: wall {k} of {len(walls)} — «{head}» — your words were about another one? "
                f"el feedback --wall {other} --expected \"…\" · every wall with its number: el feedback --wall")
    out.lines += written
    return out


def _wall_command(w: dict) -> str:
    """The refused call as the shell would take it back: argument boundaries kept (Codex review, 2026-10-07: a joined
    argv turned `'a; echo b'` into two commands in the report's reproduction)."""
    import shlex
    return "el " + " ".join(shell_word(str(a)) for a in (w.get("argv") or []))


def shell_word(word: str) -> str:
    """A word of a call as zsh and bash give it back whole on one line: `shlex.quote`, or `$'…'` for a word with a control
    character in it (Codex, round 7: a line break written `\\n` inside quotes was a backslash and an n — the report's
    Reproduction named another file). One owner for every door that prints a call back: the crash's report, the wall's."""
    odd = lambda c: (ord(c) < 32 or ord(c) == 127 or 0xDC80 <= ord(c) <= 0xDCFF  # a control character, a byte that was no
                     or c in "\u0085\u2028\u2029")  # … or a character a reader splits lines at (Codex, r12)
    if not any(odd(c) for c in word):  # UTF-8, kept by Python as a lone surrogate (Codex, round 10: `\xff` came back as
        return shlex.quote(word)       # another name, and the reproduction moved the file there)
    esc = {"\\": "\\\\", "'": "\\'", "\n": "\\n", "\t": "\\t", "\r": "\\r"}

    def one(c: str) -> str:
        if c in esc:
            return esc[c]
        if 0xDC80 <= ord(c) <= 0xDCFF:
            return f"\\x{ord(c) - 0xDC00:02x}"
        if c in "\u0085\u2028\u2029":  # as its UTF-8 bytes: `\\u` is unknown to the bash of macOS (3.2)
            return "".join(f"\\x{b:02x}" for b in c.encode("utf-8"))
        return f"\\x{ord(c):02x}" if ord(c) < 32 or ord(c) == 127 else c
    return "$'" + "".join(one(c) for c in word) + "'"


def _wall_head(w: dict) -> str:
    """The refusal's first line — and, when it only announces a list («cannot close phase 1:»), its first reason (2026-10-11:
    a report titled «refused: cannot close phase 1:» said nothing of why)."""
    lines = [ln.strip() for ln in (w.get("text") or "").split("\n")]
    first = re.sub(r"^el: ERROR \[exit \d+\] ", "", lines[0] if lines else "")
    if first.endswith(":"):
        reason = next((ln for ln in lines[1:] if ln and not re.match(r"exit \d+ = ", ln)), "")
        if reason:
            first = f"{first} {reason}"
    return first[:110]



class _TakenOver(Exception):
    """A link that after the move would name another file, whatever form it is written in: `meant` and `taker`, the two files."""

    def __init__(self, meant: Path, taker: Path):
        super().__init__(f"{meant} · {taker}")
        self.meant, self.taker = meant, taker


def _in_place(files) -> Callable[[Path], bool]:
    """The disk as it would be with `files` still lying there — the one `mv` moves, the one relink finds gone."""
    return lambda p: order._exists(p) or _real(p) in files


def _rewrite_links(text: str, base: Path, src: Optional[Path] = None, dst: Optional[Path] = None,
                   new_base: Optional[Path] = None, names: bool = True, journal: bool = False,
                   spelled: frozenset = frozenset(), arrives: bool = False):
    """Markdown link targets in `text` (a file living in `base`) that resolve to `src` now point at
    `dst`; when the text itself moves (`new_base`), every relative target is re-based as well —
    with `src` omitted that is all it does (a line copied from TODO into phases/). A link whose name
    spells the old file — its file name, as `done` writes it, or its path as written — takes the new
    one (`names`); a name in other words is the writer's and stays.
    Returns (text, number of links rewritten). URLs and anchors are left alone.

    What a link names changes by the move alone: it is read as the files lay before, written, and read again as they lie
    after — a link to a third file too, when `dst` arrives beside it under a name that link spells (Codex, 76.3 r26–r27:
    `Final.md (Published)`, a caption before the move, was a neighbour's name after it). No form reads back — _TakenOver."""
    edits, count = [], 0
    moved = ({_real(src)} | spelled) if src is not None else set()  # `spelled`: the same file in other letters' case
    home = new_base or base
    spot = _real(dst.parent) / dst.name if dst is not None else None

    def is_dst(p: Path) -> bool:
        return spot is not None and p.name == spot.name and _real(p.parent) / p.name == spot

    def before(p: Path) -> bool:
        return (order._exists(p) and not (arrives and is_dst(p))) or (bool(moved) and _real(p) in moved)

    def after(p: Path) -> bool:
        return is_dst(p) or (order._exists(p) and not (moved and _real(p) in moved))

    for x in order.links(text, journal):
        t = order.link_parts(x.target, base, before)
        if t is None:  # a URL, a scheme, an anchor here
            continue
        name = _plain_name(text[slice(*x.name)]) if x.name else None
        hit = bool(moved) and _real(base / t.path) in moved
        if hit:
            new = os.path.relpath(dst, home)
        elif new_base is not None and _real(new_base) != _real(base):
            new = os.path.relpath(_real(base / t.path), _real(new_base))
        else:
            new = t.path
        if new == t.path:
            now = order.link_parts(x.target, home, after) if moved else t
            if now is not None and (now.path, now.tail, now.title) == (t.path, t.tail, t.title):
                continue
        form = t.with_path(new, x.definition, home, after)
        if moved:
            now = order.link_parts(form, home, after)
            if (now is not None and after(home / new) and after(home / now.path)  # a link that names no file loses none
                    and _real(home / now.path) != _real(home / new)):
                raise _TakenOver(home / new, home / now.path)
        if hit and names and name in (src.name, t.path) and src.name != dst.name:  # the name spelled the file: it follows it
            follows = _written_name(dst.name if name == src.name else new, form)
            edits += [(*x.name, follows)] if follows is not None else []
        if form != x.target:
            edits.append((x.start, x.end, form))
            count += 1
    return order.edited(text, edits), count


def _taken_over(case: Path, e: _TakenOver, old: str, new: str, verb: str) -> str:
    """The refusal of a move after which a link would name another file: `Final.md#part.md` is a section of `Final.md` and
    a file beside it. The longer name is the odd one; renamed, each link says one thing."""
    odd = max((e.meant, e.taker), key=lambda p: len(p.name))
    odd_rel, dst = os.path.relpath(odd, case), case / new
    cand = _readable_choice(case, odd)
    head = (f"{_shown_rel(os.path.relpath(e.taker, case))} lies beside {_shown_rel(os.path.relpath(e.meant, case))}: a link to one "
            f"would read as the other — nothing was changed")
    if cand is None:
        return f"{head}; give one of them another name, then the same el {verb}"
    cand_rel = os.path.relpath(cand, case)
    if verb == "mv" and os.path.normpath(odd) == os.path.normpath(dst):
        return f"{head}; el mv {_dash(old, cand_rel)}{_mv_word(old)} {_mv_word(cand_rel)}"
    then = cand_rel if os.path.normpath(odd) == os.path.normpath(dst) else new
    word = _mv_word if verb == "mv" else _door_word
    if _real(case) in _real(odd).parents:
        first = f"el mv {_dash(odd_rel, cand_rel)}{_mv_word(odd_rel)} {_mv_word(cand_rel)}"
    else:
        first = f"mv -- {_door_word(str(odd))} {_door_word(str(cand))}"
    return f"{head}; rename it first: {first}, then el {verb} {_dash(old, then)}{word(old)} {word(then)}"


def _plain_name(name: str) -> str:
    return re.sub(r"\\([\[\]`])", r"\1", name)  # the name as it is read, the escapes `_written_name` put in taken off


def _written_name(name: str, target: str) -> Optional[str]:
    """`name` in the form that stands before `](target)` as one link's name — as it is, else with its brackets and backticks
    escaped; None when neither reads back, and the old name stays. Written and read by the finder, as a target is (Codex,
    76.3 r17: the label followed a file onto `Source ] May.md`, and `el facts` lost the document)."""
    for form in (name, re.sub(r"([\[\]`])", r"\\\1", name)):
        found = order.links(f"[{form}]({target})")
        if len(found) == 1 and found[0].name == (1, 1 + len(form)) and found[0].target == target:
            return form
    return None


def _names_one_of(target: str, base: Path, files) -> Optional[order.Target]:
    """`target` as Order reads it, were `files` — the one moved, the one gone — still in their place; None when it names
    another file. One reader for both: a second list of readings here chose `Minutes.md` in a link to the live
    `Minutes.md#2.md#agenda` (Codex, acceptance of 1.89.0 and 76.3, round 26)."""
    t = order.link_parts(target, base, _in_place(files))
    return t if t is not None and _real(base / t.path) in files else None


TODO_EXPECT_LINE_RE = re.compile(r"^\s*- expect: ")  # an item's expect (F22)


LINE_END_RE = re.compile(r"(\r\n|\r|\n)")


def _split_ends(text: str) -> Tuple[List[str], List[str]]:
    """A text's lines and the end each had — split where Python's reading splits them (`\r\n`, `\r`, `\n`), as the
    phase file's reader sees its goal on line 2 whatever its line ends (Codex, rounds 21–22: CRLF, a lone CR)."""
    parts = LINE_END_RE.split(text)
    return parts[0::2], parts[1::2] + [""]


def _promise_line_flags(text: str, where: Optional[str]) -> List[Optional[int]]:
    """Which lines of a file hold promises el reads — an item's `expect:` and a phase line in TODO (`where="todo"`), the
    `goal:` line of a phase file ("phase"), the lines of Context but its rules in README ("readme"); none elsewhere: a
    document's or the journal's `[file: …]` is the writer's text, not a promise el reads (Codex, rounds 7–12). For each
    line: None — no promise there; else the end of the part that holds them (a paused phase's ` — hold: …` is el's)."""
    flags: List[Optional[int]] = []
    context = False
    a, b = _folds_of(_split_ends(text)[0])[:2] if where == "phase" else (-1, -1)  # the items folded there keep their promises
    for i, ln in enumerate(_split_ends(text)[0]):
        if where == "readme":
            h = grammar.SECTION_RE.match(ln)  # a section as `grammar.parse_readme` reads one — `##  Context` too (r24)
            if h:
                context = h.group(1).strip() == "Context"
                flags.append(None)
                continue
            flags.append(len(ln) if context and not ln.strip().startswith("- rule:") else None)
        elif where == "todo":  # a running or planned phase's line holds its goal; a closed one's is el's drawing of its
            m = grammar.PHASE_LINE_RE.match(ln)  # result (Codex, round 13) — the phase line's own reader decides; of a
            if TODO_EXPECT_LINE_RE.match(ln):  # paused one, the goal ends where el's ` — hold: …` begins (round 14)
                flags.append(len(ln))
            elif m and m.group(1) != "x":
                hold = ln.find(grammar.PHASE_HOLD_SUFFIX) if m.group(1) == "~" else -1
                flags.append(hold if hold >= 0 else len(ln))
            else:
                flags.append(None)
        elif where == "phase":  # the goal is the second line, as `grammar.parse_phase_file` reads it (`goal:` with or
            flags.append(len(ln) if (i == 1 and ln.startswith("goal:"))  # without a space; round 13)
                         or (a < i < b and TODO_EXPECT_LINE_RE.match(ln)) else None)
        else:
            flags.append(None)
    return flags


def _fs_folds(dst: Path, fold) -> Optional[bool]:
    """Does the file system read a name and `fold(name)` as one entry? Asked of it by the moved file and its folders —
    the first part of the path that `fold` changes; None when no part of the path lets it be asked."""
    for q in [dst, *dst.parents]:
        alt = fold(q.name) if q.name else q.name
        if q.name and alt != q.name:
            try:
                twin = q.with_name(alt)
                return twin.exists() and os.path.samefile(twin, q)
            except (OSError, ValueError):
                return None
    return None


def _same_file_path(here: Path, src: Path, dst: Path) -> Optional[bool]:
    """Does `here` name the moved file — after the move, when the file system can no longer be asked by it (`relink`)?
    True — the same path; where the two differ only in letters' case or Unicode form (`docs/OLD.pdf`,
    `café` in NFD — macOS reads each as the same file; Codex, rounds 13–17), the file system is asked by the moved
    file's own path; None — it cannot be asked here, and the caller says so instead of guessing."""
    s0 = src.resolve()
    if here == s0:
        return True
    a, b = str(here), str(s0)
    nfc = lambda x: unicodedata.normalize("NFC", x)
    if nfc(a).casefold() != nfc(b).casefold():
        return False  # other letters: another file
    answers = []
    if a.casefold() != b.casefold():  # the Unicode forms differ: does the file system fold them?
        answers.append(_fs_folds(dst, lambda n: unicodedata.normalize("NFD", n) if nfc(n) == n else nfc(n)))
    if nfc(a) != nfc(b):  # the letters' case differs: does the file system ignore case?
        answers.append(_fs_folds(dst, str.swapcase))
    if not answers:
        return False
    if any(x is None for x in answers):
        return None
    return all(answers)


def _slot_reading(case: Path, core: str, src: Path, dst: Path, aliases: Optional[Dict[str, Tuple[Path, bool]]] = None
                  ) -> Tuple[str, Optional[Path], str]:
    """What a file slot's path names after a move — one reader for every door that asks (Codex, round 29: the «brackets
    changed» warning asked a copy without the gone-folder rule). Returns (status, base, reason): "moved" — the moved
    file, read from `base`; "unsure" — el cannot tell, `reason` says why; "other" — another file, or nothing.
    By `el mv` the owners answered before the move (`aliases`). After a move made outside el (`relink`): read in el's
    order — the case first, then the project. The first reading that was the moved file names it; the first that is
    another file there now names that one. A path with `..` is a reading only where the OS can walk its folder part
    (`docs/none/..`, `ghost/..` it cannot; rounds 19, 21); a plain path is its own reading even when its folder went
    with the file (round 25), and a link the move left dead names where it led (round 22)."""
    if aliases is not None:  # the file system answered before the move (`el mv`), in two degrees (Codex, rounds 33–34):
        if core not in aliases:  # the moved ENTRY itself (`lstat`: a link is the link) — it moved, whatever reads there
            return ("other", None, "")  # now (a twin of the path in the project); the same file through ANOTHER entry
        base, entry = aliases[core]  # (a link to it) — moved only when it reads nothing now from where it read: moving a
        if not entry:  # link leaves the promises of the file it led to; a twin further in the reading order does not
            try:  # count — the promise was the case's (Codex, rounds 34–36)
                if (base / core).is_file():
                    return ("other", None, "")
            except (OSError, ValueError):
                pass
        return ("moved", base, "")
    for base in (case, _project_root(case)):
        try:
            target = base / core
            if not os.path.isdir(os.path.dirname(str(target))):
                # it reads through a folder not there now: what it led to — through `..` or a linked folder — the text
                # cannot tell after the fact (Codex, rounds 26–30). A plain path that spells the old path is the moved
                # file (its folder went with it; round 25); one that may have been — `..` in it, the old path in another
                # case or form, or only the same file name — is named; none is guessed
                same = _same_file_path(Path(os.path.normpath(str(target))), src, dst)
                if same and ".." not in Path(core).parts:
                    return ("moved", base, "")  # the old path itself — in the case or form the file system folds
                # anything else in a folder that is gone — `..`, a link file that went with it, another name — may have
                # been the moved file and no text can tell now: named, never guessed (Codex, rounds 26–31)
                return ("unsure", None, "it reads through a folder that is not there now, so el cannot tell whether it "
                                        "named the moved file")
            same = _same_file_path(Path(os.path.realpath(str(target))), src, dst)
            if same is None:  # in another case or Unicode form, and the file system cannot be asked here
                return ("unsure", None, "it spells the file in another case or Unicode form, and el cannot ask the file "
                                        "system here whether that is the moved file")
            if same:
                return ("moved", base, "")
            if target.is_file():  # this reading is another file that is there: that one is meant
                return ("other", None, "")
        except (OSError, ValueError):
            continue
    return ("other", None, "")


def _slot_names(case: Path, words: str, src: Path, dst: Path, aliases: Optional[Dict[str, Tuple[Path, bool]]] = None) -> bool:
    """Does a file slot's words name — or may they name — the moved file? The one reader, `_slot_reading` (round 29)."""
    return _slot_reading(case, _slot_core(words), src, dst, aliases)[0] in ("moved", "unsure")


def _is_phase_file(text: str) -> bool:
    """Is this a phase file, as `grammar.parse_phase_file` reads one? A note kept in phases/ is the writer's document
    (Codex, round 19: `phases/example.md`, refused by `el check` under F12, had its example rewritten)."""
    return not grammar.parse_phase_file("\n".join(_split_ends(text)[0])).errors


def _phase_paths(case: Path) -> List[Path]:
    """The phase files el reads a goal from — `_phase_file` of every phase in TODO that has one, whatever its spelling on
    disk (`1-work.MD` on a file system that ignores case; Codex, round 23), not a glob of `phases/*.md`."""
    try:
        todo = grammar.parse_todo(stamp.split(store.read(case, "TODO.md"))[0])
    except (StoreError, OSError, UnicodeDecodeError):
        return []
    out: List[Path] = []
    for ph in todo.phases:
        pf = _phase_file(case, ph.n, ph.name)
        if pf.is_file():
            out.append(pf)
    return out


def _slot_core(words: str) -> str:
    """A file slot's words as a path, as el's reader joins it (`case / path`): one pair of backticks that wraps them whole
    is quoting; `./` stays — the reader joins `.//abs` to the case, not as `/abs` (Codex, round 32)."""
    word = words.strip()
    return word[1:-1].strip() if len(word) > 1 and word[0] == word[-1] == "`" else word


def _same_entry(p: Path, src: Path, st0: os.stat_result) -> bool:
    """Is `p` the very directory entry `src` is — the same folder and the same name (its last link not followed)? A hard
    link is another entry of one inode (Codex, round 35), a link another entry (round 34); the same name in another case
    or Unicode form is this entry where the file system folds it — one inode, the name equal once folded."""
    try:
        if not os.path.samefile(p.parent, src.parent):
            return False
        if p.name == src.name:
            return True
        fold = lambda n: unicodedata.normalize("NFC", n).casefold()
        st = os.lstat(p)
        return fold(p.name) == fold(src.name) and (st.st_dev, st.st_ino) == (st0.st_dev, st0.st_ino)
    except (OSError, ValueError):
        return False


def _slot_aliases(case: Path, src: Path) -> Dict[str, Tuple[Path, bool]]:
    """Before a move: the paths, as the promises of the case spell them, that el's own reader of a file path
    (`_evidence_file` — the case first, then the project, a FILE, walked as the file system walks it) reads as `src`
    itself — asked by `os.path.samefile` while `src` still lies there. Another case or Unicode form of the name, a
    `ghost/..` the file system cannot walk in the case — the owners answer, not a copy of them (Codex, rounds 13–18).
    Each with the folder it was read from, so the new path is written from there (the writer's form is kept), and
    whether it named the moved ENTRY itself — the same directory entry by `lstat`, a link not followed — or only the
    same file through another entry (round 34: moving a link is not moving its target)."""
    found: Dict[str, Tuple[Path, bool]] = {}
    try:
        st0 = os.lstat(src)
    except OSError:
        return found
    files = [(case / "TODO.md", "todo"), (case / "README.md", "readme")] + [(p, "phase") for p in _phase_paths(case)]
    for path, where in files:
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):  # a file el cannot read holds no promise it reads
            continue
        if where == "phase" and not _is_phase_file(text):
            continue
        for ln, lim in zip(_split_ends(text)[0], _promise_line_flags(text, where)):
            if lim is None:
                continue
            for m in grammar.EXPECT_SLOT_RE.finditer(ln[:lim]):
                core = _slot_core(m.group(2) or "")
                try:
                    f = _evidence_file(case, core) if core else None
                    if f is None:
                        continue
                    base = case if (case / core).is_file() else _project_root(case)
                    entry = _same_entry(base / core, src, st0)
                    if entry or os.path.samefile(f, src):
                        found[core] = (base, entry)
                except (OSError, ValueError):
                    pass
    return found


def _rewrite_slots(text: str, case: Path, src: Path, dst: Path, where: Optional[str],
                   kept: Optional[List[Tuple[str, str]]] = None, only: Optional[int] = None, done: Optional[List[str]] = None,
                   orig: Optional[str] = None, aliases: Optional[Dict[str, Tuple[Path, bool]]] = None):
    """A promise that names the moved file by its path — `[file: docs/a.md]` in an item's expect, a phase goal, a Context
    line — follows the file like a link (a report, 2026-12-02: `el mv` rewrote the links, the expect kept the old path,
    `el check` said 0, and the done would later prove a file the promise no longer named). Which lines hold promises and
    which slots of a line are promises is asked of the readers that read them later — `_promise_line_flags`, then the
    slot reader of that line — not of a copy built here (Codex, acceptance of 71.4, rounds 1–12: a bracket count of my
    own met each round a new form of link; a document holds no promise el reads, so it is not touched). The slot's
    words name the file the way el reads a path — backticks and `./` taken off, a space allowed, the case first, then
    the project; a case file of that path is the one meant. A path the slot cannot say — `]` or a backtick in it, one el
    would read as another file, one the line's normalization changes — leaves the promise as written, named in `kept`
    with the reason. `only` = i rewrites the i-th promise it could rewrite and no other, named in `done` — the caller
    lays them one by one through the write door that holds the line's limit. `orig` — the file as el read it before this move: a promise is
    a slot el read as one THEN (Codex, round 14: a link's target rewritten to `new(final.pdf` stopped reading as a link,
    and the slot of its name would have read as a promise). Returns (text, count)."""
    lines, ends = _split_ends(text)
    flags = _promise_line_flags(text, where)
    before = _split_ends(orig)[0] if orig is not None else None
    if before is not None and len(before) != len(lines):
        before = None  # (a rewrite that moved lines: read as it stands)
    bases = [case, _project_root(case)]
    count = seen = 0
    for li, ln in enumerate(lines):
        if flags[li] is None:
            continue
        limit, kept_here = flags[li], []
        edits = []
        # each line through the reader that reads it later: an expect and a goal as `done` and the close match them
        # (`grammar.expected_kinds`, `_goal_promises` — every slot), a Context line as the case's promise is read
        # (`grammar.promise_slots` — not a code span, not a link's name) (Codex, rounds 7–12)
        read = ((lambda t: grammar.promise_slots(t, grammar.EXPECT_SLOT_RE)) if where == "readme"
                else (lambda t: list(grammar.EXPECT_SLOT_RE.finditer(t))))
        slots = read(ln)
        # which slots were promises before the move, by their place among all the slots of the line — a link rewrite
        # moves no slot, while two slots may read the same (Codex, round 15: a label and a promise of one path)
        raw = list(grammar.EXPECT_SLOT_RE.finditer(ln))
        then: Optional[set] = None
        if before is not None:
            raw0 = list(grammar.EXPECT_SLOT_RE.finditer(before[li]))
            read0 = {(x.start(), x.end()) for x in read(before[li])}
            if len(raw0) != len(raw):  # a link's new target made or took a slot (`docs/[owner].pdf`): the promises of
                if kept is not None:  # the moved file on the line stay, named — never silently (Codex, rounds 16–17)
                    kept.extend((x.group(0), "the link rewrite changed the brackets of the line — read it again")
                                for x in raw0 if (x.start(), x.end()) in read0 and x.group(1) == "file"
                                and _slot_names(case, x.group(2) or "", src, dst, aliases))
                continue
            # by place, not by text: a slot already rewritten — by the replace of a path in backticks, or one laid
            # before it — reads otherwise and is still the same slot (Codex, round 16)
            then = {(raw[i].start(), raw[i].end()) for i, x in enumerate(raw0) if (x.start(), x.end()) in read0}
            # the promises are those read before — walked even where the link rewrite now hides one (a target with a
            # backtick opened a code span over it; Codex, round 20): the re-read below then names it, never silence
            slots = [x for x in raw if (x.start(), x.end()) in then]
        for m in slots:
            if m.group(1) != "file" or m.end() > limit:
                continue
            if then is not None and (m.start(), m.end()) not in then:
                continue
            word = (m.group(2) or "").strip()
            core = word[1:-1].strip() if len(word) > 1 and word[0] == word[-1] == "`" else word  # one pair that wraps
            lead = "./" if core.startswith("./") else ""  # it whole is quoting; a lone backtick is the name's (round 14)
            core = core[len(lead):]
            if not core:
                continue
            status, base_found, unsure = _slot_reading(case, lead + core, src, dst, aliases)  # read whole, `./` too
            found = status == "moved"
            new = None
            if found:  # written so that el's own reader finds the moved file — from where it was read, else from the
                new = next((w for w in (Path(os.path.relpath(dst, b)).as_posix() for b in (base_found, case))  # case
                            if _evidence_file(case, w) == dst.resolve()), None)  # (Codex, rounds 4 and 19)
            if unsure:
                if kept is not None:
                    kept.append((m.group(0), unsure))
                continue
            if not found:
                continue
            why = ("from no form of it would el read the moved file" if new is None else
                   "a `]` would end the promise, a backtick would be read as quoting" if re.search(r"[\]`]", new) else
                   "el reads a line with its spaces run together — another file" if " ".join(new.split()) != new else "")
            what = ""
            if not why:
                what = m.group(2)
                at = what.index(lead + core)  # the path replaced where it stands in the slot's words — never by its first
                what = what[:at] + lead + new + what[at + len(lead + core):]  # occurrence: `[file: file]` (Codex, r2)
                # the line read again by its own reader: the same promises, this one naming the new path — else the edit
                # would change what the line says (a `(` that makes a link of it; Codex, round 13) and is not made
                cand = ln[:m.start(2)] + what + ln[m.end(2):]
                want = [(x.group(1), (x.group(2) or "").strip()) for x in slots]
                want[slots.index(m)] = (m.group(1), what.strip())
                if [(x.group(1), (x.group(2) or "").strip()) for x in read(cand)] != want:
                    why = "the line would read otherwise with it"
            if why:  # (Codex, rounds 3, 5–8, 13: `report[final]`, ``report.md` ``, a line break, two spaces, U+2028, NBSP)
                if kept is not None:
                    kept.append((m.group(0), why))
                continue
            if only is not None and seen != only:
                seen += 1
                continue
            seen += 1
            edits.append((m.start(2), m.end(2), what, m))
        if not edits:
            continue
        new_ln = ln
        for a, b, what, _ in reversed(edits):
            new_ln = new_ln[:a] + what + new_ln[b:]
        # the whole line read again with every edit in it: the same promises, these naming the new path — else the
        # edits together would change what the line says, and none is made (Codex, round 14: one by one each read right)
        want = [(x.group(1), (x.group(2) or "").strip()) for x in slots]
        for a, b, what, m in edits:
            want[slots.index(m)] = (m.group(1), what.strip())
        if [(x.group(1), (x.group(2) or "").strip()) for x in read(new_ln)] != want:
            if kept is not None:
                kept.extend((m.group(0), "the line would read otherwise with it") for *_, m in edits)
            continue
        if done is not None:
            done.extend(m.group(0) for *_, m in edits)
        count += len(edits)
        lines[li] = new_ln
    return "".join(ln + end for ln, end in zip(lines, ends)), count


def _as_typed(case: Path, given: str) -> str:
    """A typed path without the spaces a hand left around it — unless a file is called so: they are its own
    then, and the trimmed name is another file (Codex, 76.1 r20, r22: `Report.pdf ` recorded the plain `Report.pdf`, and
    ` Evidence/Report.pdf` the one in `Evidence`). The doors print a name that begins with a space as `./ name`."""
    bare = given.strip(" ")
    for whole in dict.fromkeys((given, given.lstrip(" "), given.rstrip(" "))):
        for base in (case, Path.cwd(), _project_root(case)) if whole != bare else ():
            try:
                if os.path.lexists(base / whole):
                    return whole
            except (OSError, ValueError):
                continue
    return bare


_real = order.real


def _case_path(case: Path, given: str) -> str:
    """A path as the agent typed it — case-relative (`docs/x.md`), repo-relative from tab completion
    (`.cases/<case>/docs/x.md`), or absolute — normalised to the case (feedback 2026-09-16: tab completion
    from the repo root expands `.cases/<case>/…`, and `mv` refused a valid file). Outside the case the text
    comes back as given, so the refusal that follows names it."""
    raw = _as_typed(case, given)  # spaces only: a line break or a tab at an end is part of the name, refused where it must be
    if not raw.strip():  # (Codex, 76.1 r9: `mv` onto `Final.md<LF>` moved onto `Final.md`, a name not asked for)
        return raw.strip()
    trailing = raw.endswith("/")
    cand = _typed_path(raw)
    if not cand.is_absolute():
        cand = Path.cwd() / cand
    try:
        rel = cand.resolve().relative_to(case.resolve()).as_posix()
        if rel == ".":
            return raw
        return rel + ("/" if trailing else "")
    except (ValueError, RuntimeError, OSError):  # a link loop on Python 3.9, a name too long to resolve (Codex, 2026-12-17)
        pass
    try:  # from the project root with the case folder spelled out
        rel = cand.resolve().relative_to((_project_root(case) / store.CASES_DIR / case.name).resolve()).as_posix()
        return rel + ("/" if trailing and rel != "." else "")
    except (ValueError, RuntimeError, OSError):  # a link loop on Python 3.9, a name too long to resolve (Codex, 2026-12-17)
        return raw


def _same_spelled(a: Path, b: Path) -> bool:
    """One file named by two spellings of one name — another letters' case, another Unicode form — on a disk that takes
    both (macOS; Codex, 76.1 r15: `docs/quarterly report.pdf` moved, the proof of `docs/Quarterly Report.pdf` left)."""
    import unicodedata
    x, y = (unicodedata.normalize("NFC", str(_real(p))).casefold() for p in (a, b))
    return x == y and _same_file(a, b)


def _true_spelling(p: Path, root: Path) -> Path:
    """`p` as the disk spells it below `root` — the name a link must carry to be found where letters' case counts."""
    import unicodedata
    fold = lambda x: unicodedata.normalize("NFC", x).casefold()  # noqa: E731
    try:
        at = root
        for part in p.relative_to(root).parts:
            names = os.listdir(at) if part != ".." else [part]
            at = at / (part if part in names else next((n for n in names if fold(n) == fold(part)), part))
        return at if at != p and _same_file(at, p) else p
    except (OSError, ValueError):
        return p


def mv(case: Path, old: str, new: str) -> Outcome:
    """Move or rename a file inside the case and rewrite every markdown link to it — in the three
    owned files (through the stamp door) and in the case's own documents — so the map stays true
    (feedback 2026-09-03: one folder split broke 33 links, found only by a hand-written checker).
    An action, not an event: git keeps the history."""
    out = Outcome()
    asked, old, new = new, _case_path(case, old), _case_path(case, new)
    src = (case / old)
    try:
        is_file = src.is_file()
    except OSError:  # a name the system cannot even look up (too long — Python 3.9 raises, 3.13 says False; Codex)
        is_file = False
    if not is_file:
        raise StoreError(f"{old} is not a file in the case (paths are relative to the case: docs/x.md; "
                         f".cases/<case>/… and absolute paths inside the case are accepted too)", 4)
    if src.name in store.FILES and src.parent == case:
        raise StoreError(f"{src.name} is one of the three case files — it does not move (L3)", 2)
    if asked != asked.strip(" ") and new == asked.strip(" "):  # never another name than the one asked for (Codex, 76.1 r21–22)
        raise StoreError(f"`{asked}` has a space at an end — {new} is another name: nothing was moved; without "
                         f"it: el mv {_dash(old, new)}{_mv_word(old)} {_mv_word(new)}", 2)
    src = _true_spelling(src, case)
    dst = case / new
    if new.endswith("/") or dst.is_dir():
        dst = dst / src.name
    for p in (src, dst):
        if _real(case) not in _real(p).parents:
            raise StoreError("mv works inside the case folder only", 2)
    if dst.exists():
        raise StoreError(f"{dst.relative_to(case)} already exists — mv never overwrites", 4)
    old_rel, new_rel = src.relative_to(case).as_posix(), dst.relative_to(case).as_posix()
    if not _reads_back_as(case, dst.name, new_rel) and any(_same_spelled(p, src) for p in _proof_files(case)):
        # a proof's line would name a file el cannot find (L15, Codex, acceptance of 76.1: `mv` onto `c (draft.md` left the
        # TODO line behind) — refused before anything moves; a promise or a plain link keeps its own way: it stays as
        # written and is named (batch 71) — only a proof makes a done item claim a file that is not there
        raise StoreError(_unreadable_name(case, dst, "", moving=old_rel), 4)
    aliases = _slot_aliases(case, src)  # asked of the file system while the file still lies at its old path
    spelled = frozenset(f for _, f in _links_as_read(case) if f != _real(src) and _same_spelled(f, src))
    touched: List[str] = []
    fresh = _fresh_proofs(case)  # L8: el's rewrites below are not a change of content
    # 1. the moved file's own links follow it — when it is markdown; a pdf, an image, a script moves
    #    as bytes, its body is never read (feedback 2026-09-09: `mv X.pdf outbox/` died decoding it,
    #    nothing moved). Links TO it are rewritten like for any file (step 2).
    store.make_dirs(dst.parent)  # a refusal takes the folders it made away again
    body = None
    if src.suffix.lower() == ".md":
        body = store.read_doc(src)
    store.remember(src)
    store.remember(dst)
    n = 0
    try:
        if body is None:
            src.replace(dst)
        else:
            body, n = _rewrite_links(body, src.parent, src, dst, new_base=dst.parent, spelled=spelled, arrives=True)
            dst.write_bytes(body.encode("utf-8", "surrogateescape"))
            src.unlink()
    except _TakenOver as e:
        raise StoreError(_taken_over(case, e, old_rel, new_rel, "mv"), 4) from None
    except OSError as e:  # a rename does not say which side the system refused: the move is named whole
        if e.errno in store.DENIED:
            raise store.denied(src, e, to=dst) from None
        raise
    if n:
        touched.append(f"{new_rel} ({n} of its own)")
    try:
        touched += _follow_links(case, src, dst, out, skip=dst, aliases=aliases, spelled=spelled, arrives=True)
    except _TakenOver as e:
        raise StoreError(_taken_over(case, e, old_rel, new_rel, "mv"), 4) from None
    _carry_versions(fresh, out)
    if "README.md" not in " ".join(touched):
        _refresh_readme(case, out)  # Links follow the files
    out.say(f"moved: {old_rel} → {new_rel}" + (f" · links rewritten: {', '.join(touched)}" if touched else " · no links pointed at it"))
    return out


def relink(case: Path, old: str, new: str) -> Outcome:
    """The file already moved outside el (a plain `mv`, a rename in the editor): every link to
    `old` now points at `new` — the rewrite `el mv` does, without moving anything. The one door
    to a link in the journal, which hands cannot touch (feedback 2026-09-08: 10 dead journal links
    after files were moved without el, nothing to see them with and nothing to fix them with).
    `new` = none: the file is gone for good, or the link was an example written without backticks —
    the link is retired into literal text (`[name](old)` in inline code): the words stay verbatim,
    nothing claims a file any more. Without it a dead journal link would be a line in Order that
    nothing can close — caught on this tool's own journal within a minute of adding the check.
    A link may point at a file of the project outside the case (`../../.howto/x.md`): the path is read
    as Order prints it — from the case — and from here and from the project root (the polygon,
    2026-10-08: two agents tried both forms of a dead `.howto` link and met «inside the case folder only»)."""
    out = Outcome()
    retire = new.strip(" ").lower() == "none" and _as_typed(case, new) == new.strip(" ")  # a file called `none<LF>` is a file (Codex, 76.1 r11)
    cited = order._LINE_TAIL_RE.match(old.strip())
    if any(words == old for words, _ in _links_as_read(case)):  # the very words of a link: the name ends so (Codex, 76.5 r21)
        cited = None
    if cited and not any(p.exists() for p in _relink_places(case, old.strip())):
        # `el relink docs/old.py:12 docs/new.py` — the line is a link's tail, not the file (Codex, acceptance of 1.89.0:
        # «no links pointed at it» while `[x](old.py:12)` stayed): read as the file; every link keeps its own line
        out.say(f"`{old.strip()}` read as {cited.group('path')} — a cited line ({cited.group('tail')}) is a link's tail, "
                f"each link keeps its own")
        old = cited.group("path")
    srcs, named = _relink_choice(case, old, retire)
    src, shown = srcs[0], _shown_rel(named)
    if src.is_dir():
        raise StoreError(f"{shown} is a folder — relink mends links to a file: give each file the links name, "
                         f"el relink {_dash(named)}{_door_word(named.rstrip('/'))}/<file> <where it is now>", 2)  # `el mv` moves no folder (Codex, 76 r7)
    if src.exists():
        inside = _real(case) in _real(src).parents  # `el mv` moves files of the case only
        raise StoreError(f"{shown} exists — a link to it is not dead; " + (
            "to retire the links delete or move the file first" if retire else
            f"to move it and rewrite the links in one go: el mv {_dash(named, new)}{_mv_word(named)} {_mv_word(new)}" if inside else
            "a file of the project: move it, then the same relink"), 4)
    if retire:
        before = stamp.split(store.read(case, "README.md"))[0] if store.file_path(case, "README.md").exists() else ""
        drawn = before.count(f"]({named})") - _links_drawn(case, before).count(f"]({named})") if before else 0
        fresh = _fresh_proofs(case, None)
        touched = [t for gone_file in srcs for t in _follow_links(case, gone_file, None, out)]
        _carry_versions(fresh, out)
        if "README.md" not in " ".join(touched):
            _refresh_readme(case, out)
        n = sum(int(t.rsplit("(", 1)[1].rstrip(")").split()[0]) for t in touched) if touched else 0
        gone = " · README Links: the line el drew from its summary went with the file" if drawn > 0 else ""
        many = f", {len(srcs)} gone files read so" if len(srcs) > 1 else ""
        out.say(f"retired: {shown} — {n} link(s) now literal text `[name]({shown})`{many}" + (
            f": {', '.join(touched)}" if touched else (" (no written link pointed at it)" if drawn > 0 else
                                                      " (none pointed at it)")) + gone)
        return out
    dst = next((d for d in _relink_places(case, new) if d.is_file()), None)
    if dst is None:
        raise StoreError(f"{new} is not a file of the project (paths as Order prints them, from the case: docs/x.md, "
                         f"../../.howto/x.md) — relink points the links at a file that exists; gone for good or an example: "
                         f"el relink {_dash(old)}{_door_word(old)} none", 4)
    dst_rel = Path(os.path.relpath(dst, case)).as_posix()
    if not _reads_back_as(case, dst.name, dst_rel) and _real(src) in _proof_files(case):
        # a proof's line would name a file el cannot find — the file was renamed on disk to such a name (Codex,
        # acceptance of 76.1, round 2: `Document ] notes.md`, relink exited 0, check F20, close refused)
        raise StoreError(_unreadable_name(case, dst, old, on_disk=True), 4)
    relocated = (src, dst) if _real(case) in src.parents and _real(case) in dst.parents else None
    fresh = _fresh_proofs(case, relocated)  # L8: el's rewrites below are not a change of content
    try:
        touched = _follow_links(case, src, dst, out)
    except _TakenOver as e:
        raise StoreError(_taken_over(case, e, old, dst_rel, "relink"), 4) from None
    _carry_versions(fresh, out)
    if "README.md" not in " ".join(touched):
        _refresh_readme(case, out)
    new_rel = Path(os.path.relpath(dst, case)).as_posix()
    out.say(f"relinked: {shown} → {new_rel}" + (f" · links rewritten: {', '.join(touched)}" if touched else " · no links pointed at it"))
    return out


def _relink_places(case: Path, given: str) -> List[Path]:
    """Where a path the agent typed may lie, inside the project: an absolute or case-qualified path (`.cases/<case>/x`)
    is one place; a relative one is read from the case (as Order prints it), from here and from the project root."""
    project = _real(_project_root(case))
    raw = _as_typed(case, given)  # a line break at an end is the name's (Codex, 76.1 r10)
    p = _typed_path(raw)
    if p.is_absolute():
        found = [_real(p)]
    else:
        norm = _case_path(case, raw)
        found = [_real(case / norm)] if norm != raw else list(dict.fromkeys(
            _real(c) for c in (case / p, Path.cwd() / p, project / p)))
    return [c for c in found if c == project or project in c.parents]


def _relink_choice(case: Path, given: str, retire: bool) -> Tuple[List[Path], str]:
    """(the file or files `given` names for relink, how to show them) — one choice over every reading of the typed path that
    a link of this case makes: from the case, from here, from the project, and the very words a link is written in, from the
    folder of the document that holds it — that is how Order prints a target (Codex, 76.5: seven rounds of separate
    branches, each leaving a pair of readings unasked). relink is the door of dead links, so the gone files decide: to
    retire, all of them; to point elsewhere, the one — two are asked for by absolute path. A path outside the project is
    taken when a link names it: the rewrite touches this case's links only."""
    links = _links_as_read(case)  # as Order reads them: one quoted in code is an example (Codex, 76.5 r13)
    linked = {file for _, file in links}
    named = {file for words, file in links if words == given} or {file for words, file in links if words == given.strip(" ")}
    typed = given.strip(" ")
    if given != typed and named:  # the words with their outer space are a link's own: ` old.pdf` (Codex, 76.5 r11)
        readings = named
    else:
        readings = named | set(_relink_places(case, given))
        p = _typed_path(typed)
        if p.is_absolute():
            try:
                readings |= {_real(p)}
            except (OSError, RuntimeError, ValueError):
                pass
    readings &= linked
    gone = sorted(r for r in readings if not order._exists(r))
    if gone and (retire or len(gone) == 1):
        inside = len(gone) == 1 and _real(_project_root(case)) in gone[0].parents
        return gone, Path(os.path.relpath(gone[0], case)).as_posix() if inside else given
    if gone:
        raise StoreError(f"{typed} names {len(gone)} files the links of this case point at, {len(gone)} gone files: "
                         f"{' · '.join(map(str, gone))} — give the one you mean as an absolute path: el relink <path> …", 2)
    alive = sorted(readings)
    if len(alive) == 1:  # the file a link names, not another of the same spelling (Codex, 76.5 r14): said by its own path
        return alive, Path(os.path.relpath(alive[0], case)).as_posix()
    if alive:  # the words name files that exist: nothing of them is dead
        raise StoreError(f"{typed} is written in links to {len(alive)} file(s) that exist: {' · '.join(map(str, alive))} — "
                         f"relink mends dead links; to move a file and rewrite its links in one go: "
                         f"el mv <its path from the case> <new path>", 4)
    src = _relink_source(case, given)
    return [src], Path(os.path.relpath(src, case)).as_posix()


def _links_as_read(case: Path) -> List[Tuple[str, Path]]:
    """[(the path as a link of this case writes it, the file it names)] — every link of the three files and of the case's
    documents, read as Order reads them, each from the folder of the document that holds it."""
    texts = []
    for name in ("README.md", "TODO.md", "JOURNAL.md"):
        try:
            body = stamp.split(store.read(case, name))[0]
        except (StoreError, OSError):
            continue
        event = name == "JOURNAL.md"  # a link an old el cut across two lines is read whole, as Order reads it (Codex, 76.5 r18)
        texts += [(part, case, event) for part in (order.journal_parts(grammar.mend_cuts(body)) if event else [body])]
    for f in store.case_files(case, ".md"):
        if f.parent == case and f.name in store.FILES:
            continue
        try:
            texts.append((store.read_doc(f), f.parent, False))
        except (OSError, ValueError):
            continue
    found = []
    for text, base, journal in texts:
        for target in order.link_targets_as_written(text, journal):
            t = order.link_parts(target, base)
            try:
                found += [(t.path, _real(base / t.path))] if t is not None else []
            except (OSError, RuntimeError, ValueError):
                continue
    return found


def _relink_source(case: Path, given: str) -> Path:
    """The file `given` names when no link of the case does: read from the case, as Order prints a path."""
    places = _relink_places(case, given)
    if not places:
        raise StoreError(f"{given} leads outside the project — relink mends links to files of this project", 2)
    return places[0]


def _literal(words: str, taken: frozenset = frozenset()) -> str:
    """`words` as one code span, every character kept — a backtick inside too: the fence is the shortest run the words do
    not hold, which is all CommonMark asks. One longer than the longest made three at the start of a line, a block fence to
    a reader, and hid the rest of the document with its links (Codex, 76.5 r12; my own edge of round 5). `taken`: runs that
    stand around, one of which would pair with the fence."""
    runs = {len(x) for x in re.findall(r"`+", words)} | taken
    fence = "`" * next(n for n in range(1, len(runs) + 2) if n not in runs)
    pad = " " if words.startswith("`") or words.endswith("`") else ""
    return f"{fence}{pad}{words}{pad}{fence}"


def _retire_links(text: str, base: Path, src: Path, journal: bool = False):
    """Every link and definition in `text` (living in `base`) that names `src` becomes inline code — the words stay, the
    claim of a file goes. Returns (text, count). A link whose name holds another link keeps the name — the picture of
    `[![preview](preview.png)](report.pdf)` is a link of its own — and only its `(target)` goes literal; so does that of a
    fragment `](path)` with no name before it, which Order counts all the same. Two code spans never touch: a backtick beside
    a new one gets a space between them, or the two would read as one run (Codex, 76.5, rounds 12–13)."""
    found = order.links(text, journal)
    gone = {_real(src)}
    edits = []
    for x in found:
        if _names_one_of(x.target, base, gone) is None:
            continue
        holds = x.name is not None and any(x.name[0] <= y.start < x.name[1] for y in found)
        a, b = (x.start - 1, x.end + 1) if not x.definition and (x.name is None or holds) else x.whole
        edits.append((a, b))
    if not edits:
        return text, 0
    stay = [x.target for x in found if not any(a <= x.start < b for a, b in edits)]
    around = frozenset(len(x) for x in re.findall(r"`+", text))
    for taken in (frozenset(), around):  # written, then read: a backtick left open before the link would pair with the new
        out, at = "", 0  # fence and leave the link standing (Codex, 76.5 r19) — then a fence no run of the text equals
        for a, b in sorted(edits):
            out += text[at:a]
            out += (" " if out.endswith(("`", "\\")) else "") + _literal(text[a:b], taken) + (" " if text[b:b + 1] == "`" else "")
            at = b
        out += text[at:]
        if [x.target for x in order.links(out, journal)] == stay:
            break
    return out, len(edits)


def _follow_links(case: Path, src: Path, dst: Optional[Path], out: Outcome, skip: Optional[Path] = None,
                  aliases: Optional[Dict[str, Tuple[Path, bool]]] = None, spelled: frozenset = frozenset(),
                  arrives: bool = False) -> List[str]:
    """Every link to `src` in the case now points at `dst` (or, with `dst` None, is retired into
    literal text): every other markdown file of the case except `skip` (a moved file, already rewritten)
    and the legacy archive first — the phase files hold the goals the TODO and README doors draw from —
    then the three owned files through the stamp door (README last, so its derived `last:` reads the
    rewritten journal). Returns what was touched, the owned files first, for the report."""
    old_rel = Path(os.path.relpath(src, case)).as_posix()  # a project file outside the case climbs: ../../.howto/x.md
    new_rel = Path(os.path.relpath(dst, case)).as_posix() if dst is not None else None

    kept: List[Tuple[str, str]] = []

    def rewrite(text: str, base: Path, names: bool = True, where: Optional[str] = None):
        if dst is None:
            return _retire_links(text, base, src)
        orig = text
        text, n = _rewrite_links(text, base, src, dst, names=names, spelled=spelled, arrives=arrives)
        text, k = _rewrite_slots(text, case, src, dst, where, kept, orig=orig, aliases=aliases)  # a promise follows
        return text, n + k

    touched: List[str] = []
    documents: List[str] = []
    # every other markdown file of the case (documents, phase files), never the legacy archive — first: the TODO and README
    # doors draw a phase line from its file's goal, and a goal rewritten after them was drawn back old (2026-12-03)
    phase_paths = _phase_paths(case)  # the phase files el reads a goal from — by `_phase_file`, not by the suffix
    listed = list(store.case_files(case, ".md"))
    seen_real = {os.path.realpath(x) for x in listed}
    for p in listed + [q for q in phase_paths if os.path.realpath(q) not in seen_real]:
        rel = p.relative_to(case)
        if p == skip:
            continue
        if p.parent == case and p.name in store.FILES:
            continue
        try:
            with p.open(encoding="utf-8", newline="") as fh:  # its line endings as written — CRLF stays (round 21)
                text = fh.read()
        except UnicodeDecodeError:  # its links are rewritten byte for byte — the bytes UTF-8 does not read are carried through
            raw = store.read_doc(p)  # (Codex, 76.5 r21: Order named a dead link of such a note, and the door it printed
            new_raw, n = (_rewrite_links(raw, p.parent, src, dst, spelled=spelled, arrives=arrives) if dst is not None  # passed it by); its
                          else _retire_links(raw, p.parent, src))  # promises are left as they are
            if n:
                store.write_file(p, new_raw)
                documents.append(f"{rel.as_posix()} ({n})")
            out.warn(f"{rel.as_posix()} is not UTF-8 text — its promises are left as they are" + ("" if n else ", and no link in it changed"))
            continue
        except OSError as e:  # a link left dead (by this very move, too) or leading to itself: nothing there to rewrite
            if e.errno in (errno.ENOENT, errno.ELOOP):  # (round 22 of 71; Codex, 76.5 r23: `Report.md` -> `Report.md`)
                continue
            raise
        in_phases = (any(os.path.realpath(p) == os.path.realpath(q) for q in phase_paths)  # a phase file — as
                     and _is_phase_file(text))  # `_phase_file` names it and its reader reads one — holds a goal
        new_text, n = rewrite(text, p.parent, where="phase" if in_phases else None)
        if n:
            store.write_file(p, new_text)
            documents.append(f"{rel.as_posix()} ({n})")
    for name in ("JOURNAL.md", "TODO.md", "README.md"):
        p = store.file_path(case, name)
        if not p.exists():
            continue
        text, _ = stamp.split(store.read(case, name))
        if name == "JOURNAL.md":
            text = grammar.mend_cuts(text)  # a link el once cut is found whole (feedback 2026-10-15)
        if name == "README.md" and dst is None:  # el's own Links line goes with the file — the render decides what is el's
            text = _links_drawn(case, text)  # (a report, 2026-11-11: retired first, it stayed as text of the agent's)

        def put(body: str) -> None:
            if name == "README.md":
                _write_readme(case, body, out)
            else:
                out.absorb(store.write(case, name, body))

        for names in (True, False):
            event = name == "JOURNAL.md"
            one = ((lambda part: _rewrite_links(part, case, src, dst, names=names, journal=event, spelled=spelled, arrives=arrives))
                   if dst is not None else (lambda part: _retire_links(part, case, src, event)))
            # the journal event by event, as Order reads it: code is judged inside each event (order.journal_parts)
            done_parts = [one(part) for part in (order.journal_parts(text) if name == "JOURNAL.md" else [text])]
            links_text, n = "".join(x for x, _ in done_parts), sum(k for _, k in done_parts)
            if name == "JOURNAL.md":
                links_text = _rewrap_events(links_text)  # a headline el's rewrite pushed past F7 wraps, not refuses
            k = links_text.count(f"`{old_rel}`") if new_rel else 0
            if new_rel:
                links_text = links_text.replace(f"`{old_rel}`", f"`{new_rel}`")
            here: List[Tuple[str, str]] = []
            where = {"TODO.md": "todo", "README.md": "readme"}.get(name)
            full, slots = (_rewrite_slots(links_text, case, src, dst, where, here, orig=text, aliases=aliases)
                           if dst is not None else (links_text, 0))
            if full == text:
                kept.extend(here)
                break
            try:
                put(full)
                kept.extend(here)
                touched.append(f"{name} ({n + k + slots})")
                break
            except StoreError as e:
                if e.code != 3:
                    raise
            # refused at the limit: the links first, then each promise through the same door — one that would pass its
            # line's limit stays as written (a move never becomes a refusal through el's own rewrite; Codex, rounds 5–6)
            if links_text != text:
                try:
                    put(links_text)
                except StoreError as e:  # a renamed link made a line of the agent's too long: its name stays, the path follows
                    if not names or e.code != 3:
                        raise
                    out.warn(f"{name}: link names kept as they were — the new file name would break a limit "
                             f"({str(e).splitlines()[-1].strip()}); the paths follow the file")
                    continue
            kept.extend(here)
            cur, laid, skip = links_text, 0, 0
            while True:
                one: List[str] = []
                cand, c = _rewrite_slots(cur, case, src, dst, where, None, only=skip, done=one, orig=text, aliases=aliases)
                if not c:
                    break
                try:
                    put(cand)
                    cur, laid = cand, laid + 1
                except StoreError as e:
                    if e.code != 3:
                        raise
                    said = [ln.strip() for ln in str(e).split("\n") if ln.strip()]  # the door's own reason (round 14)
                    kept.append((one[0], f"the write door would refuse the line — {order._short(said[-1], 120)}"))
                    skip += 1
            if cur != text:
                touched.append(f"{name} ({n + k + laid})")
            break
    for slot, why in dict.fromkeys(kept):
        out.warn(f"{slot} stays as written — the new path cannot stand in the promise ({why}): rename the file, or say the "
                 f"promise in other words (el todo expect N.M \"…\")")
    return touched + documents


# ---- dates: what the tool can count -----------------------------------------------------------------
STATE_DUE_RE = re.compile(r"^- due: (\d{4}-\d{2}-\d{2})(?:\s*[·—–-]?\s*(.*))?$", re.M)


def _child_readme_link(parent: Path, child: Path) -> str:
    """`[child-name](child-name/README.md)` — from a normal parent; `.cases/…` from the project case."""
    return _case_link(child.name, _is_project(parent))


def _case_link(name: str, root_mode: bool) -> str:
    """How el points at a nested case from its parent, wherever it draws one — a phase's `waits:`, the State line
    `ждёт:`, the cases block of Links, the proof line of the child's outcome: a link to the child's README, the face
    of the case (F6, F18). Feedback 2026-09-30: `waits:` and `ждёт:` were bare folder names — no click in the editor."""
    return f"[{name}]({order.CASES_DIR + '/' if root_mode else ''}{name}/README.md)"


def _when(days: int) -> str:
    """`today` · `in 3 days` · `2 days ago` — how the tool says a distance in days."""
    if days == 0:
        return "today"
    if days > 0:
        return f"in {days} day{'s' if days != 1 else ''}"
    return f"{-days} day{'s' if days != -1 else ''} ago"


def _dated(todo: grammar.Todo, readme_body: str, today: dt.date):
    """(overdue, due today, next 7 days, deadline) — from `— due:` items of open phases and the
    State line `- due: YYYY-MM-DD · what` (the case deadline). Held and done items do not count."""
    items = []
    for p in todo.phases:
        if p.done:
            continue
        for it in grammar.flat(p.items):
            if it.due and not it.done and not it.held:
                try:
                    items.append((it, dt.date.fromisoformat(it.due)))
                except ValueError:
                    continue
    overdue = [(it, d) for it, d in items if d < today]
    due_today = [it for it, d in items if d == today]
    week = [(it, d) for it, d in items if today < d <= today + dt.timedelta(days=7)]
    deadline = None
    m = STATE_DUE_RE.search(readme_body)
    if m:
        try:
            deadline = (dt.date.fromisoformat(m.group(1)), (m.group(2) or "").strip())
        except ValueError:
            deadline = None
    return overdue, due_today, week, deadline


def _evidence_line(todo: grammar.Todo) -> Optional[str]:
    """`evidence: 11 done · file 3 · owner 7 · untyped 1` — the done items of the open phases by the kind
    of their evidence (F20). A count, not an Order line: an item ticked before 1.5.0 has no kind and
    is read, never nagged — the rule lives at the write door (the owner's word, 2026-09-14)."""
    done = [it for p in todo.phases if not p.done for it in grammar.flat(p.items) if it.done]
    if not done:
        return None
    parts = [f"{k} {n}" for k in grammar.EVIDENCE_KINDS if (n := sum(1 for it in done if any(kd == k for kd, _ in it.evidence)))]
    untyped = sum(1 for it in done if not it.evidence)
    if untyped:
        parts.append(f"untyped {untyped}")
    return f"evidence: {len(done)} done · " + " · ".join(parts) + f" — {EVIDENCE_TRUST}"


# What el itself verified, said next to every count of proofs (feedback 2026-09-22: a well-formed record made
# a run nobody repeated look verified — «check 0 violations» read as «proved»). A file is checked to exist;
# run · ref · owner are recorded as reported. Structure passing is not evidence complete.
EVIDENCE_TRUST = "el checked: file exists, a case file its version · run, ref, owner: as reported"


PROBLEM_UNTIL_RE = re.compile(r"\buntil: (\d{4}-\d{2}-\d{2})")


def _problem_untils(readme_body: str):
    """(k, line, date) for every Problems line carrying `until: YYYY-MM-DD` — a workaround that is tolerated
    until a date (the owner's word, 2026-09-15: a crutch used for three months must have a return moment,
    or it becomes permanent). The tool counts the date; whether the crutch still stands is the owner's."""
    parsed = grammar.parse_readme(readme_body)
    if parsed.errors:
        return []
    found = []
    for k, ln in enumerate(parsed.sections.get("Problems", []), start=1):
        m = PROBLEM_UNTIL_RE.search(ln)
        if m:
            try:
                found.append((k, ln.lstrip("- ").strip(), dt.date.fromisoformat(m.group(1))))
            except ValueError:
                continue
    return found


def _until_lines(readme_body: str) -> List[str]:
    today = dt.date.today()
    return [f"problem {k} «{order._short(ln, 50)}» passed its until date {d.isoformat()} ({_when((d - today).days)}) → fixed: "
            f"el readme drop problems {k} · still needed: el readme edit problems {k} \"… until: <new date>\""
            for k, ln, d in _problem_untils(readme_body) if d < today]


def _dates_line(todo: grammar.Todo, readme_body: str) -> Optional[str]:
    today = dt.date.today()
    overdue, due_today, week, deadline = _dated(todo, readme_body, today)
    untils = [(k, ln, d) for k, ln, d in _problem_untils(readme_body) if d >= today]
    if not (overdue or due_today or week or deadline or untils):
        return None
    parts = [f"today {today.isoformat()}"]
    if overdue:  # named first, by number and date (feedback 2026-09-22: a count «see Order» hid 1.10 a day late)
        parts.append("OVERDUE: " + ", ".join(f"{it.ref} ({d.isoformat()[5:]}, {_when((d - today).days)})" for it, d in overdue)
                     + " — exits in Order")
    if due_today:
        parts.append("due today: " + ", ".join(f"{it.ref} «{it.text}»" for it in due_today))
    if week:
        parts.append("next 7 days: " + ", ".join(f"{it.ref} ({d.isoformat()[5:]})" for it, d in week))
    if deadline:
        d, what = deadline
        parts.append(f"deadline {d.isoformat()}{f' «{what}»' if what else ''} {_when((d - today).days)}")
    for k, ln, d in untils:
        parts.append(f"problem {k} «{order._short(ln, 40)}» until {d.isoformat()} {_when((d - today).days)}")
    return "dates: " + " · ".join(parts)


RULE_ITEMS_LINK_RE = re.compile(r"^\s*- rule:\s*items\s+link\b", re.M | re.I)
RULE_ITEMS_LINK = 'rule: items link their material'


def _items_link_rule(readme_body: str) -> bool:
    """The case rule «every item links the material it needs» — a Context line
    `- rule: items link their material`. Opt-in: a coding case rarely needs a document per item, a
    coordination case always does, and only the case can say which it is (feedback 2026-09-03)."""
    return RULE_ITEMS_LINK_RE.search(readme_body) is not None


def _blind_items(todo: grammar.Todo, readme_body: str) -> List[str]:
    if not _items_link_rule(readme_body):
        return []
    blind = [it for p in todo.phases if not p.done for it in p.items if not it.done and "](" not in _item_context(it)]
    if not blind:
        return []
    shown = ", ".join(f"{it.ref}" for it in blind[:6]) + (f" … +{len(blind) - 6}" if len(blind) > 6 else "")
    return [f"{len(blind)} item(s) without a link to their material — {shown} → el todo edit N.M \"text — [name](docs/file.md)\" "
            f"(this case's rule: items link their material)"]


def _overdue_lines(todo: grammar.Todo, readme_body: str) -> List[str]:
    overdue = _dated(todo, readme_body, dt.date.today())[0]
    return [f"overdue: {it.ref} «{it.text}» was due {d.isoformat()} → el todo done {it.ref} <kind> \"…\" · "
            f"el todo due {it.ref} <date> · el todo cancel {it.ref} \"why\"" for it, d in overdue]


# ---- entry, order and check ---------------------------------------------------------------------
def _journal_headlines(journal: grammar.Journal, limit: int, journal_path: str = "JOURNAL.md") -> List[str]:
    """The last `limit` entries as headlines only: no body lines, no legacy tool noise
    (`DECISION · todo …` written by v0.7–0.8 for every TODO edit). Bodies stay on disk."""
    total = len(journal.entries)
    lines = [f"# JOURNAL — last {min(limit, total)} of {total} entries (headlines; bodies in {journal_path})"]
    shown, hidden = 0, 0
    for e in journal.entries[:limit]:
        events = [ev for ev in e.events if not (ev.type == "DECISION" and ev.text.startswith("todo "))]
        if not events:
            continue
        if shown >= ENTRY_EVENTS:
            hidden += len(events)
            continue
        lines.append(f"- {e.date} {e.time} · {e.phase}")
        room = ENTRY_EVENTS - shown
        lines.extend(f"  {ev.type} · {ev.text}" for ev in events[:room])
        shown += min(len(events), room)
        hidden += max(len(events) - room, 0)
    if hidden:
        lines.append(f"  … +{hidden} event line(s) more in these entries — JOURNAL.md (the entry shows {ENTRY_EVENTS})")
    return lines


def _read_only_note(shown: str) -> str:
    """A look where the system lets nothing be written (Codex, 2026-11-08): what el could not refresh, and that what it
    shows is still true — drawn now from the files as they are."""
    return (f"read-only here ({store.READ_ONLY}): not refreshed — {', '.join(store.READ_ONLY_FILES) or 'the files el redraws'}; "
            f"{shown} — a session that may write here refreshes them with el")


def _refresh_readme(case: Path, out: Outcome, look: bool = False) -> str:
    """On entry the README follows the folder: Links from the files, `last:` from the journal,
    `progress:` from TODO. Written only when something changed; failures never block the entry.
    `look` — the entry and `el order`, which say a denied write once in their own line (_read_only_note); every other
    caller is a write and warns."""
    body, _ = stamp.split(store.read(case, "README.md"))
    derived = _derive_readme(case, body)
    _say_drawn_edits(out)
    shown = body
    if derived != body:
        try:
            out.absorb(store.write(case, "README.md", derived))
            out.say("README refreshed: Links from the files' summary lines · last: from the journal")
            _refresh_parents(case, out)
            shown = derived
        except StoreError as e:
            if getattr(e, "denied", False):  # the system let nothing be written: a look says it once in its own line,
                if not look:                 # a write command is refused whole and put back (not a warning after «moved»)
                    raise
            else:
                out.warn(f"README not refreshed — {e}")
    _redraw_todo(case, out, look=look)  # whether or not README changed (Codex, 2026-11-30)
    return shown


def _close_command(case: Path, p: grammar.Phase, journal: Optional[grammar.Journal]) -> str:
    """The close of phase P as it will be taken now: with the reflect, align and howto its gates still ask in one command —
    a printed close without them is refused (the second hand, 2026-11-06)."""
    needs: List[str] = []
    if journal is not None:
        for m in _closing_checks(case, p, journal):
            if "result:" in m or "is missing (F12)" in m:
                continue
            needs.append(m)
    ask_howto = journal is not None and bool(_unanswered_problems(_events_for_phase(journal, f"p{p.n}")))
    flags = ((" --reflect \"…\" --align \"…\"" if any("reflect:" in n or "align:" in n for n in needs) else "")
             + (" --howto \"none: why\"" if ask_howto else ""))  # a recipe path or «none: why» — «…» was refused
    return f"el phase close {p.n} \"what came out\"{flags}"


def _ended_phase_lines(case: Path, todo: grammar.Todo, journal: Optional[grammar.Journal], readme_body: str = "") -> List[str]:
    """A phase whose every item ended is ready to end itself — the moment the owner decides: close it,
    or add what is still missing. The tool forces the downward rule (an open item holds its phase);
    the upward one is shown here (feedback 2026-09-14: phase 4 stood open over one [x] item and
    `order` said everything was in place). A phase with no items says nothing — nothing ended there.
    The line names what the close still needs, so the command it offers is one the tool will take."""
    lines: List[str] = []
    cur = _flying(case, todo)
    for p in sorted(todo.phases, key=lambda x: x.n):
        if p.done or not p.items or any(not it.done for it in p.items):
            continue
        prev = max((q for q in todo.phases if q.n < p.n), key=lambda q: q.n, default=None)
        if (cur is not None and cur.n != p.n and not _phase_file(case, p.n, p.name).exists()
                and (prev is None or prev.done)):  # L4: it cannot close from the plan, and opening asks for the detour (F26)
            lines.append(f"phase {p.n} {p.name}: every item ended, planned and never opened while {cur.n} {cur.name} is in flight → "
                         f"pause it for this one: el phase open {p.n} --why \"what came up\" ({cur.n} resumes when {p.n} ends), "
                         f"then el phase close {p.n} \"what came out\"")
            continue
        needs: List[str] = []
        if journal is not None:
            for m in _closing_checks(case, p, journal):
                if "result:" in m or "is missing (F12)" in m:
                    continue
                needs.append((m.split(" → ", 1)[1] if " → " in m else m.split(": ", 1)[-1]).split(" · or")[0].strip())
        ask_howto = journal is not None and bool(_unanswered_problems(_events_for_phase(journal, f"p{p.n}")))
        if ask_howto:
            needs.append('the recipe question: --howto ".howto/<verb>.md" · or --howto "none: why"')
        flags = ((" --reflect \"…\" --align \"…\"" if any("reflect:" in n or "align:" in n for n in needs) else "")
                 + (" --howto \"none: why\"" if ask_howto else ""))  # a placeholder that passes: «…» is refused (2026-11-06)
        one = f" · or in one command: el phase close {p.n} \"…\"{flags}" if flags else ""
        unaccepted = [it for it in grammar.flat(p.items) if it.done and not it.accepted] if _two_hands(readme_body) else []
        if unaccepted:  # two hands: the second hand before the close (feedback 2026-09-25: Order used to say «close it»)
            first = f"{unaccepted[0].ref}"
            ms = sorted(it.m for it in unaccepted)
            many = (", ".join(it.ref for it in unaccepted) if any(it.k for it in unaccepted)  # F25: sub-items by name
                    else f"{p.n}.{ms[0]}-{p.n}.{ms[-1]}" if len(ms) > 1 else first)
            lines.append(f"phase {p.n} {p.name}: every item ended ({len(p.items)} done), {len(unaccepted)} not accepted → a fresh session "
                         f"accepts first: el todo brief {first} (the owner's word instead: el todo accept {many} --by owner \"…\"); "
                         f"then close: el phase close {p.n} \"what came out\"" + (f" — also: {' · '.join(needs)}{one}" if needs else ""))
            continue
        spot = _spot_due(case, p, journal)
        if spot:  # how far to trust the acceptances comes before the close that rests on them
            lines.append(f"phase {p.n} {p.name}: every item ended ({len(p.items)} done) — before the close rests on its acceptances, "
                         f"{spot}; then close: el phase close {p.n} \"what came out\"" + (f" — also: {' · '.join(needs)}{one}" if needs else ""))
            continue
        lines.append(f"phase {p.n} {p.name}: every item ended ({len(p.items)} done) → close it: el phase close {p.n} \"what came out\""
                     + (f" — first: {' · '.join(needs)}{one}" if needs else "")
                     + f" · or add what is missing: el todo add {p.n} \"…\"")
    return lines


def _unready_lines(case: Path, root: Path, todo: grammar.Todo, readme_body: str) -> List[str]:
    """The owner's case whose every phase ended and every child closed, neither ready nor closed: the moment of decision
    is named, not forced (the polygon, 2026-10-08, pm-haiku-13: four sessions and two more wrote «awaits the owner» into
    next: as prose, Order said ✓, and the case hung open with nothing for the owner to close). Two honest exits."""
    if not todo.phases or any(not p.done for p in todo.phases) or _ready_value(readme_body) or grammar.is_closed(readme_body):
        return []
    if not _owner_closes(root, case):
        return []
    if any(order.child_status(k)[0] != "closed" for k in order.child_cases(case, _is_project(case))):
        return []
    free = max(p.n for p in todo.phases) + 1
    gate = _case_promise_gate(case, todo, readme_body)  # what `done` would refuse is said first, never a command it refuses
    if gate:
        return [f"every phase ended and the case is not said ready — before el done: {gate[len('cannot close the case: '):]}"]
    try:
        asked = _case_problems_unanswered(_journal(case))
    except StoreError:
        asked = []
    howto = (f" --howto \"none: why\" ({len(asked)} PROBLEM(s) no recipe answers — a recipe written for them: "
             f"--howto .howto/verb.md)") if asked else ""
    return [f"every phase ended and the case is not said ready — the agents' part ends with el done \"what came out\"{howto} "
            f"(ready: the owner's word closes it) · more work first: el phase plan {free} \"Name\" --goal \"…\""]


def _frozen_proofs(case: Path) -> set:
    """Resolved paths of case files that are versioned proofs of done items — running phases from TODO, closed ones from their
    files: a file an acceptance stands on is frozen, and no Order line asks to edit it (feedback 2026-10-14: 14 accepted
    reports and pre-registered protocols asked to rephrase their summary — the edit would change the version under the
    acceptance, or erase the «written before the data» a protocol's file time proves)."""
    running, closed = _versioned_proofs(case)
    return running | closed


def _proof_files(case: Path) -> set:
    """Resolved paths of every file proof of a done item in this case and the cases above it, versioned or not — a file of
    the project is a proof too, and a link to it that el cannot read back reads «gone» as surely (Codex, 76.1, round 7)."""
    found = set()
    for owner in _proof_owners(case):
        try:
            todo = store.todo_of(owner)
        except StoreError:
            continue
        for p in todo.phases:
            base = _phase_file(owner, p.n, p.name).parent if p.done else owner
            for it in grammar.flat(_closed_phase_items(owner, p) if p.done else p.items):
                for kind, proof in (it.evidence if it.done else []):
                    if kind == "file":
                        found.add(_real(base / _link_path(grammar.split_fingerprint(proof)[0])))
    return found


def _versioned_proofs(case: Path) -> Tuple[set, set]:
    """(running, closed): resolved paths of files that are versioned proofs of done items in this case and the cases above
    it (a parent may prove by a document inside its child) — of running phases, read from TODO, and of closed ones, read
    from their files. el carries the version of a running proof along with its own rewrites (`mv`, `relink`,
    `order --adopt`); a closed phase is history — the bytes its acceptance stood on are not rewritten by el, so a file it
    holds gets no summary from `--adopt` (Codex's acceptance of 2026-11-07: --adopt wrote line 2 into a closed phase's
    proof, the phase file kept the old version, and nothing said so — a closed phase is not re-checked)."""
    running, closed = set(), set()
    for owner in _proof_owners(case):
        try:
            todo = store.todo_of(owner)
        except StoreError:
            continue
        for p in todo.phases:
            base = _phase_file(owner, p.n, p.name).parent if p.done else owner  # a phase file links from phases/
            for it in grammar.flat(_closed_phase_items(owner, p) if p.done else p.items):  # sub-items too (Codex, 2026-10-14)
                for kind, proof in (it.evidence if it.done else []):
                    link, was = grammar.split_fingerprint(proof)
                    if kind == "file" and was:
                        (closed if p.done else running).add((base / _link_path(link)).resolve())
    return running, closed


WORK_SINCE_MARGIN = 900  # seconds before the work in flight began that still count as it: a clock set back since then


def _work_since(case: Path, todo: grammar.Todo, journal: Optional[grammar.Journal]) -> Optional[float]:
    """When the work in flight began — the moment the files it touched are counted from: the phase in flight opened (its
    first PHASE event); with no phase in flight, the newest phase event — the end of the work before. None: no phase has
    moved yet (or the journal cannot say), so the whole case is the work in flight."""
    if journal is None or journal.errors or todo.errors:
        return None

    def at(e) -> Optional[float]:
        try:
            return dt.datetime.strptime(f"{e.date} {e.time or '00:00'}", "%Y-%m-%d %H:%M").timestamp()
        except ValueError:
            return None
    flight = {f"p{p.n}" for p in _running_phases(case, todo) if not p.held}
    if flight:
        opened = [at(e) for e in journal.entries if e.phase in flight and any(ev.type == "PHASE" for ev in e.events)]
        opened = [t for t in opened if t is not None]
        began = min(opened) if opened else None
    else:
        moved = [at(e) for e in journal.entries if any(ev.type == "PHASE" for ev in e.events)]
        moved = [t for t in moved if t is not None]
        began = max(moved) if moved else None
    if began is None:
        return None
    # a clock set back after the phase opened (a corrected clock; the journal keeps newest-first, so its stamps run ahead)
    # must not make a new file look older than the work — never later than now, and a margin (a Codex acceptance,
    # 2026-11-06: a journal stamped 19:07 at 19:02 hid a file made at 19:03). Daylight saving needs no margin: an
    # ambiguous wall minute reads as its earlier instant, which only widens the work. A clock set back further than the
    # margin can still hide a file from the entry; `el order` and `el check` see every file.
    return min(began, dt.datetime.now().timestamp()) - WORK_SINCE_MARGIN


def _held_back_line(count: int, since: float) -> str:
    when = dt.datetime.fromtimestamp(since).strftime("%Y-%m-%d %H:%M")
    return (f"({count} file(s) from before the work in flight — since {when} — are not checked here: history is not "
            f"reproached; the whole case: el order)")


def _order_lines(case: Path, root: Path, readme_body: str, journal: Optional[grammar.Journal], full: bool = False,
                 scoped: bool = False, held_back: Optional[list] = None) -> List[str]:
    """Order of the case. `scoped` (the entry, `el readme`, the recitation): the files are checked as far as the work in
    flight touched them — counted into `held_back` as one aside line; `el order` and `el check` see every file."""
    parsed = grammar.parse_readme(readme_body)
    links = parsed.sections.get("Links", []) if not parsed.errors else []
    since = None
    if scoped:
        try:
            since = _work_since(case, store.todo_of(case), journal)
        except StoreError:
            since = None
    held: list = []
    running, closed = _versioned_proofs(case)
    lines = order.report(case, _is_project(case), readme_body, journal, links, frozen=running | closed, history=closed,
                         full=full, since=since, held_back=held)
    if since is not None and held and held[0] and held_back is not None:
        held_back.append(_held_back_line(held[0], since))
    try:
        todo_now = _unfold(case, store.todo_of(case))
        lines.extend(_overdue_lines(todo_now, readme_body))  # a date that passed is out of order
        lines.extend(_until_lines(readme_body))                # a workaround past its until date (F3)
        lines.extend(_blind_items(todo_now, readme_body))    # an item with nowhere to go (case rule)
        lines.extend(_gone_lines(case, todo_now))              # waiting for something that no longer exists (F19)
        lines.extend(_closed_wait_lines(case, todo_now))       # waiting for a child that closed, its close cut off (L7)
        ended = _ended_phase_lines(case, todo_now, journal, readme_body)  # every item ended: accept, then close (F20, F23)
        if not full and len(ended) > order.COUNTED_AFTER:  # many of one kind: the first whole, the rest by number (a Codex
            rest = [m.group(1) for m in (re.match(r"phase (\d+) ", ln) for ln in ended[1:]) if m]  # long case: 11 lines,
            ended = [ended[0] + f" — and {len(rest)} more phase(s) where every item ended: {', '.join(rest)} "  # 4 KB)
                                f"(each with its own command: el order)"]
        lines.extend(ended)
        lines.extend(_promise_lines(case, todo_now))               # a promised proof nobody works towards (F12)
        lines.extend(_fork_lines(case, todo_now))                  # a fork decided, its other side still open (F12)
        lines.extend(_spot_lines(case, todo_now, journal))         # many accepted, how far to trust them unmeasured (F23)
        lines.extend(_case_promise_lines(case, todo_now, readme_body))  # the same, one size up: the case's promise (L6)
        lines.extend(_expect_gap_lines(case, todo_now))            # an item of a running phase with no expectation (F22)
        lines.extend(_running_order_lines(case, todo_now))         # the phase in flight is held to the current form
        lines.extend(_refuted_lines(todo_now))                     # a fact resting on a refuted one (the fact chain)
        lines.extend(_stalled_lines(todo_now, journal))            # an item sent back again and again is stuck (F23)
        lines.extend(_later_lines(todo_now, journal))              # a thought the boundaries keep passing by (F24)
        lines.extend(_scope_lines(case, todo_now, readme_body, journal))  # a running phase without the owner's scope (F24)
        lines.extend(_off_path_lines(case, todo_now, readme_body))          # a closed phase no line of the path holds (H11)
        lines.extend(_unaccepted_lines(case, todo_now, readme_body))  # done by one hand, not yet accepted by another (F23)
        lines.extend(_unready_lines(case, root, todo_now, readme_body))  # the owner's case ended below, not said ready
        stale = _stale_next_line(case, todo_now, readme_body)  # `next:` names only steps that are over (Codex #29)
        if stale:
            lines.append(stale)
    except StoreError:
        pass
    lines.extend(onboarding.order_lines(_project_root(case)))  # S6: a block el cannot keep current (edited or pasted by hand)
    lines.extend(order.people_lines(root))  # L10: a card every case reads before calling that person
    lines.extend(someday_order_line(root))  # ideas an older el left in closed cases (the owner's word, 2026-11-12)
    lines.extend(order.shared_links_lines(case, root, readme_body))  # the same description in two cases → one card
    legacy = store.legacy_files(case)
    if legacy:
        lines.insert(0, f"legacy file(s) outside Elephant's grammar, never stamped: {', '.join(n for n, _ in legacy)} → "
                        f"{store.MIGRATE_HINT}")
    for rec in store.recover_files(case):
        lines.append(f"pending {rec.name} → re-enter its lines with el, then: rm '{rec}' (S4)")
    if case != store.project_case(root):
        for stray in store.stray_files(case):
            lines.append(f"extra file in the case root: {stray.name} → move it into a folder by kind (L4)")
    return lines


RULES_TOPICS = "el help model · files · order · limits"


def _rules_pointer(root: Path) -> str:
    """Where the rules can be read FROM HERE. The help topics always answer; the spec file only where
    it exists (the elephant-cli clone) — `case new` ships no RULES.md into a project, and a pointer printed
    on every entry must resolve (feedback 2026-09-03: root case, `.cases/` empty, pointer dead)."""
    spec = root / "RULES.md"
    return f"{_shown_path(spec)} · {RULES_TOPICS}" if spec.is_file() else RULES_TOPICS  # from where el ran (a subfolder too)


def _entry_head(case: Path, root: Path, readme_body: str, todo: grammar.Todo, journal: grammar.Journal,
                issues: List[str], aside: Sequence[str] = ()) -> List[str]:
    """What to do now — the thread, the counts, Order and the hint: the head of the entry, and of a bare `el readme`
    (the polygon, 2026-10-07: fresh sessions came in through `el readme`, saw the README alone and missed the line that
    told them they were the second hand). Read-only."""
    out = Outcome()
    thread = _thread_line(case, todo, readme_body, issues, journal) if not todo.errors else None
    if thread:
        out.say(thread, "")  # what is subordinate to what — the goal, the phase, the item and why, the next step (F24)
    if todo.errors:  # silence is not «nothing due»: what could not be counted says so (feedback 2026-09-22)
        out.say(f"dates · unblocked · evidence NOT counted — TODO.md is not parsable ({len(todo.errors)} error(s)) → el check", "")
    dates = _dates_line(todo, readme_body) if not todo.errors else None
    if dates:
        out.say(dates, "")  # what the tool can count: due today, this week, overdue, the deadline
    unblocked = _unblocked_line(case, todo) if not todo.errors else None
    if unblocked:
        out.say(unblocked, "")  # candidates by the dependency graph (F19) — the owner's `next:` stays the direction
    evidence = _evidence_line(todo) if not todo.errors else None
    if evidence:
        out.say(evidence, "")  # what the done items stand on (F20): file · ref · run · owner — counted, never nagged
    acceptance = (_acceptance_line(todo, readme_body, journal if not journal.errors else None,
                                   changed=len({(p.n, it.m) for p, it, *_ in _changed_proofs(case, todo) if it.accepted}))
                  if not todo.errors else None)
    if acceptance:
        out.say(acceptance, "")  # done by one hand, accepted by another (F23) — counted; the gaps are Order lines
    facts_line = _facts_line(case, todo, None) if not todo.errors else None
    if facts_line:
        out.say(facts_line, *_facts_shown(case, todo, journal if not journal.errors else None), "")  # the facts themselves
    howto = _howto_line(case)
    if howto:
        out.say(howto, "")
    known = knowledge_line(root)
    if known:
        out.say(known, "")  # what the project already knows, before the plan (the polygon, 2026-10-08)  # what the project already knows how to do — before the task, not only when stuck
    # what to do now comes first, the case on disk after it (the polygon, 2026-10-07; the owner's word: «turn it over»):
    # fresh agents read the entry as `el | head -60`, and Order and the hint, last, were never seen — 21K chars on a
    # 63-file case. The hint stood last because a model weighs the last line most; a line it never reads weighs nothing.
    if issues:  # the entry is a dose: the first lines and the count; every line is one command away (live long case,
        shown = issues[:ORDER_SHOWN]  # 2026-11-05: 23 251 lines, 8.6 MB, the item in work buried under them)
        more = ([f"- … +{len(issues) - ORDER_SHOWN} more → el order (every line)"] if len(issues) > ORDER_SHOWN else [])
        out.say(f"## Order — {len(issues)} thing(s) to put back", *(f"- {ln}" for ln in shown), *more, *aside, "")
    else:
        out.say("## Order", "- ✓ everything in place: files carry summaries, Links follow the files, State is current", *aside, "")
    if not todo.errors:  # one hint, derived from the case, right under Order: the two say what to do now
        before = len(out.lines)
        hints.attach(out, "entry", case=case, todo=todo, journal=journal if not journal.errors else None,
                     phase_file_exists=lambda p: _phase_file(case, p.n, p.name).exists(),
                     repeats=order.links_repeating_cards(root, readme_body))
        if len(out.lines) > before:
            out.say("")
    return out.lines


def _other_open_cases(root: Path, case: Path) -> List[str]:
    """The open cases besides the one in hand, a tree as its top: a nested case is reached through its parent, which
    names it on its own line (the live migration of 2026-10-07: a map and forty-one children were listed as forty-two
    equal names, and the map, where three items waited for a second hand, drowned among its own children)."""
    every = store.all_cases(root)
    known = set(every)
    open_cases = [c for c in every if store.is_open(c)]
    is_open = set(open_cases)

    def top(c: Path) -> Path:  # the highest open case above c — a closed parent does not hide its open children; in root
        t, p = c, store.parent_case(c, root)  # mode the project case is the parent of the top-level ones (Codex, 2026-10-07)
        while p is not None and p in known and p != c:
            if p in is_open:
                t = p
            p = store.parent_case(p, root)
        return t
    nested: Dict[Path, int] = {}
    for c in open_cases:
        if c != case and top(c) != c:
            nested[top(c)] = nested.get(top(c), 0) + 1
    out = []
    for c in open_cases:
        if c == case or top(c) != c:
            continue
        k = nested.get(c, 0)
        out.append(c.name + (" (from before el)" if store.legacy_files(c) else "")
                   + (f" (+{k} open nested — el case list)" if k else ""))
    return out


ORDER_SHOWN = 12  # Order lines the entry prints; `el order` prints them all


def entry(root: Path, case: Path) -> Outcome:
    out = Outcome()
    names = store.chain(case, root)
    legacy_here = store.legacy_files(case)
    if legacy_here:  # a case el cannot read yet: named, not poured onto the screen (a live project, 2026-09-25: 27 KB)
        return _legacy_entry(root, case, names, legacy_here)
    out.say(f"el · case in hand: {' › '.join(names)}" if store.is_open(case)
            else f"el · closed case: {' › '.join(names)} — the hand holds open cases only", "")
    if store.HAND_NOTE:  # a fresh session landed where another session wrote lately (feedback 2026-10-10, 2026-10-29)
        out.say(f"note: {store.HAND_NOTE}", "")
        store.HAND_NOTE = ""
    refreshed = onboarding.refresh(_project_root(case))  # the block in CLAUDE.md / AGENTS.md follows the one el ships
    if refreshed:
        out.say(*refreshed, "")
    others = _other_open_cases(root, case)
    if others:
        out.say("other open cases: " + " · ".join(others) + " — switch: `el case use <name>`", "")
    with order.one_scan():  # one walk of the case's folders for the Links and for Order (L12)
        readme_body = _refresh_readme(case, out, look=True)
        todo_body, _ = stamp.split(store.read(case, "TODO.md"))
        todo = _unfold(case, grammar.parse_todo(todo_body))
        # phase lines follow their files (F18); a bare `waits:` name el wrote before 1.31.0 becomes a link (F6)
        if not todo.errors and (_derive_todo(case, todo) or BARE_WAITS_RE.search(todo_body)):
            try:
                fresh = render_todo(todo, _two_hands(readme_body), _is_project(case))
                out.absorb(store.write(case, "TODO.md", fresh))
                todo_body = fresh
                out.say("TODO refreshed: open phase lines follow their phase files (goal · path), nested cases are links")
            except StoreError as e:
                if not getattr(e, "denied", False):
                    out.warn(f"TODO not refreshed — {e}")
        if store.READ_ONLY:  # a look where nothing may be written: the case is shown, and what was not refreshed is said
            out.say(_read_only_note("the thread and Order below are drawn now, the files below are as last written"), "")
        journal = grammar.parse_journal(store.read(case, "JOURNAL.md"))
        aside: List[str] = []  # the files from before the work in flight: counted, not checked here (P15)
        issues = _order_lines(case, root, readme_body, journal, scoped=True, held_back=aside)  # a debt below is a step of the thread
    out.lines += _entry_head(case, root, readme_body, todo, journal, issues, aside)
    out.say(ENTRY_BODY_MARK)
    # the files below are shown as they are stored: a link in them reads from the case's folder, as in any markdown file —
    # el says where that folder is from here instead of rewriting what the files hold (the second hand, 2026-11-06)
    out.say(f"(the files of {_shown_path(case)}/ as stored — a link in them reads from that folder)", "")
    head = list(out.lines)
    foot = [f"how to work: el help start · what goes where: el help where · rules: {_rules_pointer(root)} · full check: el check"]
    body = _entry_body(case, readme_body, todo, todo_body, journal)
    if len("\n".join(head + body + foot)) > MAX_SCREEN:
        # a long case: what el draws of the past — the Links catalog, the closed phases — goes by count, so the open work
        # and the journal reach the screen (a Codex long case, 2026-11-06: 3 764 README lines, nearly all Links, filled the
        # body; the TODO and the journal headlines were cut off every time)
        body = _entry_body(case, readme_body, todo, todo_body, journal, dose=True)
    if len("\n".join(head + body + foot)) > MAX_SCREEN:
        # the head — the thread, the counts, Order, the hint — is what the entry is FOR: cut the body, keep head and footer
        room = max(MAX_SCREEN - len("\n".join(head + foot)) - 120, 0)
        body = [Stored("\n".join(body)[:room]), "", f"[body truncated at {room} chars — README.md, TODO.md and JOURNAL.md are "
                                                     f"on disk in {_shown_path(case)}/]", ""]
    out.lines = head + body + foot
    return out


CLOSED_SHOWN = 3  # closed phases a dosed entry still names — the newest; the rest by count


def _shown_path(path: Path) -> str:
    """A path as the agent's shell reaches it from where it ran el (a door printed with a bare `README.md` failed from the
    project root — a Codex acceptance, 2026-11-06)."""
    try:
        return os.path.relpath(path, os.getcwd())
    except ValueError:  # another drive (Windows): the absolute path
        return str(path)


def _entry_body(case: Path, readme_body: str, todo: grammar.Todo, todo_body: str, journal: grammar.Journal,
                dose: bool = False) -> List[str]:
    """The case on disk under the entry's head: README, TODO as the entry shows it, the parked line, journal headlines.
    `dose`: the past el draws goes by count — the Links catalog (README.md keeps it whole) and the closed phases but the
    newest (TODO.md lists each); the open and paused phases with their items stay whole."""
    lines: List[str] = []
    readme_text = _dose_links(readme_body, _shown_path(case / "README.md")) if dose else readme_body
    lines += [*_stored(readme_text.rstrip("\n")), ""]
    if not todo.errors:
        todo_path = _shown_path(case / "TODO.md")  # every path of the body as the agent's shell reaches it (the second
        shown, collapsed = render_todo_entry(todo, _two_hands(readme_body), _is_project(case),  # hand, 2026-11-06:
                                             closed_shown=CLOSED_SHOWN if dose else None,  # `cat TODO.md` → exit 1)
                                             todo_path=todo_path, phases_path=_shown_path(case / "phases") + "/")
        lines += _stored(shown.rstrip("\n"))
        if collapsed:
            lines.append(f"({collapsed} done item(s) collapsed here — result and proofs: {todo_path} · one item in full: "
                         f"el todo show N.M)")
        lines.append("")
    else:
        lines += [*_stored(todo_body.rstrip("\n")), ""]
    parked = _parked_line(case, todo, journal if not journal.errors else None) if not todo.errors else None
    if parked:
        lines += [parked, ""]  # knowledge parked under a planned phase has a moment of return — counted until then (F22)
    if journal.entries:
        lines += [*_stored(*_journal_headlines(journal, ENTRY_LIMIT, _shown_path(case / "JOURNAL.md"))), ""]
    return lines


def _dose_links(readme_body: str, readme_path: str = "README.md") -> str:
    """README with its `## Links` catalog as one counted line — the README on disk keeps every line. `readme_path`: the
    README as the agent's shell reaches it — from the project root, where it runs el."""
    lines = readme_body.split("\n")
    try:
        at = lines.index("## Links")
    except ValueError:
        return readme_body
    end = next((i for i in range(at + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    catalog = [ln for ln in lines[at + 1:end] if ln.strip()]
    if not catalog:
        return readme_body
    docs = sum(1 for ln in catalog if order.links(ln))
    folders = sum(1 for ln in catalog if order.folder_line(ln))  # top-level folder lines, as Order reads them
    where = shlex.quote(readme_path)
    note = (f"- ({len(catalog)} line(s) of the files' map — {docs} linked document(s), {folders} folder(s) — "
            f"not shown here: {readme_path} keeps them whole · find one: grep -n 'word' {where})")
    return "\n".join(lines[:at + 1] + [note, ""] + lines[end:])


def _legacy_entry(root: Path, case: Path, names: List[str], legacy: List[tuple]) -> Outcome:
    """The entry when the case in hand is from before el (a live project, 2026-09-25: the case touched last was one el
    cannot read, and the entry poured its raw README and TODO — 27 KB — while Order said «migrate»). The files stay on
    disk as they are; the screen says what the case is, the one way in (`el migrate`), and el's own open cases."""
    out = Outcome()
    out.say(f"el · case in hand: {' › '.join(names)} — from before el: el reads it only after migration", "")
    out.say(f"legacy file(s) outside Elephant's grammar, never stamped: {', '.join(n for n, _ in legacy)} → {store.MIGRATE_HINT}")
    readme = store.file_path(case, "README.md")
    title = ""
    if readme.exists():
        first = next((ln for ln in readme.read_text(encoding="utf-8", errors="replace").split("\n") if ln.strip()), "")
        title = first.lstrip("# ").strip()
    count = len(store.case_files(case, skip=()))
    out.say(f"  what it is: «{order._short(title or case.name, 80)}» · {count} file(s) in the folder — not shown, they stay as they are", "")
    others = [(c, order.child_status(c)) for c in store.all_cases(root) if c != case and store.is_open(c)]
    live = [(c, st) for c, st in others if st[0] == "open"]
    if live:
        out.say("el's open cases — switch: el case use <name>",
                *(f"  {c.name} — {order.case_desc(st)}" for c, st in live[:6]), "")
    pre = [c for c, st in others if st[0] == "legacy"]
    if pre:
        out.say(f"other cases from before el, open: {', '.join(c.name for c in pre[:6])} — el --case <name> migrate", "")
    out.say(f"how to work: el help migrate · el help start · every case here: el case list")
    return out


def _closed_phase_items(case: Path, p: grammar.Phase) -> List[grammar.Item]:
    """The items of a closed phase, read back from its file (`## Items at close`) with their pockets."""
    pf = _phase_file(case, p.n, p.name)
    if not pf.exists():
        return []
    items: List[grammar.Item] = []
    inline: Dict[int, Tuple[str, bool]] = {}  # an item's title as written, and whether it read as a proof
    node: Optional[grammar.Item] = None  # the item or sub-item whose lines are being read
    section = ""
    for ln in pf.read_text(encoding="utf-8").split("\n"):
        if ln.startswith("## "):
            section = ln[3:].strip()
            continue
        if section not in ("Items at close", "Items at cancel"):
            continue
        m = re.fullmatch(rf"- {p.n}\.(\d+) ([✓✗]) (.*)", ln)
        if m:
            text, kind, proof = grammar.split_evidence(m.group(3))  # an item closed before 1.10.0 keeps its proof inline
            text, _, after = _split_suffixes(grammar.TALLY_RE.sub("", text))
            items.append(grammar.Item(p.n, int(m.group(1)), m.group(2) == "✓", text, 0, after=after,
                                      evidence=[(kind, proof)] if kind else []))
            inline[id(items[-1])] = (m.group(3), bool(kind))
            node = items[-1]
            continue
        ms = re.fullmatch(rf"  - {p.n}\.(\d+)\.(\d+) ([✓✗]) (.*)", ln)  # F25: a sub-item under the item above
        if ms and items and int(ms.group(1)) == items[-1].m:
            text, reason = ms.group(4), ""
            if grammar.CANCELLED_SUFFIX in text:
                text, reason = text.rsplit(grammar.CANCELLED_SUFFIX, 1)
            text, _, after = _split_suffixes(text)
            node = grammar.Item(p.n, items[-1].m, ms.group(3) == "✓", text, 0, after=after)
            node.k, node.cancelled, node.cancel_reason = int(ms.group(2)), bool(reason), reason.strip()
            items[-1].subs.append(node)
            continue
        pocket = re.fullmatch(r"(  |    )- (why|note|expect|result|fact|done|accepted): (.+)", ln)
        if pocket and items:
            target = items[-1] if len(pocket.group(1)) == 2 else (node or items[-1])  # a sub-item's pockets: two spaces deeper
            node = target
            name = {"note": "notes", "done": "done_by"}.get(pocket.group(2), pocket.group(2))
            setattr(target, name, target.notes + [pocket.group(3)] if name == "notes" else pocket.group(3))
            continue
        ev = re.fullmatch(r"(\s+)- (file|ref|run|owner)(?:: (.+))?", ln)
        if ev and items:
            target = node if node is not items[-1] and len(ev.group(1)) >= 6 else items[-1]
            if target is items[-1] and inline.get(id(target), ("", False))[1]:  # proof lines below: the title is words, not
                raw = inline.pop(id(target))[0]                                # a proof (Codex acceptance, round 21: «Smoke
                target.evidence = []                                          # check — run: printf ok» counted twice)
                target.text, _, target.after = _split_suffixes(grammar.TALLY_RE.sub("", raw))
            target.evidence.append((ev.group(2), (ev.group(3) or "").strip()))
    return items


def facts(case: Path, journal: Optional[grammar.Journal] = None) -> Outcome:
    """`el facts` — the fact chain of the case, rendered, never typed (the owner's word, 2026-09-17: a search tree
    where the branches that worked became facts, the branches that did not stayed as dead ends, and the next agent
    starts from proved facts, as in physics). Made of `fact:` lines only: ✓ established (done) · · expected (open)
    · ? under question (rests on an item open again) · ✗ dead branch (cancelled, from the journal). Results without
    a fact are work, not knowledge: counted, not listed."""
    out = Outcome()
    todo = _todo(case, out)
    journal = journal or _journal(case, out)
    by_ref: Dict[str, grammar.Item] = {}
    per_phase: List[Tuple[grammar.Phase, List[grammar.Item]]] = []
    for p in sorted(todo.phases, key=lambda x: x.n):
        its = grammar.flat(_closed_phase_items(case, p) if p.done else list(p.items))  # F25: sub-items carry facts too
        per_phase.append((p, its))
        for it in its:
            by_ref[f"{it.ref}"] = it
    dead = []
    for e in journal.entries:
        for ev in e.events:
            m = re.match(r"^снято ((?:\d+\.\d+(?:\.\d+)? «[^»]*»(?:, )?)+) — (.+)$", ev.text)
            if ev.type == "DECISION" and m:
                for ref, text in re.findall(r"(\d+\.\d+(?:\.\d+)?) «([^»]*)»", m.group(1)):
                    if ref not in by_ref:  # a sub-item cancelled and reopened is alive again — its fact line speaks for it
                        dead.append((ref, text, m.group(2), e.date))
    established = [it for its in (i for _, i in per_phase) for it in its if it.done and it.fact]
    pending = [it for its in (i for _, i in per_phase) for it in its if not it.done and it.fact]
    def shaky(it):
        return [r for r in it.after if r in by_ref and not by_ref[r].done]
    changed = {f"{it.ref}" for p, it, *_ in _changed_proofs(case, todo)}  # L8: done against another version
    question = [it for it in established if shaky(it) or f"{it.ref}" in changed]
    work_only = sum(1 for its in (i for _, i in per_phase) for it in its if it.done and not it.fact)
    out.say(f"facts — {case.name} · {len(established) - len(question)} established · {len(question)} under question · "
            f"{len(pending)} expected · {len(dead)} dead branch(es) · {work_only} done item(s) without a fact (work, not knowledge)")
    docs = _knowledge_docs(store.find_root())
    if docs:  # what the project knows by document — every case's, not this one's alone
        out.say(f"knowledge documents of the project ({len(docs)}) — read before you plan:")
        for k, name, f, summary in docs:
            out.say(f"  {name} ({k.name})" + (f" — {summary}" if summary else "") + f" — cat {_sh_path(_from_here(f))}")
    for p, its in per_phase:
        rows = [it for it in its if it.fact]
        dead_here = [d for d in dead if d[0].startswith(f"{p.n}.")]
        if not rows and not dead_here:
            continue
        out.say(Stored(f"phase {p.n} {p.name}" + (" (closed)" if p.done else "")))
        for it in sorted(rows, key=lambda x: (x.m, x.k)):
            ref = f"{it.ref}"
            sh = shaky(it) if it.done else []
            moved = it.done and ref in changed
            mark = "?" if sh or moved else ("✓" if it.done else "·")
            tail = (f"   ← rests on {', '.join(sh)}, open again" if sh else
                    "" if moved else (f"   ← after: {', '.join(it.after)}" if it.after else ""))
            out.say(Stored(f"  {mark} {ref} {it.fact}{tail}"))  # the fact as stored; el's door on its own line, carried
            if moved and not sh:
                out.say(f"        ← its proof changed since done: el todo show {ref}")
            for k, pr in it.evidence:
                out.say(Stored(f"        {k}: {pr}".rstrip()))
            if not it.done and it.expect:
                out.say(Stored(f"        expect: {it.expect}"))
        for ref, text, why, date in sorted(dead_here):
            out.say(Stored(f"  ✗ {ref} {text}   ← снято {date}: {why}"))
    if not any(ln.startswith(("phase ", "knowledge documents")) for ln in out.lines[1:]):
        out.say("  no fact lines yet — a done item that established something: el todo fact N.M \"what is now known\"; "
                "what it is for: el help facts")
    return out


def _howto_line(case: Path) -> Optional[str]:
    """The recipes of the project by name — what it already knows how to do (the owner's word, 2026-09-27: «how-to is how
    to do things, so you know what you can do»). Rendered, like Links from `summary:`: the block teaches the habit, only el
    can list this project's recipes. Measured the same day: 30 PROBLEM events in live projects, not one recipe; the entry
    never named `.howto/`, so a recipe was met only by a grep after the wall. Nothing is said while there are none."""
    folder = _project_root(case) / ".howto"
    names = sorted(p.stem for p in folder.glob("*.md")) if folder.is_dir() else []
    if not names:
        return None
    return (f"howto: {len(names)} recipe(s) — what this project already knows how to do: {' · '.join(names)} — "
            f"taking a task, open its recipe; stuck: grep -ril \"<words>\" .howto/")


# ---- knowledge documents (the polygon and the owner's word, 2026-10-08) ------------------------------------------------
# Agents keep what they found in a document — a table of closed paths with a source on every row (155 rows in one run,
# 33 of 41 digests of a live migration) — never one fact per item (0 facts in 371 done; asked 7 times, answered 0). The
# owner: «why not record links to these documents?». Measured the same day: the next agent, planning in a NEW case while
# the knowledge lay in a sibling case, never opened it (0 of 2) and proposed two closed paths again in each plan; with a
# line on the entry naming the document — opened at its third call (2 of 2), closed paths kept out. Printing the content
# on entry added nothing to the line. So: a link line in Context, the entry of every case of the project names it.
KNOWLEDGE_LINE_RE = re.compile(r"^- knowledge:\s*(.*)$")
KNOWLEDGE_SHOWN = 3  # documents named on the entry; `el facts` lists every one


def _knowledge_docs(root: Path) -> List[Tuple[Path, str, Path, str]]:
    """(case, name, file, summary) for every `- knowledge: [name](path)` line in the Context of any case of the project —
    open or closed: knowledge outlives the case that found it. A link that does not resolve is the README's own refusal
    (F16), never named here."""
    found: List[Tuple[Path, str, Path, str]] = []
    try:
        cases = store.all_cases(root)
    except StoreError:
        return found
    for c in cases:
        try:
            body = stamp.split(store.read(c, "README.md"))[0]
        except (StoreError, OSError, ValueError):  # UnicodeDecodeError too: a legacy README never breaks the entry (Codex, 2026-10-08)
            continue
        parsed = grammar.parse_readme(body)
        if parsed.errors:
            continue
        for ln in parsed.sections.get("Context", []):
            m = KNOWLEDGE_LINE_RE.match(ln)
            if not m:
                continue
            links = [x for x in order.links(m.group(1)) if x.name]  # one quoted in code is an example (Codex, 76.3 r15)
            for k, link in enumerate(links):
                home = store.file_path(c, "README.md").parent
                name, t = _plain_name(m.group(1)[slice(*link.name)]), order.link_parts(link.target, home)  # the one reader: `<…>`, a title, a cited
                if t is None:  # line and an anchor are no part of the path; `Research #2.md` on disk is (Codex, 76.3 r13)
                    continue
                f = (home / t.path).resolve()
                if not f.is_file():
                    continue
                # the case's words about the document come first — how to trust it lives there (2026-10-08: the owner's
                # caveat «a pointer, not a substitute for the sources» sat on the line, and the entry showed the file's own
                # summary instead); the file's summary when the line says nothing of it
                end = links[k + 1].whole[0] if k + 1 < len(links) else len(m.group(1))
                words = m.group(1)[link.whole[1]:end].strip().lstrip("—–-:·").strip()
                found.append((c, name, f, words or _doc_summary(f)))
    return found


def _doc_summary(f: Path) -> str:
    return (order.read_summary(f) or "") if f.suffix.lower() == ".md" else ""  # the canonical scan, as Links reads it


def _sh_path(p: str) -> str:
    """A path the agent runs as printed: bare when the shell keeps it whole, quoted otherwise (Codex, 2026-10-08:
    `cat docs/q&a.md` ran `cat docs/q` in the background)."""
    return p if re.fullmatch(r"[\w./@%+,:=-]+", p) else _sh(p)


def _from_here(f: Path) -> str:
    try:
        return Path(os.path.relpath(f, Path.cwd())).as_posix()
    except ValueError:
        return str(f)


def knowledge_line(root: Path) -> Optional[str]:
    """`knowledge: …` — what this project already knows, by document, with the command that reads it: on the entry of
    every case and at `case new`, the moment a task starts."""
    docs = _knowledge_docs(root)
    if not docs:
        return None
    shown = docs[:KNOWLEDGE_SHOWN]
    parts = " · ".join(f"{name} ({c.name})" + (f": {summary}" if summary else "") for c, name, _, summary in shown)
    more = f" · +{len(docs) - len(shown)} more — el facts" if len(docs) > len(shown) else ""
    return (f"knowledge: {len(docs)} document(s) of what this project already knows — {parts}{more} — before you plan or "
            f"propose a step, read it: cat {' '.join(_sh_path(_from_here(f)) for _, _, f, _ in shown)}")


def _knowledge_offer(case: Path) -> Optional[str]:
    """At a phase close — the exit of a piece of work (the owner's word, 2026-10-07: «at the output facts should be
    written»): when the case keeps documents and names none as knowledge, one line with the door and its documents. el
    does not judge which document is knowledge; it names the door and the candidates, once per close."""
    try:
        body = stamp.split(store.read(case, "README.md"))[0]
    except StoreError:
        return None
    parsed = grammar.parse_readme(body)
    if parsed.errors or any(KNOWLEDGE_LINE_RE.match(ln) for ln in parsed.sections.get("Context", [])):
        return None
    listed = {k[1].split("/")[0] for k in (order._classify(ln.lstrip(), case) for ln in parsed.sections.get("Links", []))
              if k[0] == "folder"}  # root mode reads only the folders README lists, as Links does (Codex, 2026-10-08)
    docs = [d for f in order.content_folders(case, _is_project(case), listed) for d in f.all_docs() if d.summary]
    if not docs:
        return None
    docs.sort(key=lambda d: -d.path.stat().st_size)
    names = " · ".join(d.rel for d in docs[:3]) + (f" +{len(docs) - 3}" if len(docs) > 3 else "")
    return (f"knowledge: does a document of this case hold what the project now knows — paths closed, things measured, "
            f"each with its source? name it, and the entry of every case shows it: el readme add context \"knowledge: "
            f"[name](path) — what it holds\" — this case's documents: {names} · none is: go on — el help facts")


def _facts_line(case: Path, todo: grammar.Todo, journal: Optional[grammar.Journal]) -> Optional[str]:
    """`facts: 5 established · 1 under question · 2 expected — el facts` on entry, when the case has any."""
    by_ref = {f"{it.ref}": it for it in _all_items(todo)}
    est = [it for it in _all_items(todo) if it.done and it.fact]
    changed = {f"{it.ref}" for p, it, *_ in _changed_proofs(case, todo)}
    q = [it for it in est if any(r in by_ref and not by_ref[r].done for r in it.after) or f"{it.ref}" in changed]
    pend = [it for it in _all_items(todo) if not it.done and it.fact]
    if not est and not pend:
        # zero facts is said, not hidden, once work is done (feedback 2026-09-22: 25 done, 0 facts, the line silent)
        done = [it for p in todo.phases if not p.done for it in p.items if it.done]
        if len(done) < 3:
            return None
        # the difference is said where the zero is (a live report, 2026-10-02: «a detailed result reads as the fact
        # already» — the line said «work, not yet knowledge» and left the two words to be told apart in the help)
        return (f"facts: 0 established over {len(done)} done items — a result says what the work did, a fact what is now "
                "true that the next step stands on (not every item has one): el todo fact N.M '…' · el help facts")
    return (f"facts: {len(est) - len(q)} established" + (f" · {len(q)} under question" if q else "")
            + (f" · {len(pend)} expected" if pend else "") + " — el facts")


FACTS_SHOWN = 8  # the newest facts on the entry; the whole chain is `el facts`


def _facts_shown(case: Path, todo: grammar.Todo, journal: Optional[grammar.Journal] = None) -> List[str]:
    """The facts themselves on the entry, the newest first (the owner's word, 2026-10-07: «with a million of context,
    3–6 thousand on entry is nothing — what matters is that it reads all of it»): the next agent stands on what is
    known before its first command, instead of a count it would have to open. A fact under question says so."""
    by_ref = {f"{it.ref}": it for it in _all_items(todo)}
    changed = {f"{it.ref}" for p, it, *_ in _changed_proofs(case, todo)}
    est = [it for it in _all_items(todo) if it.done and it.fact]
    if journal is not None:  # newest by the journal — the RESULT that last named the item — not by TODO position (Codex)
        events = [ev for ev in journal.newest_first() if ev.type == "RESULT"]
        age = {f"{it.ref}": next((k for k, ev in enumerate(events) if _result_names(ev.text, f"{it.ref}")), len(events))
               for it in est}
        est = sorted(est, key=lambda it: age[f"{it.ref}"], reverse=True)  # oldest first, as the TODO order was
    lines = []
    for it in reversed(est[-FACTS_SHOWN:]):
        q = any(r in by_ref and not by_ref[r].done for r in it.after) or f"{it.ref}" in changed
        lines.append(f"  ? {it.ref} «{it.fact}»  (under question: el facts)" if q else Stored(f"  ✓ {it.ref} {it.fact}"))
    if len(est) > FACTS_SHOWN:
        lines.append(f"  … {len(est) - FACTS_SHOWN} more — el facts")
    return lines


def order_cmd(root: Path, case: Path, adopt: bool = False) -> Outcome:
    """What is out of order in the case in hand, with the command that fixes each line (P12).
    `--adopt`: move the descriptions the agent wrote in README Links into the files as `summary:`
    lines (F14) — the one mechanical fix el can do on the lower layer."""
    out = Outcome()
    if adopt:
        body = _readme_text(case, out)
        parsed = grammar.parse_readme(body)
        if parsed.errors:
            raise StoreError("README.md is not parsable — run `el check`", 3)
        _, fallback = order.render_links(case, _is_project(case), parsed.sections.get("Links", []))
        running, closed = _versioned_proofs(case)  # history: the bytes a closed phase was accepted on are not rewritten
        fresh = _fresh_proofs(case)  # L8: a summary line el writes into a document is not the author's change
        changed = order.adopt(case, {rel: d for rel, d in fallback.items() if (case / rel).resolve() not in closed})
        _carry_versions(fresh, out)
        said = [f"summary written into {rel} (from its Links description)" for rel in changed]
        bare = order.without_summary(case, _is_project(case), parsed.sections.get("Links", []))
        kept = [rel for rel in bare if (case / rel).resolve() in closed]
        unnamed = [rel for rel in bare if rel not in kept and (case / rel).resolve() in running
                   and order.links_door(case, rel) is None]  # Order leaves it aside too: no door that breaks the record
        left = [rel for rel in bare if rel not in kept and rel not in unnamed]

        def few(rels: List[str]) -> str:
            return ", ".join(rels[:4]) + (f" … +{len(rels) - 4}" if len(rels) > 4 else "")
        # what it skipped and why — «nothing to adopt» over a file Order still named read as a broken door (feedback
        # 2026-11-07); adopt writes only what Links describes, and never into a closed phase's proof
        if kept:
            said.append(f"left as {'it is' if len(kept) == 1 else 'they are'}: {few(kept)} — "
                        f"{'a proof of a closed phase' if len(kept) == 1 else 'proofs of closed phases'} with "
                        f"{'its' if len(kept) == 1 else 'their'} version: a summary written now would change the bytes "
                        f"{'its' if len(kept) == 1 else 'their'} acceptance stood on — history, not asked again")
        if unnamed:
            said.append(f"left as {'it is' if len(unnamed) == 1 else 'they are'}: {few(unnamed)} — "
                        f"{'a proof' if len(unnamed) == 1 else 'proofs'} of done items whose name no Links line el takes "
                        f"can carry: a summary written by hand would change the version an acceptance stands on")
        if left:
            said.append(f"README Links has no description for the {len(left)} file(s) still without `summary:` — "
                        f"{few(left)} — the order below names the door for each")
        if not said:
            said.append("every file carries its own summary")
        if not changed:
            said[0] = "nothing to adopt: " + said[0]
        out.say(*said)
    readme_body = _refresh_readme(case, out, look=not adopt)  # `--adopt` is a write: a denial refuses it whole (r7)
    if store.READ_ONLY:
        out.say(_read_only_note("the order below is drawn now from the files as they are"))
    journal = grammar.parse_journal(store.read(case, "JOURNAL.md"))
    issues = _order_lines(case, root, readme_body, journal, full=True)  # asked for: every file named (the entry counts)
    if issues:
        out.say(f"order — {len(issues)} thing(s) to put back{_refused_note()}:", *(f"- {ln}" for ln in issues))
    else:
        out.say(f"order: ✓ everything in place{_refused_note()}")
    return out


def _refused_note() -> str:
    """The lines an agent reads to verify its work say what of it never landed (the live migration of 2026-10-07: el
    refused 31 commands of one session — a README, twenty-four ticks on closed phases — every one sent to /dev/null by a
    helper script; the agent closed with `el check --all | tail -1` → «violations: 0 · warnings: 0» and reported the
    migration done and clean). The work the agent believes it did is not there; the count rides on the line it reads,
    not on a line below it. It says the count alone (Codex, 2026-10-07)."""
    n = len(store.session_walls())
    return f" · refused this session: {n} command(s) — el feedback --wall lists them" if n else ""


def migrate_cmd(case: Path, apply: bool = False) -> Outcome:
    """Legacy case → canonical files (P13). Dry run by default; `--apply` archives and writes."""
    out = Outcome()
    date, time = _now()
    plan = migrate.analyse(case, (date, time))
    if plan.empty:
        out.say(f"nothing to migrate: {case.name} — the three files are in Elephant's grammar and stamped (or absent)")
        return out
    out.say(*migrate.report(plan, dry=not apply))
    if not apply:
        return out
    for line in migrate.apply(plan):
        out.say(line)
    rel = plan.archive.relative_to(case)
    out.lines += log(case, "PHASE", f"дело перенесено из legacy формата → {rel}/ ({', '.join(sorted(plan.legacy))} byte-for-byte); "
                     f"журнал не конвертирован — перенеси нужное: el log; State переписать: el readme set next", "p0").lines
    if "README.md" not in plan.legacy:  # README kept: it still gets the pointer to the archive
        out.lines += readme_add(case, "links", f"{migrate.ARCHIVE_DIR}/ — файлы дела до миграции {date}, byte-for-byte: "
                                f"{', '.join(sorted(plan.legacy))}").lines
    _sync_progress(case, _todo(case, out), out)
    out.say("migrated — now: el (Order shows what to rewrite) · el readme set next \"…\" · el check")
    return out


def _grouped_warnings(findings) -> List[str]:
    """File warnings for `check`, one line per rule and message shape: «F2 · pointer line over 150 — lines 14, 15,
    18 (3 lines)» instead of three lines that differ only in numbers. `warnings: N` counts lines the reader can act on."""
    groups: Dict[Tuple[str, str], List[int]] = {}
    messages: Dict[Tuple[str, str], List[str]] = {}
    singles: List[str] = []
    for f in findings:
        if f.line == 0:
            singles.append(str(f))
            continue
        key = (f.rule, re.sub(r"\d+", "N", f.message))
        groups.setdefault(key, []).append(f.line)
        messages.setdefault(key, []).append(f.message)
    out = list(singles)
    for key, lines in groups.items():
        # a number shared by every line stays (the limit, 150); only the numbers that differ become N — found 2026-09-25:
        # «pointer line is N visible chars, over N» hid the limit, and a single line lost its own numbers
        parts = [re.split(r"(\d+)", m) for m in messages[key]]
        shape = "".join(bit if i % 2 == 0 or len({pp[i] for pp in parts}) == 1 else "N" for i, bit in enumerate(parts[0]))
        if len(lines) == 1:
            out.append(f"{key[0]} · line {lines[0]} · {shape}")
        else:
            shown = ", ".join(str(n) for n in lines[:6]) + (f" … +{len(lines) - 6}" if len(lines) > 6 else "")
            out.append(f"{key[0]} · {shape} — lines {shown} ({len(lines)} lines)")
    return out


CHECK_FOUND = ("the case breaks a rule, each violation on its line — check refuses nothing: what the commands before it "
               "wrote stands")


CASE_COMMANDS = ("todo", "phase", "log", "readme", "done", "check", "order", "facts", "mv", "relink", "spawn", "status",
                 "migrate", "case cancel", "case reopen")
CARRY_RE = re.compile(r"(?<![\w/.-])el (?=(?:" + "|".join(re.escape(c) for c in CASE_COMMANDS) + r")\b(?!:))")  # not `el done:` — a label


# a quoted stretch is someone's words (2026-10-12: «el todo …» in an item's text came back as «el --case x todo …»); an
# apostrophe inside a word (item's) opens nothing
QUOTED_RE = re.compile(r"""((?<!\w)'(?:[^'\n]|'\\'')*'(?!\w)|(?<!\w)"[^"\n]*"(?!\w))""")


def _quoted_parts(line: str) -> List[str]:
    """[words of el, someone's words, words of el, …]: a «…» stretch is read by its depth — «» inside the words, at any depth,
    stay inside (Codex, rounds 3–5 of the acceptance of 1.76.0: a pattern took one level, the words took two); '…' and "…"
    by QUOTED_RE where they open. An unbalanced « is a character, as before."""
    out, buf, i = [], "", 0  # one pass, left to right: whichever quote opens first holds what is inside it (Codex, round 6:
    while i < len(line):     # «» read before "" cut `"check «x» then el order"` apart)
        if line[i] == "«":
            depth, j = 0, i
            while j < len(line):
                depth += {"«": 1, "»": -1}.get(line[j], 0)
                if depth == 0:
                    break
                j += 1
            if j < len(line):
                out += [buf, line[i:j + 1]]
                buf, i = "", j + 1
                continue
        elif line[i] in "'\"":
            m = QUOTED_RE.match(line, i)
            if m:
                out += [buf, m.group(0)]
                buf, i = "", m.end()
                continue
        buf += line[i]
        i += 1
    out.append(buf)
    return out


def case_words(case: Path) -> List[str]:
    """The agent's own words in the case that hold «el <command>» — every field it wrote, whole: an item's text, why,
    notes, expectation, result, fact, proofs, hold reason and check, cancel reason; a phase's name, goal and notes; its own
    README lines. Not el's drawn lines (README draws doors like `el todo resume 1.1`): a door el composed must keep its
    `--case` (Codex, round 10 of the acceptance of 1.76.0: a match on el's drawn text left a hint without it, and it
    resumed an item of another case). Longest first."""
    words: List[str] = []
    try:
        todo = _unfold(case, grammar.parse_todo(store.read(case, "TODO.md")))
        for p in todo.phases:
            words += [p.name, p.summary, *p.notes]
            for it in grammar.flat(p.items):
                words += [it.text, it.why, *it.notes, it.expect, it.result, it.fact, it.hold_reason, it.hold_check,
                          it.cancel_reason, *(pr for _, pr in it.evidence)]
        for it in todo.later:
            words += [it.text, it.why, *it.notes, it.expect, it.fact]
    except (StoreError, OSError, AttributeError):
        pass
    try:
        parsed = grammar.parse_readme(stamp.split(store.read(case, "README.md"))[0])
        for name in ("Context", "Path", "Decisions", "Problems", "State"):
            for ln in parsed.sections.get(name, []):
                if not ln.startswith("- ") or ln == DECISIONS_DRAWN_HEAD:
                    if name == "Context" and ln.strip() and not ln.startswith(" "):
                        words.append(ln.strip())  # the goal paragraph — the owner's words, as written
                    continue
                key = ln[2:].split(":", 1)[0].strip().lower()
                if name == "State" and (key in STATE_OWNED or ln.startswith(f"- {OWNER_WAITS}")):
                    continue  # el's own State lines
                words.append(ln[2:].split(": ", 1)[1] if name == "State" and ": " in ln else ln[2:])
    except (StoreError, OSError, AttributeError):
        pass
    found = {w for w in words if w and CARRY_RE.search(w)}
    return sorted(found, key=len, reverse=True)


COMMAND_END_RE = re.compile(r";|,| · | — | → |\)")  # where a command el prints ends and its words resume


def _stands_alone(line: str, a: int, b: int) -> bool:
    """A stretch [a, b) is a whole phrase of the line: no word runs into it from before, and what follows is not more of the
    same command (` 1.1`, ` --by`, ` <kind>`, ` 'x'`) — so a field that is only the head of a door el composed does not
    hold the door (Codex, round 11: a note `el todo resume` held `el todo resume 1.1`)."""
    word = lambda ch: ch.isalnum() or ch in "-_/."
    if a > 0 and word(line[a - 1]):
        return False
    if b < len(line) and (word(line[b]) or (line[b] == " " and b + 1 < len(line) and (word(line[b + 1]) or line[b + 1] in "<'\"["))):
        return False
    return True


def carry_case(line: str, name: str, stored: Optional[List[str]] = None, is_command=None) -> str:
    """`el <command>` in el's own words → `el --case <name> <command>`. Someone's words stay: a quoted stretch, and a field
    the agent wrote (`stored` — `case_words`, minus fields that are themselves an el command) that stands in the line whole
    and alone: «el order works» of a fact is the agent's; a door el composed is carried even when a note quotes it or its
    head. Spans are found on the whole line, before quotes cut it (Codex, round 11: a goal `el order says 'yes'`)."""
    word = name if re.fullmatch(r"[\w.@+/-]+", name) else shlex.quote(name)
    opt = f"--case={word}" if name.startswith("-") else f"--case {word}"
    quoted, fields, at = [], [], 0
    for k, part in enumerate(_quoted_parts(line)):
        if k % 2:
            quoted.append((at, at + len(part)))
        at += len(part)
    for w in stored or []:
        i = line.find(w)
        while i >= 0:
            if _stands_alone(line, i, i + len(w)):
                fields.append((i, i + len(w)))
            i = line.find(w, i + 1)

    def held(start: int) -> bool:
        if any(a <= start < b for a, b in quoted):
            return True
        # inside a field of the agent's, unless what runs from here to the field's end is a command el can run: a note
        # that copies el's own hint («it came → el todo resume 1.1») must not take the case off the door (Codex, round 12)
        return any(a <= start < b and not runnable(start, b) for a, b in fields)

    def runnable(start: int, end: int) -> bool:  # any stretch from this «el» to a punctuation boundary is a command
        if not is_command:  # (Codex, round 13: a note copied a hint of two commands joined by «;»)
            return False
        ends = [m.start() for m in COMMAND_END_RE.finditer(line, start, end)] + [end]
        return any(is_command(line[start:e].strip()) for e in ends)
    out, last = [], 0
    for m in CARRY_RE.finditer(line):
        if held(m.start()):
            continue  # someone's words, as the case holds them
        out += [line[last:m.start()], f"el {opt} "]
        last = m.end()
    return "".join(out) + line[last:]


def check(root: Path, only: Optional[Path] = None, everything: bool = False) -> Outcome:
    """The case in hand (`only`, with its nested cases) against the rules; `only` None = every case
    here. Feedback 2026-09-09: a workspace with legacy cases from past months made the bare `check`
    a 1 MB dump and exit 3 while the case in hand was clean — a gate the agent could not pass. Now
    the bare command means the case in hand, like every other command; `--all` is the workspace,
    and a legacy file there is one line with its recovery, not its every grammar error."""
    out = Outcome()
    cases = store.all_cases(root)  # the project case first in root mode (feedback 2026-09-01 #1)
    rejected = store.scan(root)[1]
    if only is not None:
        cases = [c for c in cases if c == only or only in c.parents]
    for path, reason in rejected:
        out.warn(f"not a case, ignored: {path.relative_to(root)} — {reason}")
    for ln in order.people_lines(root):  # once per workspace, not once per case
        out.warn(f"people · {ln}")
    errors = 0
    marks = []  # where each case's lines begin: a command about case B carries B's name (a report, 2026-10-30)
    for case in cases:
        marks.append((case, len(out.lines), len(out.warnings)))
        legacy = dict(store.legacy_files(case))  # name → why: never stamped, outside the grammar
        for name, parse in (("README.md", grammar.parse_readme), ("TODO.md", grammar.parse_todo), ("JOURNAL.md", grammar.parse_journal)):
            p = store.file_path(case, name)
            if not p.exists():
                out.say(f"x {case.name}/{name}: missing (L3)")
                errors += 1
                continue
            text = p.read_text(encoding="utf-8")
            r = parse(text)
            if name in legacy:  # one line, with the one recovery — its errors are not a to-do list, migrate is
                out.say(f"x {case.name}/{name}: legacy — {legacy[name]}, not listed → el --case {case.name} migrate")
                errors += 1
                continue
            for f in r.errors:
                out.say(f"x {case.name}/{name}: {f}")
                errors += 1
            for line in _grouped_warnings(r.warnings):  # one line per rule, not one per old line (2026-09-17)
                out.warn(f"{case.name}/{name}: {line}")
            if r.stamp_state in ("mismatch", "not-last"):
                out.warn(f"{case.name}/{name}: stamp {r.stamp_state} — written bypassing Elephant (S4)")
        for pf in sorted((case / "phases").glob("*.md")) if (case / "phases").exists() else []:
            r = grammar.parse_phase_file(pf.read_text(encoding="utf-8"))
            for f in r.errors:
                out.say(f"x {case.name}/phases/{pf.name}: {f}")
                errors += 1
        try:  # the running phase is the write door: a tick without a kind there is F20 broken, not history (2026-09-17)
            for ref, it in _untyped_running(case, store.todo_of(case)):
                out.say(f"x {case.name}/TODO.md: F20 · {ref} is done without a kind of evidence in the running phase → "
                        f"el todo done {ref} <kind> attaches it — words kept, no journal event (the running phase holds the current form; "
                        f"closed phases stay as they are)")
                errors += 1
            by_file: Dict[tuple, list] = {}  # L8: done against other bytes — one line per changed file, every item on it
            olds: Dict[tuple, list] = {}
            for p_, it, path, was, now in _changed_proofs(case, store.todo_of(case)):  # (a report, 2026-11-04: two items
                by_file.setdefault((p_.n, path, now), []).append(it)  # on one file came as two lines, one never seen) — by
                olds.setdefault((p_.n, path, now), []).append(was)  # phase and version now: done takes one phase a call
            for (pn_, path, now), items in by_file.items():
                was = "/#".join(dict.fromkeys(olds[(pn_, path, now)]))
                ref = ", ".join(it.ref for it in items)
                if len(items) == 1:
                    out.say(f"x {case.name}/TODO.md: F20 · {ref} proof {path} changed since done (#{was} → now #{now}) → "
                            f"{_changed_moves(ref, path, case, was)}")
                else:
                    out.say(f"x {case.name}/TODO.md: F20 · {path} changed since done (#{was} → now #{now}) — the proof of "
                            f"{len(items)} items: {ref} → this version is their proof: "
                            f"{_same_words(items, path, case, '') or f'el todo done {ref} ' + _file_arg(path, case) + ' …'} "
                            f"(acceptance starts over) · kept a copy of the version done against {COPY_INSIDE}? el todo done {ref} "
                            f"file:<the copy> moves the proofs there, the acceptances stay · or el todo reopen N.M \"why\" "
                            f"for each")
                errors += len(items)
            for ref, line in _not_a_file_lines(case, store.todo_of(case)):  # a folder where the proof was: no dead link says it
                out.say(f"x {case.name}/TODO.md: F20 · {line}")
                errors += 1
        except StoreError:
            pass
        for rec in store.recover_files(case):
            out.warn(f"{case.name}: pending {rec.name}")
        readme_text_ = store.read(case, "README.md") if store.file_path(case, "README.md").exists() else ""
        for folder in sorted(case.iterdir()):
            if (not folder.is_dir() or folder.name.startswith(".") or folder.name == "phases"
                    or folder.name in order.PARKED_DIRS  # parking asks for no Links line (Codex, acceptance of 1.89.0)
                    or store.is_case_dir(folder) or case == store.project_case(root)):
                continue
            if f"{folder.name}/" not in readme_text_:
                n_files = "a link to a folder" if folder.is_symlink() else f"{len(store.case_files(folder, skip=()))} file(s)"
                out.warn(f"{case.name}: folder {folder.name}/ ({n_files}) has no line in README Links — "
                         f"for the owner it does not exist (L5); add: el readme add links \"{folder.name}/ — …\"")
        if case != store.project_case(root):
            for stray in store.stray_files(case):
                out.say(f"x {case.name}: L4 · extra file in the case root: {stray.name} — only README/TODO/JOURNAL live "
                        f"there; move it into a folder by kind (docs/ research/ logs/ scripts/ …)")
                errors += 1
        # order of the lower layer (F14, F15, S5): shown, never refused — Elephant does not write those files;
        # a closed case is an archive — `el order` still answers there when asked, check stays quiet
        if store.is_open(case) and store.file_path(case, "README.md").exists() and store.file_path(case, "JOURNAL.md").exists():
            rb, _ = stamp.split(readme_text_)
            jr = grammar.parse_journal(store.read(case, "JOURNAL.md"))
            links = grammar.parse_readme(rb).sections.get("Links", [])
            dead: list = []
            running, closed = _versioned_proofs(case)
            for ln in order.report(case, _is_project(case), rb, jr if not jr.errors else None, links, link_violations=dead,
                                   frozen=running | closed, history=closed):
                out.warn(f"{case.name}: order · {ln}")
            # a dead link in the files el holds is a violation, not a warning: the owner clicks and
            # nothing opens, and `violations: 0` is what gets read (feedback 2026-09-03)
            for f, t in dead:
                out.say(f"x {case.name}/{f}: F16 · broken link → {t} — fix the link, or move files with `el mv old new` (links follow)")
                errors += 1
    # checks.log is gone (a report, 2026-10-30: 13 MB, 79 000 lines, read by no code and no one): what check finds is
    # its output, what must be acted on is Order and State, the history of the files is git's
    if len(cases) > 1:  # `el --case A check --all` printed `el --case A readme add links …` for case B — a command that
        ends = marks[1:] + [(None, len(out.lines), len(out.warnings))]  # writes into the wrong case
        for (case, line0, warn0), (_, line1, warn1) in zip(marks, ends):
            arg = store.case_arg(case, root)
            out.lines[line0:line1] = [carry_case(ln, arg) for ln in out.lines[line0:line1]]
            out.warnings[warn0:warn1] = [carry_case(w, arg) for w in out.warnings[warn0:warn1]]
    if not cases:
        out.say("cases: 0 — NOTHING WAS CHECKED (no cases found here); a zero here is not a green light")
    else:
        scope = "all" if only is None else f"in hand: {only.name}" + ("" if everything else " · every case: el check --all")
        out.say(f"cases: {len(cases)} ({scope}) · violations: {errors} · warnings: {len(out.warnings)}{_refused_note()} "
                "— structure and form, not what the proofs prove (file: exists, a case file its version · run, ref, owner: as reported)")
    if errors:
        # check finds, it does not refuse: «nothing was written» under its exit 3 read, at the end of `done …; check`, as if
        # the done had not written (a live wall report, 2026-10-17)
        raise StoreError("\n".join(out.lines + [f"warning: {w}" for w in out.warnings]), 3, meaning=CHECK_FOUND)
    return out
