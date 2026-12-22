"""Hints — the tool's fourth voice (the owner's word, 2026-09-16).

A refusal says «not like this, here is how»; Order says «out of place, here is the command»; a warning says
«written, but look». None of them says «fine — and here is how it gets excellent». A hint does. It is not a
tip of the day: it is DERIVED from the state of the case (an item without `why:`, a proof that is only the
owner's word, a planned phase nobody parked anything under), it names one command with the real number in
it, it points at the help topic where the craft lives, and it disappears once the agent acted on it. One per
output, the last line, on stdout. A reminder multiplied by a bad record gives a bad record more often (the
owner, 2026-09-01) — a hint is not a reminder, it is the tool noticing something in the case before the
agent did. `EL_HINTS=0` silences them for an owner who knows the tool.

Each rule was born from an observed agent behaviour (CLAUDE.md, «what agents ask for»); a hint nobody acts on
is measured in the live trial and removed."""
import os
import re
from pathlib import Path
from typing import List, Optional

from . import grammar


def enabled() -> bool:
    return os.environ.get("EL_HINTS", "1") != "0"


def attach(out, moment: str, **ctx) -> None:
    """Append the one hint for this moment as the last line of the command's output, if any applies."""
    if not enabled():
        return
    try:
        text = pick(moment, **ctx)
    except Exception:  # noqa: BLE001 — a hint is advice: its failure never refuses the write it follows (Codex, round
        return  # 11: an IPv6 URL in a slot raised inside the hint, and `todo expect` was rolled back)
    if text:
        out.say(f"hint: {text}")


def pick(moment: str, **ctx) -> Optional[str]:
    fn = {"todo_add": _todo_add, "todo_expect": _todo_expect, "todo_done": _todo_done, "log": _log, "phase_open": _phase_open,
          "phase_close": _phase_close, "case_new": _case_new, "entry": _entry}.get(moment)
    return fn(**ctx) if fn else None


# ---- in progress ----------------------------------------------------------------------------------
def _todo_add(item: grammar.Item, **_) -> Optional[str]:
    ref = f"{item.ref}"
    if not item.why:
        return f"the next session meets {ref} without you — say what it is for: el todo why {ref} \"…\" — el help todo"
    if not item.expect:
        return (f"what will prove {ref} done? write it before the work, not after: "
                f"el todo expect {ref} \"… [run: …] [file: …] [owner]\" — el help practice")
    return None


def _todo_expect(item: grammar.Item, phase: grammar.Phase, case: Optional[Path] = None, **_) -> Optional[str]:
    """Items are cut by what they leave behind (the owner's word, 2026-09-16): a placeholder that names the same
    artifact another item promised, or already left, says the two are one item — steps go to its notes."""
    said = {(k, _key(k, w, case=case)): w.strip() for k, w in grammar.expected_kinds(item.expect)
            if k in ("file", "ref") and _names_artifact(k, w, case)}  # compared by key, shown in the item's own words
    mine = set(said)
    if not mine:
        return None
    for other in phase.items:
        if other is item:
            continue
        theirs = {(k, _key(k, w, case=case)) for k, w in grammar.expected_kinds(other.expect)
                  if k in ("file", "ref") and _names_artifact(k, w, case)}  # its placeholder names nothing either (r22)
        theirs |= {(k, _key(k, _link_path(pr), quoted=False, case=case)) for k, pr in other.evidence if k in ("file", "ref")}
        shared = mine & theirs
        if shared:
            k, w = sorted(shared, key=repr)[0]  # keys of two types (words, the file system's tuple): ordered by repr
            w = said[(k, w)]
            ref, oref = f"{item.ref}", f"{other.ref}"
            return (f"[{k}: {w}] is also the artifact of {oref} — one artifact, one item: is {ref} a step of {oref}? "
                    f"then el todo note {oref} \"…\" and el todo cancel {ref} \"step of {oref}\"; or name what {ref} leaves of its own — el help practice")
    return None


# A slot names an artifact only when its words are a name: a path for a file (a `/` in it, or a file extension), one token
# for a ref (a URL, a ticket number). A description in words (`[file: the photo of the parcel]`) names a kind, not a thing,
# and a placeholder holds a place for a name not chosen yet — `[file: evidence/…]`, `<the photo>`, `shots/*.png`, a folder
# `evidence/`, a path segment `...` — so two items promising one say nothing of being one (a report, 2026-12-03: two
# receipts expected as `[file: evidence/…]`, done with a.pdf and b.pdf, were called «one artifact, one item»; Codex,
# acceptance of 71.7: `a...b.pdf` and a URL ending in `/` are real names, a description is no name).
# `…` or `<…>` standing alone or after a separator holds a place; written onto a word it is the name's (`report…`,
# `release<preview>`; rounds 17, 34); `<id@host>` is a Message-ID (round 26)
PLACEHOLDER_RE = re.compile(r"(?:^|[\s/_:#.-])…|(?:^|[\s/_:#-])<[^>@]*>")  # `report-….pdf` holds one (r35)  # `…` standing for a name — not inside one (`/…final`, r8–9)
FILE_PLACEHOLDER_RE = re.compile(r"[*?]|(?:^|/)\.\.\.(?:/|$)")  # a glob (`*`, `?`), a `...` segment: in a URL they are
# characters; a file that is there under such a name is asked first, so a real one still names itself (round 13)


def _unquote(words: str) -> str:
    """The words without one pair of backticks that wraps them whole — `` `a.md` `` is a.md, `REQ-100`` is not REQ-100
    (Codex, acceptance of 71.7, round 12: a stray backtick was taken off and two refs read as one)."""
    w = words.strip()
    return w[1:-1].strip() if len(w) > 1 and w.startswith("`") and w.endswith("`") else w


def _names_artifact(kind: str, words: str, case: Optional[Path] = None) -> bool:
    w = _unquote(words)
    if not w:
        return False
    if kind == "file" and case is not None:  # a file that is there names itself — `Makefile`, `.env`, `proof…final.pdf`
        from . import commands  # (Codex, acceptance of 71.7, rounds 5–6): asked of el's own reader of a file proof first
        if commands._evidence_file(case, w) is not None:
            return True
    if kind == "ref":
        w = words.strip()  # a ref's backticks are its own (round 15)
    uri = kind == "ref" and re.match(r"[A-Za-z][\w+.-]*:\S", w) is not None and not re.search(r"\s", w)
    if kind == "ref" and not uri:  # a ref is its words, spaces too: two `[ref: RFC 3986 §3.1]` are one (round 16)
        return not PLACEHOLDER_RE.search(w)
    if kind == "ref":  # a URI (`https://…`, `custom:/…`): a placeholder stands for a segment of its path — its query is
        # its own (Codex, rounds 10 and 18)
        from urllib.parse import unquote, urlsplit  # (Codex, round 10: `/…?download=1` holds a place, `?label=a/…/b` not)
        try:
            u = urlsplit(w)
            # each segment decoded on its own: `%2E%2E%2E` is a segment `...` (§2.3; round 22), `%2F` inside a segment
            # makes no new one (§2.2; round 23)
            u_path_raw = u.netloc + u.path  # `<…>` holds a place in the host too (`https://<host>/…`; round 37)
            path = "/".join(unquote(seg).replace("/", "%2F") for seg in u.path.split("/"))
            local = _local_file_uri_path(w)
            if local is not None and os.path.exists(local):
                return True  # a file that is there, here, names itself (rounds 21, 27–29)
        except ValueError:  # `http://[::1]/x`, a fullwidth slash: not a URL urllib reads — its query and fragment cut off
            path = u_path_raw = re.split(r"[?#]", w, 1)[0]  # by hand, the rest read as its path (rounds 11–12)
        host = re.sub(r":\d*$", "", re.split(r"[?#]", w, 1)[0].split("://", 1)[-1].split("/", 1)[0].rsplit("@", 1)[-1])
        if (host in ("…", "...") or re.search(r"<[^>@]*>", host)  # read by hand, port off — urllib refuses some;
                or re.search(r"(?:^|[_:#.-])…", host)):  # `<host>`, `…`/`...` (`...:8443`), `…` after a separator (37–39)
            return False
        segs = path.split("/")  # in a URI's path a whole `…`/`...` segment, or `…` after a separator inside one
        return (not re.search(r"\s", w) and not re.search(r"<[^>@]*>", u_path_raw)  # (`report-….pdf`; round 36) holds a
                and not any(seg in ("…", "...") or re.search(r"[_:#.-]…", seg) for seg in segs))  # place; `/…final` is a name
    if PLACEHOLDER_RE.search(w):
        return False
    if FILE_PLACEHOLDER_RE.search(w):
        return False
    return not w.endswith("/") and ("/" in w or bool(re.search(r".\.[^\s./]+$", w)))  # a path, or any extension


UNRESERVED = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")  # RFC 3986 §2.3


def _inode(path: str) -> Optional[tuple]:
    """The file system's own name for a file — device and inode — so that two spellings of one file (`Report.pdf` and
    `REPORT.PDF` where case is ignored, a hard link) compare as one (Codex, round 26); None when nothing is there. A
    tuple, so no words of a ref can spell it (round 27: a ref typed as `inode:16777:42` matched it)."""
    try:
        st = os.stat(path)
        return ("inode", st.st_dev, st.st_ino) if os.path.isfile(path) else None
    except (OSError, ValueError):
        return None


def _local_file_uri_path(words: str) -> Optional[str]:
    """The local path a `file:` URI names — absolute, of this machine (no host or `localhost`), every escape valid and
    UTF-8 — else None (Codex, rounds 27–29: another host, `%FF`, `file:report.pdf`, `%GG` each named a file here)."""
    from urllib.parse import unquote, urlsplit
    try:
        u = urlsplit(words.strip())
        if u.scheme.lower() != "file" or u.netloc.lower() not in ("", "localhost") or not u.path.startswith("/"):
            return None
        w0 = words.strip()  # the whole URI, its query and fragment too (round 31: `?bad value`)
        if (re.search(r"%(?![0-9A-Fa-f]{2})", w0) or re.search(r"[^A-Za-z0-9\-._~!$&'()*+,;=:@/%?#]", w0)
                or w0.count("#") > 1):  # a fragment carries no second `#` (§3.5; round 32)
            return None  # a bad escape, a space or another character a URI does not carry (RFC 3986 §3; rounds 30–31)
        return unquote(u.path, errors="strict")
    except (ValueError, UnicodeDecodeError):
        return None


def _key(kind: str, words: str, quoted: bool = True, case: Optional[Path] = None):
    """How two slots are compared: a file path without case (the file systems el runs on mostly ignore it), a ref as
    written — a URL's path is case-sensitive (Codex, acceptance of 71.7)."""
    if kind == "file" and case is not None:  # a file that is there is named by the file system
        from . import commands
        f = commands._evidence_file(case, _unquote(words) if quoted else words.strip())
        node = _inode(str(f)) if f is not None else None
        if node:
            return node
    if kind == "ref" and re.match(r"(?i)file:", words.strip()):  # a `file:` URI of a file that is there HERE, likewise
        local = _local_file_uri_path(words)
        node = _inode(local) if local is not None else None
        if node:
            return node
    if kind == "ref":  # as written — backticks too, a ref's words are its value (round 15) — but a URI's scheme and
        w = words.strip()  # host, which carry no case: `MAILTO:` is `mailto:` (Codex, rounds 13–15; RFC 3986 §3.1, §6.2.2)
        m = re.match(r"([A-Za-z][\w+.-]*:)(//[^/?#]*)?(.*)$", w, re.S)
        if re.fullmatch(r"[0-9A-Fa-f]{7,64}", w):  # a commit or content hash carries no case — `abffdfb` too (r25, r33)
            return w.lower()
        if m and not re.search(r"\s", w):  # any scheme carries no case (RFC 3986 §3.1; Codex, round 19: `CUSTOM:`), nor
            rest = re.sub(r"%[0-9A-Fa-f]{2}", lambda h: (chr(int(h.group(0)[1:], 16)) if chr(int(h.group(0)[1:], 16)) in
                          UNRESERVED else h.group(0).upper()), m.group(3))  # an unreserved one is itself (§6.2.2.2), hex
            scheme = m.group(1).lower()  # digits (§2.1; round 20: `%2f` is `%2F`)
            if scheme == "mailto:":  # each address's domain carries no case, its local part does (RFC 5321 §2.4) —
                addrs, q, query = rest.partition("?")  # in the addresses only, not the query (RFC 6068 §2; round 39)
                rest = ",".join((lambda a: (a.rpartition("@")[0] + "@" + a.rpartition("@")[2].lower()) if "@" in a else a)(a)
                                for a in addrs.split(",")) + q + query
            auth = m.group(2) or ""
            if auth:  # the host carries no case, the user before `@` does (§3.2.1–3.2.2; `ssh://ALICE@…`, round 38)
                user, at, hostport = auth[2:].rpartition("@")
                auth = "//" + user + at + hostport.lower()
            return scheme + auth + rest
        return w
    # a promise's words may wrap a path in backticks; a proof's path is the file's own name — `report.pdf` with its
    # backticks is another file (Codex, round 17)
    return (_unquote(words) if quoted else words.strip()).removeprefix("./").lower()


def _link_path(proof: str) -> str:
    import re
    from . import order
    m = re.fullmatch(rf"\[{grammar.LINK_NAME}\]\(({grammar.LINK_DEST})\)", grammar.split_fingerprint(proof)[0])
    d = order._dest(m.group(1)) if m else None
    return d[0] if d else (m.group(1) if m else proof)


def _todo_done(items: List[grammar.Item], proofs, **_) -> Optional[str]:
    kinds = {k for k, _ in proofs}
    if kinds == {"owner"}:
        ref = f"{items[0].ref}" if len(items) == 1 else "N.M"
        return (f"owner is the word that counts, and the hardest to check later — a file or a run behind it? "
                f"a second done adds it: el todo done {ref} file:… \"…\" — el help evidence")
    return None


def _log(typ: str, text: str = "", project: Optional[Path] = None, item: Optional[grammar.Item] = None, **_) -> Optional[str]:
    """A PROBLEM that names no recipe is the moment to write one — the same test the phase close asks by (P8). Until
    2026-09-27 three recipes in the project silenced it as «the habit is there»; measured that day on the tool's own
    project: five recipes, 48 PROBLEM events, one naming `.howto/` — the count was no sign of the habit.

    A RESULT that names no item of a running phase with open items is work beside the plan (feedback 2026-10-02: the
    journal and `next:` moved, TODO kept one coarse `[ ]` line, and the agent then logged the same result again with
    `done`): the three doors by which it reaches the tree, the item in hand numbered."""
    if typ == "RESULT":
        if item is None:
            return None
        ref = f"{item.ref}"
        return (f"this RESULT names no item — TODO, which answers «what is left», does not move: {ref} ended? el todo done {ref} <kind> "
                f"\"…\" writes the RESULT itself · a step of {ref} → el todo note {ref} \"…\" · a step with its own proof (a probe, "
                f"a path tried — a refuted one too) → el todo add {ref} \"…\", a sub-item {ref}.K, then done it — el help todo")
    if typ != "PROBLEM" or re.search(r"\.howto/[\w./-]+\.md", text):
        return None
    return ("will it bite again? write the recipe now, while you remember: .howto/<verb>.md, first line `when: <the error "
            "words>` — grep finds it next time; the phase close asks for it anyway — el help where")


# ---- opening and closing --------------------------------------------------------------------------
def _phase_open(rel: str, n: int = 0, promised=0, covered=0, near=(), gaps=(), **_) -> Optional[str]:
    """`promised`/`covered` count promises (a fork is one); `near` — single slots an item says in other words, with the
    command that joins them; `gaps` — the uncovered promises, each its sides already quoted for the shell (a fork has two
    or more) — structure, never split from rendered text (Codex, 2026-10-09: `[ref: a | b]` read as a fork)."""
    def branch(sides):  # one item per side of a fork; the one slot otherwise
        if len(sides) > 1:
            return (f"the fork {' | '.join(s.strip(chr(34) + chr(39)) for s in sides)}: name each branch as an item, "
                    + " · ".join(f'el todo add {n} "…" --expect {s}' for s in sides[:2])
                    + "; when one is proved, the other ends with its reason")
        return f'{sides[0].strip(chr(34) + chr(39))} has no item: el todo add {n} "…" --expect {sides[0]}'
    if near:  # the items are there, in other words (feedback 2026-10-08): the pair, and the one command that joins it
        return (f"the goal promises {promised} proof(s) and {covered} have an item in its words — "
                + "; ".join(near[:2]) + (f" (+{len(near) - 2} more: el order)" if len(near) > 2 else "")
                + (f"; {branch(gaps[0])}" if gaps else ""))
    if promised and gaps:  # the goal promises proofs no item works towards yet
        if len(gaps[0]) > 1:  # a fork: one item per branch, and the point where one is chosen (the owner's word, 2026-10-09)
            return (f"the goal promises {promised} proof(s) and {covered} have an item — {branch(gaps[0])} — el help phases")
        return (f"the goal promises {promised} proof(s) and {covered} have an item — name each criterion as an item "
                f"with the same slot: el todo add {n} \"…\" --expect {gaps[0][0]} — the beacon at the end; the steps to it come as you "
                f"find them, before it (--before {n}.K) — el help phases")
    if not promised:
        return (f"what must be true when phase {n} closes? promise it in the goal, one proof per criterion — "
                f"[run: …] [file: …] [owner] — and name each as an item; a baseline is not the goal — el help practice")
    return (f"{rel} is yours — dead ends, measurements, drafts go there; the Digest at close is rendered from what "
            f"you log as you go (PROBLEM · DECISION · RESULT) — el help phases")


def _phase_close(n: int, events, **_) -> Optional[str]:
    problems = sum(1 for ev in events if ev.type == "PROBLEM")
    decisions = sum(1 for ev in events if ev.type == "DECISION" and not ev.text.startswith(("reflect:", "align:")))
    if problems == 0 and decisions == 0:
        return (f"the Digest of phase {n} holds no PROBLEM and no DECISION — nothing bit, nothing was chosen? "
                f"next phase, log them as they happen — el help practice")
    return None


def _case_new(root: Optional[Path] = None, **_) -> Optional[str]:
    if root is not None:
        from . import store
        cards = store.people_cards(root)
        if cards:  # the more derived hint wins: this workspace already knows its people
            return (f"{len(cards)} people card(s) in .cases/people/ — link the ones this case deals with from Links "
                    f"or a note: [name](../people/<name>.md) — el help people")
    return ("phases you already see? name them now, decompose when you get there: "
            "el phase plan 2 \"Name\" --goal \"…\" — el help phases")


# ---- entry ------------------------------------------------------------------------------------------
def _entry(case: Path, todo: grammar.Todo, journal: Optional[grammar.Journal], phase_file_exists, repeats=(), **_) -> Optional[str]:
    """One hint per entry, chosen among the applicable ones by the number of journal events: every write moves
    the choice, so a long session sees them all — deterministic, no state file."""
    cands: List[str] = []
    for k, line, card in repeats:  # a person described again in Links while a card exists (L10)
        cands.append(f"Links line {k} repeats {card} — link the card instead: "
                     f"el readme edit links {k} \"[name](../{card}) — what this case needs from them\" — el help people")
        break
    open_items = [it for p in todo.phases if not p.done for it in p.items]
    done_items = [it for it in open_items if it.done]
    todo_items = [it for it in open_items if not it.done]
    for p in sorted(todo.phases, key=lambda x: x.n):
        if not p.done and not phase_file_exists(p) and not p.items and not p.notes:
            cands.append(f"an idea for phase {p.n} {p.name}? park it where it will be needed: "
                         f"el phase note {p.n} \"…\" · el todo add {p.n} \"…\" — it surfaces when the phase opens — el help phases")
            break
    if len(todo_items) >= 2 and not any(it.why or it.notes or it.expect for it in todo_items):
        cands.append("the next session reads TODO without you — items carry pockets: why · note · expect, written in the owner's words — el help todo")
    if len(todo_items) >= 2 and all(it.why for it in todo_items) and not any(it.expect for it in todo_items):
        cands.append("what will prove these items done? say it before the work: el todo expect N.M \"… [run: …] [file: …]\" — el help practice")
    if len(done_items) >= 2 and all(it.evidence and all(k == "owner" for k, _ in it.evidence) for it in done_items):
        if any((case / d).is_dir() for d in ("evidence", "docs", "testing", "logs")):
            cands.append("every proof so far is the owner's word — a file or a run stands behind some of them? "
                         "el todo done N.M file:… \"…\" adds it — el help evidence")
    untyped = [it for it in done_items if not it.evidence]
    if untyped:
        it = untyped[0]
        cands.append(f"{len(untyped)} older tick(s) carry no kind of evidence — attach one when you know it: "
                     f"el todo done {it.ref} file:… \"…\" — el help evidence")
    # events, not entries: the events of one minute share one entry header, and the choice must move with
    # every write — a long session then sees every applicable hint, without a state file
    events = sum(len(e.events) for e in journal.entries) if journal is not None else 0
    if not cands and events < 8:  # the generic onboarding hint only when nothing specific is there to fix
        cands.append("how strong agents lead a case, by moment — weak against strong, side by side: el help practice")
    if not cands:
        return None
    return cands[events % len(cands)]
