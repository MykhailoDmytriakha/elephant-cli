"""Command line for `el` (C1–C9): ten commands, text output, exit codes 0/1/2/3/4, no prompts."""
import argparse
import os
import re
import shlex
import sys
import traceback
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import __version__, commands, grammar, hints, knowledge, onboarding, store
from .store import StoreError

EXAMPLES = """examples
  el  ·  el status                   where the case in hand stands + next step (read this first)
  el log DECISION "chose X over Y because Z"
  el log DECISION "only one folder lands there" --corrects "64 folders"   a decision that turned out wrong: README shows the correction
  el log RESULT "the answer comes by Friday" --corrects "named no date"   a result or a problem that turned out wrong, the same way
  el log RESULT "p95 dropped 120 → 48 ms"  ·  el log RESULT 'what came out' 'root: …' 'fix: …'   a quoted phrase per line
  el log                               the journal's newest entries — a bare el log reads, as a bare el todo shows the plan
  el todo add 3 "write the parser"      el todo done 3.1 run:"python3 -m unittest → 12 OK" "parser passes"   done = KIND of evidence + what came out (→ RESULT)
  el todo done 2.4 file:evidence/receipt.pdf "fee paid" · el todo done 2.5 ref:R000123-000001 "request filed" · el todo done 2.6 owner "agreed with the clerk"
  el todo done 3.1-3.5 run:"make check → OK" "pre-flight verified" · el todo reopen 3.1-3.6 "drift" · el todo cancel 3.2, 3.4 "why"   a range or list: one journal line
  el todo done 2.1-2.4 file:think/log.md "the log after asker 5"   a proof file grew: its new version for every item on it, one RESULT
  el help evidence                      the four kinds — file · ref · run · owner — who can check each, what the tool checks
  el todo edit 3.1 "new text" · el todo move 3.7 3.2 (before 3.2; or `last`) · el todo drop 3.4   numbers never change
  el todo add 3 "send the material — due: 2026-09-09" · el todo due 3.2 2026-09-12 · el todo cancel 3.5 "no longer needed"
  el todo add 3 "text" --before 3.4         in place instead of the end (the number is for life, the position is not)
  el todo add 3 'pay $150 for the permit'   SINGLE quotes when the text has `$`: the shell eats $150 inside double quotes
  el todo add 6 "weld the first gas pipe" --why "no meter, no acceptance" --note "call the gas service before welding — they install the meter"
  el todo why 6.1 "…" · el todo note 6.1 "bring the permit: [permit](docs/gas-permit.pdf)" · el todo note 6.1 --edit 2 "…" · --drop 2   the item's pockets (F22)
  el todo note 4.3, 5.3, 6.3 "in SIT this step failed until the old PVC was removed — check PVC first"   one note under the same step of the next environments
  el todo done 2.3 file:evidence/receipt.pdf ref:4471-09 "paid, receipt in the folder"   several proofs: one `result:` line, one proof line each
  el todo expect 3.2 "chosen DB with its case [file: docs/db-choice.md] · load [run: k6 → p95] · budget [owner]"   the proof, promised before the work; done holds you to it
  el todo show 3.3                      the item's card: pockets, the proofs of the items it comes after (its inputs), what it feeds
  el todo show 3 · el phase show 3      one phase: its lines of TODO; a closed one with its file (items, Digest)
  el todo add 3 "grep the DEV trace" --expect "[run: trace shows the outbound call]" --fact "checkout calls the pricing API for the pair"   the expected fact
  el todo done 3.4 run:"grep 3 traces -> no outbound call" "trace read" --fact "in 3 DEV traces, no outbound pricing call"   the fact as it turned out, within what was seen
  el facts                              the fact chain: ✓ established · · expected · ? under question · ✗ dead branches — what the next agent builds on
  el readme add context "knowledge: [doors.md](docs/doors.md) — paths closed, each with its source"   a document of what is known: the entry of every case names it
  el todo add 3.2 "probe: the code drops late events" --fact "it drops them" · el todo cancel 3.2.3 "not needed"   a sub-item 3.2.1 under 3.2 (F25): the paths of a question, a cancelled one stays in sight; 3.2 ends when each has
  el phase plan 3 "Answer" --goal "why and how to re-enable [file: research/answer.md] [run: curl → 200]"   the phase's own promise; the Digest holds it to it
  el help practice                      how strong agents lead a case — weak against strong, by moment; every `hint:` points here
  el help people                        a card per person the cases deal with: .cases/people/<name>.md, `summary:` as line 2; cases link to it
  el phase note 6 "the permit runs out in March" · el log --phase 6 DECISION "lamps under the eaves — idea of 15.09"   parked for a planned phase; surfaces when it opens
  el readme add problems "open · Redis fails after the chart deploy · workaround: restart by hand · until: 2026-12-01 (chart 2.3)"   a crutch with a return date, counted on entry
  el todo move 3.6 4                    to another phase (joins its end under the next free number)
  el todo add 3 "ship it — after: 3.1, 3.2" · el todo after 3.4 "3.1, 3.2" · el todo after 3.4 none   dependencies (→ unblocked: on entry)
  el phase cancel 4 "the venue fell through" · el case cancel "merged into the other case"   the second honest end of a branch
  el --case old-map case reopen "the owner asked for a second round"   a closed case goes on: opened with a reason, then a phase
  el readme set due "2026-09-13 · decision meeting"   the case deadline — `el` counts the days on entry
  el mv docs/old.md docs/notes/new.md   move a file; every link to it is rewritten (README/TODO/JOURNAL and the documents)
  el relink docs/old.md docs/notes/new.md   the file already moved without el: the links follow now (journal included)
  el relink docs/old.md none            gone for good, or an example written as a link: the links become literal text
  el todo hold 3.2 "waiting for: ticket REQ-1, network team's queue" --check './check-port.sh' · el todo resume 3.2   the outside keeps it: [~], the thread names the wait and its check (el never runs it)
  el todo reopen 3.1 "the databases drifted — the result no longer holds"   a tick taken back: DECISION in the journal, the RESULT stays
  el sign "Opus 5.5"                     this session names its model once — done: and accepted: lines sign provider · tool · model · session
  export EL_SESSION=3f9a2c1d && el sign "Gemini 3.8 Flash"   a harness with no session id (VS Code Copilot): name the session first, in the terminal you keep
  el todo brief 2.3                     the prompt for a FRESH session that accepts or returns 2.3 — a new chat, Codex, a clean subagent (el help acceptance)
  el todo accept 2.3 --by codex --run "k6 → p95 810 ms" "opened k6.txt too" · el todo reopen 2.3 --by codex --run "k6 → p95 1400 ms" "cold"   the second hand re-runs each run: proof (F23)
  el todo add later "cache warm-up on deploy" · el todo move L3 5 · el todo move 4.7 later   the general list: not for this phase, formed at the boundary (F24)
  el phase open 5 --why "the pipeline blocks the migration" · el phase close 4 "…" --rest later · el phase agree 5 "only the cache"   order found late · a dead end · the owner's scope
  el phase open 7 "Lease" --goal "the lease signed [owner]" --why "the furniture arrives on 10.10"   a detour: the phase in flight pauses [~] and resumes by itself when 7 ends (F26)
  el readme set next "call the customer" · el readme set пауза "" (removes the line) · el readme add links "docs/contacts.md — кто есть кто"
  el phase open 3 "CLI core" --goal "single write door with tests"
  el phase plan 4 "Rollout" --goal "first users on the new build"   name the NEXT phase now, park items under it (todo add 4), open it later
  el log DECISION "reflect: …"  ·  el log DECISION "align: …"   (both before closing)
  el phase close 3 "parsers, stamp and commands work, 55 tests" --reflect "ask why before going" --align "phase 4 loses the 2024 items"   one command: the two DECISIONs and the close
  el phase close 4 "…"                 a planned phase out of turn whose every item ended closes from the plan; own clock next time: el spawn
  el phase close 3 "…" --reflect "…" --align "…" --howto .howto/restart-redis.md   a PROBLEM in the phase → its recipe (first line `when:`) or --howto "none: why"
  el phase close 3 "what it truly delivered"   a closed phase said again in other words: TODO line and phase file restated, the old words in a DECISION
  el readme add decisions "2026-09-05 · X over Y — why" · el readme drop decisions 2 · el readme drop state пауза
  el readme edit decisions 3 "2026-09-05 · X over Y — why"   line 3 in place, order kept (context · decisions · problems · links)
  el readme edit context goal "… [run: e2e → OK]"    the case goal line by name — its promise holds el done
  el readme touch                      State read and still true after new RESULTs: moves `as of` only (Order: State is behind)
  el readme --file README.md           validate and write a README (progress line kept in sync)
  el case new "connect database" --goal "app talks to the prod database"
  el case new --root "my app" --goal "…"   root mode: the project folder itself is the top case
  el case list                         open cases first (progress · next · due), closed as a count + latest few, pre-el cases as a count; --all names every one
  el case use connect-database         switch the hand (like `cf target` / `oc project`)
  el case rename "retirement — both of us" --by owner "да, переименуй"   the case outgrew its name: bare, it prints the question for the owner; his yes to it renames — links and hands follow the folder
  el spawn "db unreachable from server" --goal "server cannot reach the database, cause unknown"
  el done "database connected and validated"
  el done --by owner "принимаю"         a top case the agents made ready: the owner's word closes it (his words, quoted)
  el feedback "done refuses run: with spaces" --actual "exit 2: …" --expected "…" --onboarding "enough"   el is wrong or in the way? report it, never forge the record (el help feedback)
  el order                             what is out of order in the case in hand + the fix for each line
  el order --adopt                     move file descriptions from README Links into the files as `summary:`
  el migrate                           legacy case (files el never stamped): dry run — what maps where, nothing changes
  el migrate --apply                   archive the legacy files byte-for-byte, write canonical ones atomically
  el check                             the case in hand against the rules; violations → exit 3
  el check --all                       every case in the workspace (a legacy case = one line per file, not its error dump)
  el doctor                            read-only diagnostics, changes nothing
  el --case connect-database check     check one case only
  el onboarding                        the Elephant block in the file your agent reads (CLAUDE.md · AGENTS.md): where it is — refreshed; nowhere — el finds the place; --show prints it
  el help philosophy                   why Elephant exists, the four holes every report is weighed against, the principles of every fix
  el help model                        how it all fits: nodes, rendered lines, edges, two ends, what is refused vs shown
  el help <topic>                      topics are listed at the bottom of this help
options: --case <name or suffix> (or EL_CASE) picks the case; exit codes 0 ok · 1 error · 2 usage · 3 rule violation · 4 precondition
"""


HELP_TOPIC = {"log": "journal", "todo": "todo", "phase": "phases", "readme": "readme", "case": "cases", "spawn": "cases", "facts": "facts",
              "done": "cases", "feedback": "feedback", "migrate": "migrate", "mv": "order", "relink": "order",
              "order": "order", "check": "errors", "doctor": "errors", "status": "start", "sign": "acceptance"}
# The form of every other command carries its meaning in its placeholders (N.M, TYPE, old new); feedback's
# three free texts do not — the agent must know what is valuable to the reader before writing a word, so
# a wrong call prints the whole dose, not one example line.
INLINE_DOSE = {"feedback"}


def _cmd_of(prog: str) -> Optional[str]:
    parts = prog.split()
    return parts[1] if len(parts) > 1 else None


def examples_for(cmd: str) -> list:
    """The lines of `el --help` examples that show `el <cmd>` (C2: examples first, the library's usage line never)."""
    rx = re.compile(rf"(^|\s)el {re.escape(cmd)}(\s|$)")
    return [line.strip() for line in EXAMPLES.splitlines() if rx.search(line.strip()) and line.startswith("  ")]


def usage_error(prog: str, message: str) -> str:
    """What a wrong call prints (the owner's word, 2026-09-15): what is missing, then the command's examples or —
    for feedback — its whole dose. One voice for every command; argparse's bare `usage:` line is never shown."""
    cmd = _cmd_of(prog)
    lines = [f"{prog}: {message}"]
    if cmd in INLINE_DOSE:
        lines += [f"  {ln}" if ln else "" for ln in knowledge.TOPICS[cmd].splitlines()]
    elif cmd:
        shown = examples_for(cmd)
        action = _called_action(cmd)
        if action:  # the action called, when it has examples of its own (a wall report, 2026-11-29: `phase close --result`
            lead = [ln for ln in shown if ln.startswith(f"el {cmd} {action} ")]  # answered with twelve lines of every
            own = [ln for ln in shown if re.search(rf"(^|\s)el {re.escape(cmd)} {re.escape(action)}(\s|$)", ln)]
            shown = lead or own or shown  # phase action; a line led by another action is that action's (Codex)
        if shown:
            lines.append("  examples:")
            lines += [f"    {ln}" for ln in shown]
    else:
        lines.append("  the bare `el` prints where the case stands; a day with el: el help start")
    return "\n".join(lines)


def usage_recovery(prog: str) -> str:
    cmd = _cmd_of(prog)
    topic = HELP_TOPIC.get(cmd) if cmd else None
    return f"el help {topic} · el {cmd} -h" if topic else "el --help · el help start"


def _command_usage(parser: argparse.ArgumentParser, name: str) -> Optional[str]:
    """`el help mv` — a command with no dose of its own name answers with its usage and the dose it lives in (feedback
    2026-10-02: `el --help` lists mv, `el help mv` was «no topic» with a recovery back to the topic list, while
    `el mv -h` had the answer). A knowledge dose wins over a usage; a name that is neither stays an error."""
    subs = next((a for a in parser._actions if isinstance(a, argparse._SubParsersAction)), None)
    cmd = subs.choices.get(name.strip().lower()) if subs is not None else None
    if cmd is None:
        return None
    topic = HELP_TOPIC.get(name.strip().lower())
    return (cmd.format_help().rstrip("\n") + f"\n\n`{name}` is a command, not a knowledge dose — above is its usage (el {name} -h)"
            + (f"; the dose it lives in: el help {topic}" if topic else "") + f"; every dose: el help <{knowledge.topic_list()}>")


def _commands(parser: argparse.ArgumentParser) -> Dict[str, argparse.ArgumentParser]:
    subs = next((a for a in parser._actions if isinstance(a, argparse._SubParsersAction)), None)
    return dict(subs.choices) if subs is not None else {}


def _action_usage(parser: argparse.ArgumentParser, name: str, only: Optional[str] = None) -> Optional[str]:
    """`el help cancel` — an action of a command (`el todo cancel`, `el phase cancel`) answers with where it lives, its
    example lines from `el --help` and the dose (the maintainer's own wall report, 2026-10-12: «no topic `cancel`» and a
    grep through `el help todo` by hand — `el help mv` answered a command, an action was a dead end). None: not an action."""
    word = name.strip().lower()
    subs = next((a for a in parser._actions if isinstance(a, argparse._SubParsersAction)), None)
    if subs is None or not word:
        return None
    homes = [cmd for cmd, sp in subs.choices.items()
             if any(a.dest == "action" and a.choices and word in a.choices for a in sp._actions)]
    if not homes:
        return None
    elsewhere = bool(only) and only not in homes  # `el help todo plan`: plan is phase's — said, not shown as todo's (Codex)
    homes = [only] if only in homes else homes  # `el help todo done`: the action of the command named
    shown = []
    for c in homes:
        rx = re.compile(rf"(^|\s)el {re.escape(c)} {re.escape(word)}(\s|$)")
        shown += [f"  {ln.strip()}" for ln in EXAMPLES.splitlines() if ln.startswith("  ") and rx.search(ln.strip())]
    lines = [(f"`{word}` is not an action of el {only} — it is " if elsewhere else f"`{word}` is an action, not a knowledge dose — ")
             + " · ".join(f"el {c} {word}" for c in homes) + ":"]
    lines += list(dict.fromkeys(shown))  # one example line may show two homes
    doses = list(dict.fromkeys(f"el help {HELP_TOPIC[c]}" for c in homes if c in HELP_TOPIC))
    lines.append((f"the dose{'s' if len(doses) > 1 else ''} it lives in: {' · '.join(doses)}; " if doses else "")
                 + f"the whole form: {' · '.join(f'el {c} -h' for c in homes)}")
    return "\n".join(lines)


def _also_names(parser: argparse.ArgumentParser, name: str) -> Optional[str]:
    """The last line under a dose whose word also names a command or an action that lives in another dose (Codex, 2026-10-12:
    `el help note` showed the todo dose and never named `el phase note`; `el help done` showed evidence, not `el done`)."""
    word = name.strip().lower()
    shown = next((c for c in (word, knowledge.ALIASES.get(word), word.rstrip("s"), word + "s") if c and c in knowledge.TOPICS), None)
    subs = next((a for a in parser._actions if isinstance(a, argparse._SubParsersAction)), None)
    if subs is None or not word:
        return None
    homes = [(f"el {word}", word)] if word in subs.choices else []
    homes += [(f"el {c} {word}", c) for c, sp in subs.choices.items()
              if any(a.dest == "action" and a.choices and word in a.choices for a in sp._actions)]
    other = [(h, HELP_TOPIC.get(c)) for h, c in homes if HELP_TOPIC.get(c) != shown]
    if not other:
        return None
    doses = list(dict.fromkeys(f"el help {t}" for _, t in other if t))
    return f"`{word}` also names " + " · ".join(h for h, _ in other) + (f" — {' · '.join(doses)}" if doses else "")


CALLED: List[str] = []  # the words of the call being parsed: a usage refusal shows the examples of the action called


def _called_action(cmd: str) -> Optional[str]:
    """The word after `cmd` in the call being parsed, when it is a word (not a flag) — the action a usage refusal names."""
    # the word right after the command, never past a flag: which later word is a flag's value is argparse's to know
    # (Codex, round 4: `phase --result open close` read `open`; the lesson of 2026-10-12 — name, do not guess)
    at = next((i for i, w in enumerate(CALLED) if w == cmd and not (i and CALLED[i - 1] in ("--case",))), None)
    nxt = CALLED[at + 1] if at is not None and at + 1 < len(CALLED) else None
    return nxt if nxt and not nxt.startswith("-") else None


class Parser(argparse.ArgumentParser):
    """argparse with el's voice. A wrong call is a StoreError (exit 2, C4/C5) — what is missing, the
    examples, the recovery — never the library's bare `usage:` line: for the agent who typed `el feedback`
    to learn the form, that line was the moment of need and it answered with nothing (2026-09-15)."""

    def parse_args(self, args=None, namespace=None):
        self._argv = list(args) if args is not None else sys.argv[1:]
        return super().parse_args(args, namespace)

    def parse_known_args(self, args=None, namespace=None):  # what run() calls: the words are kept for the doors too
        self._argv = list(args) if args is not None else sys.argv[1:]
        if self.prog == "el":
            CALLED[:] = self._argv
        return super().parse_known_args(args, namespace)

    def error(self, message: str):
        prog = self.prog
        unknown = re.match(r"argument cmd: invalid choice: '([^']*)'", message) if prog == "el" else None
        door = _unknown_command_door(self, unknown.group(1)) if unknown else None
        if door:  # the word names what the agent meant: the door to it, last — not the start of the day (a live wall
            # report, 2026-10-21: `el next` twice, `el goal` twice, `el list`, `el phaseclose -h` in one Codex session)
            line, recovery = door
            argv = getattr(self, "_argv", [])
            at = _command_position(argv)
            if (at is not None and argv[at] == unknown.group(1) and " · " not in recovery and recovery.startswith("el ")
                    and "…" not in recovery):
                # the words typed after it go with the door (a wall report, 2026-10-31: `el brief 242.1` → «recovery: el
                # todo brief», the item gone), and the case the call named — run as printed, it acts on that case
                head, rest = argv[:at], argv[at + 1:]
                case = next((head[i + 1] for i, w in enumerate(head[:-1]) if w == "--case"), None) or next(
                    (w.split("=", 1)[1] for w in head if w.startswith("--case=")), None)
                if case:
                    recovery = commands.carry_case(recovery, case)
                if rest:
                    recovery = recovery + " " + " ".join(shlex.quote(w) for w in rest)
            raise StoreError(f"{prog}: {message}\n  {line}", 2, recovery=recovery)
        if prog == "el" and message.startswith("unrecognized arguments"):
            # extras are caught by the top parser, which knows no command — name the one that was called (the live map,
            # 2026-10-08: `el done … --reflect x --align x` answered with the generic start, not with what done takes)
            subs = next((a for a in self._actions if isinstance(a, argparse._SubParsersAction)), None)
            argv = getattr(self, "_argv", [])
            words = [w for i, w in enumerate(argv) if not w.startswith("-") and not (i and argv[i - 1] == "--case")]
            cmd = next((w for w in words if subs is not None and w in subs.choices), None)
            if cmd:
                prog = f"el {cmd}"
        raise StoreError(usage_error(prog, message), 2, recovery=usage_recovery(prog))


# words agents type as a command of their own, each with the door to what they meant — el's commands in the agent's word
HABIT_DOORS = {
    "next": ("`next` is a line of State, not a command — where the case stands and what is next: the bare el (its thread "
             "ends in next:) · set it: el readme set next \"…\"", "el · el readme set next \"…\""),
    "goal": ("`goal` is not a command — the case's goal: the bare el (thread: goal …) · a phase's: el phase show N · a planned "
             "one sharpened: el phase plan N \"Name\" --goal \"…\"", "el · el phase show N"),
    "read": ("`{w}` is the bare el — where the case stands, then README, TODO and the journal's headlines · one file: el "
             "readme · el todo · el phase show N", "el · el readme · el todo"),
    "reflect": ("a lesson is said at the close of its phase: el phase close N \"…\" --reflect \"the lesson\" --align \"what "
                "changes next\" · before it: el log DECISION \"reflect: …\"", "el phase close N \"…\" --reflect \"…\" --align \"…\""),
    "list": ("`{w}` is no command — the cases: el case list · the plan: el todo", "el case list · el todo"),
}
HABIT_DOORS.update({"view": HABIT_DOORS["read"], "state": HABIT_DOORS["read"], "align": HABIT_DOORS["reflect"],
                    "ls": HABIT_DOORS["list"], "cases": HABIT_DOORS["list"]})  # `show` is an action of todo and phase


def _command_position(argv: List[str]) -> Optional[int]:
    """Where the command word stands: after el's own options and their values (`--case x`, `--case=x`, `--version`) — not
    the first word equal to it (Codex, 2026-11-05: `el --case brief brief 1.1` took the case's name for the command)."""
    i = 0
    while i < len(argv):
        w = argv[i]
        if w == "--case":
            i += 2
        elif w.startswith("-"):
            i += 1
        else:
            return i
    return None


def _unknown_command_door(parser: argparse.ArgumentParser, word: str) -> Optional[Tuple[str, str]]:
    """(the line, the recovery) for a word that is no command of el but names one: a habit (`next`, `goal`, `list`), an
    action without its command (`close` — el phase close), a command glued to its action (`phaseclose`). None otherwise."""
    w = word.strip().lower()
    if w in HABIT_DOORS:
        line, recovery = HABIT_DOORS[w]
        return line.replace("{w}", w), recovery
    cmds = _commands(parser)
    homes = [c for c, sp in cmds.items() if any(a.dest == "action" and a.choices and w in a.choices for a in sp._actions)]
    if homes:
        forms = " · ".join(f"el {c} {w}" for c in homes)
        return (f"`{w}` is an action, not a command — {forms}; the form: {' · '.join(f'el {c} -h' for c in homes)}", forms)
    for c, sp in cmds.items():
        action = w[len(c):].lstrip("-_") if w.startswith(c) else ""
        if action and any(a.dest == "action" and a.choices and action in a.choices for a in sp._actions):
            return f"one command, two words: el {c} {action} (the form: el {c} -h)", f"el {c} {action}"
    return None


class _OneCase(argparse.Action):
    """`--case` names the one case a call acts on. Named twice with two names, the call is refused — argparse alone would
    take the last in silence (Codex review, 2026-10-11)."""

    def __call__(self, parser, namespace, values, option_string=None):
        prev = getattr(namespace, self.dest, None)
        if prev is not None and prev != values:
            raise StoreError(f"--case names {prev} and {values} — one call acts on one case: keep one "
                             f"(el --case <name> <command> …)", 2)
        setattr(namespace, self.dest, values)


def build_parser() -> argparse.ArgumentParser:
    p = Parser(prog="el", description="the write door for .cases/ — rules: el help files · order · limits",
               epilog=EXAMPLES, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    p.add_argument("--case", action=_OneCase, help="case name or unique suffix (default: EL_CASE, the case this session holds, or the freshest open case)")
    p.add_argument("--version", action="version", version=f"elephant {__version__}")
    sub = p.add_subparsers(dest="cmd")

    s = sub.add_parser("log", help="add a journal event: PHASE · DECISION · PROBLEM · RESULT — bare: the newest entries", allow_abbrev=False)
    s.add_argument("type", nargs="?")
    s.add_argument("text", nargs="?")
    s.add_argument("--phase", help="p1, 1, an item number like 3.2 or 3.2.1 (its phase) or a unique phase name (default: the open phase); e.g. `el log --phase p1 DECISION \"…\"`")
    s.add_argument("--corrects", metavar="WORDS", help="DECISION, RESULT or PROBLEM: words of an earlier record of the same "
                                                       "type this one corrects — the new one names it; README shows a corrected "
                                                       "decision as its correction; the journal keeps both; for an item's result "
                                                       "el prints the `todo done` that changes its TODO line (F8)")

    s = sub.add_parser("todo", help="add · done · edit · move · drop · hold · resume items — N.M is an item's number for life: drop and move never renumber", allow_abbrev=False)
    s.add_argument("action", nargs="?", choices=["add", "done", "edit", "move", "drop", "hold", "resume", "reopen", "cancel", "due", "after", "why", "note", "expect", "fact", "show",
                                      "accept", "brief", "fold"])
    s.add_argument("ref", nargs="?", help="phase number for add (N) — or an item (N.M) to add a sub-item N.M.K under it (F25); item for the rest (N.M or N.M.K); done/reopen/cancel also take a range N.A-N.B (N.M.A-N.M.B) or a list \"N.A, N.B\"; Later lines a list \"L1, L2\" (cancel)")
    s.add_argument("text", nargs="*", default=[], help="text for add/edit (may end with `— due: YYYY-MM-DD`); for move: N.K (before K), `last`, or a phase number K; for done: the KIND of evidence, then what came out — file:<path> · ref:<trace> · run:\"<command → outcome>\" · owner (el help evidence); for cancel/reopen: why; for due: YYYY-MM-DD or none; for after: \"N.M, N.K, case\" or none")
    s.add_argument("--before", help="add only: put the new item before N.K (a sub-item: before N.M.J) instead of at the end (numbers never change, positions do)")
    s.add_argument("--why", help="add only: what the item is for, one line (F22) — later: el todo why N.M \"…\"")
    s.add_argument("--note", action="append", help="add only, repeatable: a constraint, who to call, what to bring, a link (F22) — later: el todo note N.M \"…\"")
    s.add_argument("--expect", help="add only: what done will look like, proofs in brackets [file: …] [run: …] [owner] (F22) — later: el todo expect N.M \"…\"")
    s.add_argument("--fact", help="add: the fact this item is expected to establish (or `-`: none); done: the verdict — `confirmed`, the fact as it turned out, or `-`")
    s.add_argument("--edit", type=int, metavar="K", help="note only: rewrite note K in place")
    s.add_argument("--drop", type=int, metavar="K", help="note only: remove note K")
    s.add_argument("--check", help="hold only: the command that tells whether the wait is over — el never runs it, the entry names it; `none` takes it away (L4)")
    s.add_argument("--by", help="accept / reopen: who checked — codex · claude · gemini · subagent · owner (F23); `self` is not an acceptance")
    s.add_argument("--run", action="append", help="accept · reopen: one per `run:` proof of the item — the command re-run by the second hand and what came out now, joined by → (F23)")
    s.add_argument("--sample", type=int, metavar="K", help="brief only: el picks K done items of the range at random for a spot check by another hand — written in the journal, not re-rolled while it waits (F23)")

    s = sub.add_parser("phase", help="plan · open · close a phase (plan = name the next one without opening it, repeat it to sharpen the goal; close needs RESULT, reflect:, align:)", allow_abbrev=False)
    s.add_argument("action", choices=["plan", "open", "close", "cancel", "note", "agree", "resume", "show"])
    s.add_argument("n", type=int)
    s.add_argument("text", nargs="?", default="", help="name for plan/open (open takes it from the plan when omitted), summary for close, why for cancel, the note for note")
    s.add_argument("--goal", help="one line; required for a new phase unless it was planned with one")
    s.add_argument("--result", help="close only: what the phase delivered — the same words as the summary after N, for the "
                                    "habit of naming it (a wall report, 2026-11-29: `phase close 1 --result …` met «unrecognized»)")
    s.add_argument("--reflect", help="close only: the lesson about how you worked — logged as `DECISION · reflect: …` in the same command (P8)")
    s.add_argument("--align", help="close only: what changes in the next plan — logged as `DECISION · align: …` in the same command (P8)")
    s.add_argument("--why", help="open only: what came up that makes this phase run now — the planned ones below stay planned (F24), the phase in flight pauses for it and resumes when it ends (F26)")
    s.add_argument("--rest", help="close only: `later` — close early by the owner's word; the open items go to the general list (F24)")
    s.add_argument("--howto", help="close: the recipe question when the phase logged a PROBLEM — .howto/<verb>.md (first line `when:`) or \"none: why\" (P8)")
    s.add_argument("--edit", type=int, metavar="K", help="note only: rewrite note K in place")
    s.add_argument("--drop", type=int, metavar="K", help="note only: remove note K")
    s.add_argument("--path", metavar="K", help="close only: the line of the README path the phase stands on — its position or name")

    s = sub.add_parser("readme", help="write from --file/stdin · set <prefix> \"…\" (\"\" removes; State only) · add <section> \"…\" · edit <section> <k> \"…\" · drop <section> <k> | drop state <prefix> · touch (State read and still true: moves `as of`)", allow_abbrev=False)
    s.add_argument("action", nargs="?", choices=["set", "add", "edit", "drop", "touch"])
    s.add_argument("a", nargs="?")
    s.add_argument("b", nargs="?")
    s.add_argument("c", nargs="?")
    s.add_argument("--file", default=None, help="a whole README to validate and write (`-` = stdin)")
    s.add_argument("--phases", metavar="N,M-K", help="add/edit path only: the phases that stand on the line")

    s = sub.add_parser("case", help="case new <name> --goal … · case list · case use <name> · case cancel \"why\" · case reopen \"why\" · case rename \"new name\" --by owner \"his words\" · case new --root", allow_abbrev=False)
    s.add_argument("action", choices=["new", "list", "use", "cancel", "reopen", "rename"])
    s.add_argument("name", nargs="?")
    s.add_argument("said", nargs="?", help="rename only: the owner's words, as said, to this very rename")
    s.add_argument("--by", help="rename only: owner — a case is renamed on the owner's direct word to that rename")
    s.add_argument("--goal")
    s.add_argument("--root", action="store_true", help="root mode: the project folder itself becomes the top case")
    s.add_argument("--all", action="store_true", help="list only: every closed case, not just the latest few")

    s = sub.add_parser("mv", help="move/rename a file inside the case; every link to it is rewritten", allow_abbrev=False)
    s.add_argument("old", help="current path, relative to the case (docs/x.md)")
    s.add_argument("new", help="new path or folder (docs/notes/ or docs/notes/y.md)")

    s = sub.add_parser("relink", help="the file already moved without el: rewrite every link from old to new (journal included), move nothing; new = none retires the links into literal text", allow_abbrev=False)
    s.add_argument("old", help="the path the links still name (docs/x.md) — must not exist any more")
    s.add_argument("new", help="where the file is now (docs/notes/x.md) — must exist; or `none` (gone for good / an example — a dead link outside the project too)")

    s = sub.add_parser("someday", help="the ideas closed cases did not get to, a file each in .someday/ beside .howto/; "
                                       "`el someday gather` files those an older el left in closed cases", allow_abbrev=False)
    s.add_argument("action", nargs="?", help="gather — file the open Later lines of closed cases into .someday/, once each")

    s = sub.add_parser("spawn", help="open a nested case inside the case in hand (P11)", allow_abbrev=False)
    s.add_argument("name")
    s.add_argument("--goal", required=True)

    s = sub.add_parser("done", help="close the case in hand (all phases must be closed); a top case that asks two hands: the agents' done makes it ready, the owner's word closes it (--by owner)", allow_abbrev=False)
    s.add_argument("summary", help="what came out; with --by owner: the owner's words, as he said them")
    s.add_argument("--by", help="owner — the owner's word closes a ready top case (his words are the text)")
    s.add_argument("--howto", help="the recipe question for PROBLEMs no phase close answered — .howto/<verb>.md or \"none: why\" (P8)")

    s = sub.add_parser("feedback", help="report an Elephant problem or wish — a file in the elephant-cli clone's feedback/; the owner carries it to the maintainer", allow_abbrev=False)
    s.add_argument("title", nargs="?", default=None)
    s.add_argument("--wall", nargs="?", const="last", default=None,
                   help="report a refusal el kept from this session: `--wall` the last one, `--wall 2` the second; "
                        "el writes what it printed and the commands — you write --expected")
    s.add_argument("--expected", default="")
    s.add_argument("--actual", default="")
    s.add_argument("--why", default="")
    s.add_argument("--acceptance", default="")
    s.add_argument("--repro", default="")
    s.add_argument("--onboarding", default="")

    s = sub.add_parser("order", help="what is out of order in the case in hand, with the fix for each line", allow_abbrev=False)
    s.add_argument("--adopt", action="store_true", help="write `summary:` into files from their README Links descriptions")
    s = sub.add_parser("migrate", help="legacy case → Elephant's grammar: dry run by default, --apply archives and writes", allow_abbrev=False)
    s.add_argument("--apply", action="store_true", help="archive legacy files under legacy/<date-time>/ and write the canonical files")
    s = sub.add_parser("check", help="the case in hand against the rules (violations → exit 3); --all: every case in the workspace", allow_abbrev=False)
    s.add_argument("--all", action="store_true", help="every case here, legacy ones included (one line each); default: the case in hand")
    s = sub.add_parser("onboarding", help="write the Elephant block into the file your agent reads (CLAUDE.md · AGENTS.md · GEMINI.md) — where it is, it is refreshed; where it is nowhere, el finds the place", allow_abbrev=False)
    s.add_argument("--show", action="store_true", help="print the block, write nothing")
    sub.add_parser("facts", help="the fact chain of the case in hand — established · expected · under question · dead branches; rendered from the fact: lines", allow_abbrev=False)
    sub.add_parser("doctor", help="read-only diagnostics: what el sees from here; changes nothing", allow_abbrev=False)
    sub.add_parser("status", help="where the case stands — the same screen as bare `el` (git/oc/cf habit)", allow_abbrev=False)
    s = sub.add_parser("sign", help="this session names its model once — done: and accepted: lines carry provider · tool · model · session", allow_abbrev=False)
    s.add_argument("model", nargs="?")
    s.add_argument("--as", dest="who", help="«Provider Tool» for a harness el does not know")
    s = sub.add_parser("help", help="examples; `el help <topic>` opens a knowledge dose", allow_abbrev=False)
    s.add_argument("topic", nargs="*")  # `el help todo done` — a command and its action, as the agent says it
    # `--case` typed after the command is the same option (a live report, 2026-10-11: `el log DECISION "…" --case <name>`
    # met «unrecognized arguments» three times in one session) — argparse reads it there, so a value, `--` and a missing
    # value are read as everywhere else; _run joins it with the one before the command
    for cmd in {id(c): c for c in sub.choices.values()}.values():
        cmd.add_argument("--case", dest="case_after", action=_OneCase, default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    return p


# A `$150` inside double quotes is eaten by the shell before el sees the text (zsh: `$150` is
# positional parameter 150, empty) — the record then carries a hole nobody typed, and a journal
# line is not editable afterwards (feedback 2026-09-08: «заплатить $150 …» landed as «заплатить  …»).
# What survives of the swallowed word is a trace; a text with a trace is refused, not recorded.
SHELL_TRACES = grammar.SHELL_TRACES  # read at the write door; the doors el prints ask the same list (order.py)
TEXT_ARGS = ("text", "result", "goal", "a", "b", "c", "name", "summary", "title", "expected", "actual", "why", "acceptance", "repro", "note", "expect", "reflect", "align", "fact", "howto", "run", "check")


TWO_HANDS_SAID = ("this case asks two hands: a fresh session accepts each done item (el todo brief N.M), the owner agrees "
                  "each phase's scope (el phase agree N) — el help acceptance; the owner may drop the rule: el readme drop context 1")
RECITE_SKIP = {None, "status", "help", "feedback", "sign", "onboarding", "check", "order", "case", "spawn", "done"}


def _written_text(args) -> str:
    """The words a command writes into the plan: an item and its expectation, a phase goal."""
    if args.cmd == "todo" and args.action == "add":
        return " ".join(args.text or []) + " " + (args.expect or "")
    if args.cmd == "todo" and args.action == "expect":
        return " ".join(args.text or [])
    if args.cmd == "phase" and args.action in ("open", "plan"):
        return args.goal or ""
    return ""


def _looks(args) -> bool:
    """A command that looks, whatever it refreshes on the way (Codex, 2026-10-07: `el --case A order` redrew A's Links and
    moved the next session's start to A): the hand of a fresh session follows writes aimed at a case, not reads."""
    if args.cmd == "order":
        return not args.adopt
    if args.cmd == "migrate":
        return not args.apply
    if args.cmd == "todo":
        return args.action in (None, "show", "brief")
    if args.cmd == "phase":
        return args.action == "show"
    return args.cmd in ("facts", "check", "doctor", "help")


def _a_write(args, shown: bool) -> bool:
    """A command whose writes are its work — refused whole when the system denied one of them on the way. A look's
    refresh is not (it shows the case anyway); a brief with --sample records its draw in the journal, so it is (the
    second hand, round 26: the denied rebuild was swallowed, the draw stayed, exit 0)."""
    if args.cmd == "todo" and args.action == "brief" and getattr(args, "sample", None):
        return True
    return not (args.cmd in (None, "status") or _looks(args) or shown)


def _recite(args, root: Optional[Path], case: Optional[Path], calls) -> List[str]:
    """Every RECITE_EVERY el calls of a session, the next command that works on the case says where the agent stands
    (the owner's idea, 2026-10-07). Every call counts; the entry, the doses and the root-wide commands do not recite."""
    n, last_done, recited = calls
    if args.cmd == "todo" and getattr(args, "action", "") == "done" and n:  # reached only on success
        store.mark_done(n)
        last_done = n
    if (not n or root is None or case is None or os.environ.get("EL_RECITE", "1") == "0" or args.cmd in RECITE_SKIP
            or n - recited < commands.RECITE_EVERY or not store.claim_recital(n, commands.RECITE_EVERY)):
        return []
    return commands.recitation(root, case, n, last_done)


def _invoked(argv: List[str]) -> str:
    """The command a call names, read from argv itself — a refusal of argparse comes before `args` exists."""
    it = iter(argv)
    for tok in it:
        if tok == "--case":
            next(it, None)
            continue
        if tok.startswith("-"):
            continue
        return tok
    return ""


# The options of a command that only some actions read. One given to an action that does not read it is refused before
# anything is written, never dropped (three Codex acceptors, 2026-10-11: `todo reopen --run "…"` answered exit 0 and the
# re-run was gone; an argument el takes and loses is a record that lies by silence — `done --run`, `accept --sample`,
# `phase open --reflect` were lost the same way).
OPTION_ACTIONS = {
    "todo": {"before": ("add",), "why": ("add",), "note": ("add",), "expect": ("add",), "fact": ("add", "done"),
             "edit": ("note",), "drop": ("note",), "check": ("hold",), "by": ("accept", "reopen"),
             "run": ("accept", "reopen"), "sample": ("brief",)},
    "phase": {"goal": ("plan", "open"), "why": ("open",), "result": ("close",), "reflect": ("close",), "align": ("close",), "rest": ("close",),
              "howto": ("close",), "edit": ("note",), "drop": ("note",), "path": ("close",)},
    "case": {"goal": ("new",), "root": ("new",), "all": ("list",), "by": ("rename",)},  # Codex acceptance: `case cancel --goal …` closed the case
    "readme": {"file": (None,), "phases": ("add", "edit")},  # None — the bare call: `el readme --file x` writes, `readme set … --file x` dropped it
}
BARE = {"todo": "shows the plan", "readme": "writes the README"}
OPTION_DOORS = {("todo", "done", "run"): 'the doer\'s proof is a kind: el todo done N.M run:"<command → outcome>" "what came out"',
                ("todo", "done", "by"): "the doer is signed by its session (el sign); --by names the second hand"}


FOREIGN_DOORS = {"log": "an event's details go into its text: past 200 chars el wraps it into a headline and body lines "
                        "itself, and a line break in the text starts a body line — el log DECISION \"what · instead of what "
                        "· why\""}


def _foreign_option(parser: argparse.ArgumentParser, cmd: Optional[str], extra: List[str],
                    argv: Optional[List[str]] = None) -> Optional[str]:
    """Options of other commands typed on this one — what the refusal says instead of «unrecognized arguments»: where each
    is read and, for `log`, where its words go (a live wall report, 2026-10-12: `el log DECISION "…" --note "…"` twice —
    `--note` is `todo add`'s — and argparse echoed the whole note back as unrecognized). Said in the voice of the command
    called, with its examples (2026-10-08). No «the same call minus …»: which leftover is a flag's value is a guess, and
    Codex found a new shape of the wrong guess in each of five rounds (`2`, `-2`, `-.2`, `-`, `-z SECRET`, words after
    `--`) — options are named, values never echoed. An option no command knows, or a call with `--`: argparse's words."""
    raw = list(argv or [])
    subs = next((a for a in parser._actions if isinstance(a, argparse._SubParsersAction)), None)
    if not cmd or subs is None or "--" in raw:
        return None
    homes = {}  # option → the other commands that take it
    for name, sp in subs.choices.items():
        for a in sp._actions:
            for o in a.option_strings:
                if name != cmd:
                    homes.setdefault(o, []).append(name)
    opts = list(dict.fromkeys(t.split("=", 1)[0] for t in extra
                              if t.startswith("-") and t != "-" and not re.fullmatch(r"-\d+|-\d*\.\d+", t)))
    by_readers, unknown = {}, []
    for opt in opts:
        readers = []
        for name in dict.fromkeys(homes.get(opt, []) if opt.startswith("--") else []):
            takers = OPTION_ACTIONS.get(name, {}).get(opt[2:].replace("-", "_"))
            readers += [f"el {name} {t}" if t else f"bare el {name}" for t in takers] if takers else [f"el {name}"]
        if readers:
            by_readers.setdefault(" · ".join(dict.fromkeys(readers)), []).append(opt)
        else:
            unknown.append(opt)
    if not by_readers:
        return None
    read = "; ".join(f"{' · '.join(o)} {'is' if len(o) == 1 else 'are'} read by {r}" for r, o in by_readers.items())
    if unknown:  # beside another command's option: named too, never echoed with a value (Codex, 2026-10-12)
        read += f"; {' · '.join(unknown)} {'is' if len(unknown) == 1 else 'are'} no el command's option"
    door = FOREIGN_DOORS.get(cmd, "")
    return f"does not take {' · '.join(opts)} — nothing was written; {read}" + (f"; {door}" if door else "")


def _late_positionals(parser: argparse.ArgumentParser, args, extra: List[str]) -> List[str]:
    """Words after an option given to the optional positionals the call left empty — what argparse does since 3.13, and
    what the older one does not: it fills `text` with nothing at the first stretch of positionals, and the words after
    `--edit 1` come back unrecognized (three Codex reports, 2026-10-15…17: `el todo note 1.1 --edit 1 "…"`, the form the
    dose prints, refused under /usr/bin/python3 3.9 and accepted on the maintainer's 3.14; 21 tests failed there). Only
    a positional left empty is filled, in order — a call the new argparse reads whole is read the same; the rest stays."""
    if not extra or any(e.startswith("-") for e in extra):
        return extra
    sub = next((a.choices.get(getattr(args, "cmd", None)) for a in parser._actions
                if isinstance(a, argparse._SubParsersAction)), None)
    if sub is None:
        return extra
    late = [a for a in sub._actions if not a.option_strings and a.nargs in ("?", "*")]
    empty = lambda a: getattr(args, a.dest, None) in (None, "", [], a.default)
    while late and not empty(late[0]):
        late.pop(0)
    rest = list(extra)
    for a in late:
        if not rest or not empty(a):
            break
        if a.nargs == "*":
            setattr(args, a.dest, rest)
            rest = []
        else:
            setattr(args, a.dest, a.type(rest[0]) if a.type else rest[0])
            rest = rest[1:]
    return rest


def _unused_option(args) -> Optional[StoreError]:
    table = OPTION_ACTIONS.get(getattr(args, "cmd", None) or "", {})
    action = getattr(args, "action", None)
    for name, takers in table.items():
        value = getattr(args, name, None)
        if action in takers or value is None or value is False or value == []:  # a switch not given reads False
            continue
        readers = " · ".join(f"el {args.cmd} {t}" if t else f"bare el {args.cmd}" for t in takers)
        if action is None:  # a bare `el todo` shows the plan (Codex review, 2026-10-11: `el todo --run …` showed it, the run was gone)
            return StoreError(f"bare el {args.cmd} {BARE.get(args.cmd, 'is its own call')} and takes no --{name} — nothing "
                              f"was written; --{name} is read by {readers}", 2, recovery=f"el {args.cmd} -h")
        door = OPTION_DOORS.get((args.cmd, action, name), "")
        return StoreError(f"el {args.cmd} {action} does not take --{name} — nothing was written; --{name} is read by "
                          f"{readers}" + (f"; {door}" if door else f"; without it: the same call minus --{name}"), 2,
                          recovery=f"el {args.cmd} -h")
    return None


def _glued_option(argv: List[str]) -> Optional[str]:
    """`--case NAME` that reached el as ONE argument: a shell variable holding two words stays one word in zsh (`EL="el
    --case x"; $EL phase …`). The polygon, 2026-10-07: an agent met «invalid choice: '--case 2026-…'» nineteen times in
    one run, and the maintainer's own session met it twice the same day — argparse named a command, not the shell."""
    for tok in argv:  # only where the global option stands: before the command, and never past `--` (Codex review)
        if tok == "--" or not tok.startswith("-"):
            break
        mm = re.fullmatch(r"(--case)\s+(\S.*)", tok)
        if mm:
            return (f"`{tok}` reached el as one argument — the shell kept a variable's two words together (zsh does not split "
                    f"$VAR): write it out — el --case {mm.group(2).strip()} … — or keep a function, which passes words as "
                    f"words: E() {{ el --case {mm.group(2).strip()} \"$@\"; }}; E phase …")
    return None


def shell_trace(args) -> Optional[str]:
    """The refusal text when a text argument carries a trace of a shell substitution, else None. A record of the case is
    never edited, so a suspicion is enough to refuse it; a report (`el feedback`) is no record — the maintainer's text,
    where an agent pastes el's own output (its two-space indents) and commands with `$`: no trace refuses it (Codex,
    2026-12-17: the report door el printed after a crash was refused for «a .172.txt» in the call it quoted)."""
    if getattr(args, "cmd", None) == "feedback":
        return None
    for key in TEXT_ARGS:
        raw = getattr(args, key, None)
        vals = raw if isinstance(raw, list) else [raw]  # `todo` text is a list since 1.5.0 (the kind of evidence, then the words)
        for val in vals:
            if not isinstance(val, str) or not val:
                continue
            if val.startswith("file:"):  # a path: a vanished `$x` would name no file, and `done` refuses a missing one — the
                continue  # file is the stronger guard, and a real name with two spaces is a name (Codex, rounds 3–7: el's own
                # door `todo done 1.1 'file:a  b.txt' "…"` was refused by this guard)
            for rx, what in SHELL_TRACES:
                m = rx.search(val)
                if not m:
                    continue
                where = val[max(0, m.start() - 15):m.end() + 15].replace("\n", " ")
                # a number meant as written has its door too (the polygon, 2026-10-10: «WER .172» in single quotes was
                # refused, and the advice — single quotes — was what the agent had already done)
                whole = (f"; the number meant as written, quotes already single? write it whole: 0{m.group().strip()} — el "
                         f"reads that as a number, not a trace" if what.startswith("an orphan decimal") else
                         "; a negative number meant? write it with the minus sign −2 (U+2212) — el reads that as a number"
                         if what.startswith("a dash") else "")
                return (f"text not written: {what} at «…{where}…» — a `$…` swallowed by the shell? inside double quotes "
                        f"`$150` is a variable and vanishes; write the text in SINGLE quotes: el {args.cmd} … '…'{whole} "
                        f"(a double space is never kept anyway — fix the text and repeat)")
    return None


PIPE_WAIT = 0.5  # seconds a bare `el readme` waits for piped text before it reads the call as a question


def _piped_text() -> str:
    """What was piped into a bare `el readme`, or "" — never a wait on a stdin that stays open and empty: a harness
    may run commands with such a stdin, and `el readme` hung there for good (2026-10-07). Text arrives at once
    from `cat x | el readme` or a heredoc; nothing within PIPE_WAIT is a question."""
    if sys.stdin is None or sys.stdin.isatty():
        return ""
    try:
        import select
        ready, _, _ = select.select([sys.stdin], [], [], PIPE_WAIT)
    except (OSError, ValueError, TypeError):  # not a selectable stream (a test's StringIO): read it as it is
        return sys.stdin.read()
    return sys.stdin.read() if ready else ""


class _Outlet:
    """A standard stream whose reader may leave early — `el | head -60`, `grep -q`: the ordinary way agents read el.
    What is not read is dropped: no traceback, and never a rollback — the receipt is not the record, and a closed
    pipe used to undo a write while the pipeline answered with the reader's exit 0 (the radio with Codex, #209,
    2026-11-10). The command's work and its exit code stay its own."""

    def __init__(self, stream):
        self._stream = stream
        self.gone = stream is None  # a stream closed before el started (`1>&-`): Python gives None, and argparse
        # of 3.9 wrote `--help` into it — exit 1 instead of 0 (the second hand, 2026-11-10)

    def _left(self):
        self.gone = True
        try:  # what the stream still holds goes nowhere at exit, not into a second BrokenPipeError there
            devnull = os.open(os.devnull, os.O_WRONLY)
            try:
                os.dup2(devnull, self._stream.fileno())
            finally:
                os.close(devnull)
        except (OSError, ValueError, AttributeError):  # not a file (a test's stream): nothing is held at exit
            pass

    def write(self, text):
        if self.gone:
            return len(text)
        try:
            return self._stream.write(text)
        except BrokenPipeError:
            self._left()
            return len(text)

    def flush(self):
        if self.gone:
            return
        try:
            self._stream.flush()
        except BrokenPipeError:
            self._left()

    def __getattr__(self, name):
        return getattr(self._stream, name)


def run(argv=None) -> int:
    """One command, one change: what a refused or crashed command touched is put back (store.begin/rollback) — and
    what it printed goes out through outlets, so a reader that left never turns a done command into a crashed one."""
    streams = sys.stdout, sys.stderr
    outlets = [_Outlet(s) for s in streams]
    sys.stdout, sys.stderr = outlets
    try:
        return _run_once(argv)
    finally:
        for s in outlets:
            s.flush()  # the last bytes leave now, under the guard — not at exit, where a closed pipe is a traceback
        sys.stdout, sys.stderr = streams


def _run_once(argv=None) -> int:
    if hasattr(sys, "set_int_max_str_digits"):  # a number typed by hand is read whole: Python 3.11+ refuses int() of 4300
        sys.set_int_max_str_digits(0)  # digits and more, and `el todo done 99…9.1` ended in a traceback (the second
    commands._FINGERPRINTS.clear()  # hand, round 6, 2026-11-12) — one door for every int() of a typed number, not fifty
    # a file is hashed once per command, never trusted from an earlier one
    store.begin()
    try:
        code = _run(argv)
        if store.HAND_NOTE:  # once, whichever command took the hand: a fresh session landed where another session wrote
            print(f"el: {store.HAND_NOTE}", file=sys.stderr)  # lately (the entry says it under its first line itself)
            store.HAND_NOTE = ""
        return code
    except OSError as e:  # a write the system did not allow, at a door that is not el's write door (a folder, a move)
        if e.errno not in store.DENIED:  # any other: el met it unprepared — a defect, said as one (Codex, 2026-12-17:
            return _crash(argv, e, store.rollback())  # `el mv a.txt <300 chars>` — «File name too long» as a traceback)
        restored = store.rollback()
        lines = _refusal_lines(store.denied(Path(e.filename) if e.filename else None, e), restored, unmade=store.UNMADE)
        called = list(argv) if argv is not None else sys.argv[1:]
        print("\n".join(lines), file=sys.stdout if _invoked(called) in ("", "status") else sys.stderr)
        return 4
    except BaseException as e:
        restored = store.rollback()
        if not isinstance(e, Exception):  # Ctrl-C, an exit: not a defect of el — put back, and it goes on as it came
            raise
        return _crash(argv, e, restored)
    finally:
        store.commit()
        store.unlock_space()  # after the last write and any rollback: the next command reads what this one left


def _crash(argv, e: Exception, restored) -> int:
    """A defect of el speaks as el (a wall report, 2026-12-09: «by ~28.12» in a note — a Python traceback, no el line, no
    word on what was written, and el kept nothing of it for `el feedback --wall`). Exit 1 is the code el always had for
    it — «internal error» — and now it is said: what broke and where in el (the maintainer's line), what was put back, and
    the door to the report. A crash is el's wall, never the agent's: the report is asked at the first hit, not the second."""
    called = list(argv) if argv is not None else sys.argv[1:]
    here = Path(__file__).resolve().parent
    frames = [f for f in traceback.extract_tb(e.__traceback__) if f.filename]
    ours = [f for f in frames if here in Path(f.filename).resolve().parents]  # el's frames: the maintainer's line
    shown = (ours or frames)[-3:]
    tail = frames[-1:] if frames and (not shown or frames[-1] is not shown[-1]) else []
    where = " ← ".join(f"{Path(f.filename).name}:{f.lineno} {f.name}" for f in reversed(shown + tail))
    what = " ".join((str(e) or "").split())[:200]
    said = (f"internal error — el broke on its own code, not on your work: {type(e).__name__}"
            + (f": {what}" if what else "") + (f" ({where})" if where else ""))
    def refusal(door: str) -> StoreError:
        back = [p for p in restored if not _session_memory(p)] + [d for d in store.UNMADE if not _session_memory(d)]
        return StoreError(said + ("" if back or store.STUCK else " — nothing was written"), 1,
                          recovery=f"this is el's defect — report it now, while the call is in front of you (el writes "
                                   f"the call and where it broke): {door}")
    err = refusal("el feedback --wall --expected \"what you were doing\"")
    # a crash's record keeps what the rollback did — the maintainer judges the damage by it (Codex, round 8); a refusal's
    # record keeps the refusal alone, as el raised it
    kept = (_invoked(called) != "feedback"  # a report that crashes is not kept as a wall of its own
            and store.record_wall(called, 1, "\n".join(_refusal_lines(err, restored, unmade=store.UNMADE))).total > 0)
    undone = [ln.strip() for ln in _refusal_lines(err, restored, unmade=store.UNMADE)
              if ln.strip().startswith(("put back as it was", "made, then taken away", "NOT put back"))]
    if not kept:  # no session here, or its memory could not be written: `--wall` would find nothing (Codex, two rounds)
        err = refusal("el feedback " + " ".join(_shell_word(w) for w in (  # one line, whatever the fields hold (Codex, r9)
            f"el crashed: {type(e).__name__}", "--repro", "el " + " ".join(_shell_word(str(a)) for a in called),
            "--actual", " · ".join([said, *undone]),  # the call as typed, on one line, run back as it ran
            "--expected", "what you were doing", "--onboarding", "enough")))
    lines = _refusal_lines(err, restored, unmade=store.UNMADE)
    print("\n".join(lines), file=sys.stdout if _invoked(called) in ("", "status") else sys.stderr)
    return 1


# forms an agent types from other tools, read as el's own (three live agents, 2026-10-15…20: `el todo list` nine times,
# `el todo status`, `el readme show`; a Codex session typed `el todo brief15.1` seven times) — said once, unambiguous
TODO_SHOW = ("list", "ls", "status")
HELP_ALIASES = {**{("todo", w): f"`el todo {w}` is the bare `el todo` — it shows the plan (`el todo {w} 3` — one phase: el todo show 3); "
                                 f"its actions: el help todo" for w in TODO_SHOW},
                ("readme", "show"): "`el readme show` is the bare `el readme` — it shows the README, never writes; its edits: "
                                    "el help readme"}


def _readme_show(argv: List[str]) -> bool:
    """`el readme show [--case X]` — a look, never a write: the bare `el readme` it becomes reads piped text and writes it
    (Codex, 2026-10-20: the alias reached the write path with a README on stdin)."""
    i = 0
    while i < len(argv) and argv[i].startswith("-") and argv[i] != "--":
        i += 2 if argv[i] == "--case" else 1
    rest = argv[i + 2:]
    tail = [w for j, w in enumerate(rest) if not (w == "--case" or w.startswith("--case=") or (j and rest[j - 1] == "--case"))]
    return argv[i:i + 2] == ["readme", "show"] and not tail


def _habit_forms(parser: argparse.ArgumentParser, argv: List[str]) -> List[str]:
    """`el todo list` — the bare `el todo` (`list 3` — `show 3`); `el readme show` — the bare `el readme`; an action of
    `todo` or `phase` glued to its number (`brief15.1`, `close2`) — split. Only a read is ever made of an alias, and only
    `--case` may follow it (Codex, 2026-10-20: `todo list done 1.1 owner …` wrote a done; `case cancel2` cancelled a case
    with the reason «2»). Anything else comes back as given; past `--` nothing is touched."""
    i = 0
    while i < len(argv) and argv[i].startswith("-") and argv[i] != "--":  # the global options before the command
        i += 2 if argv[i] == "--case" else 1
    if i + 1 >= len(argv) or argv[i] == "--":
        return argv
    cmd, nxt, rest = argv[i], argv[i + 1], argv[i + 2:]
    tail = [w for j, w in enumerate(rest) if not (w == "--case" or w.startswith("--case=") or (j and rest[j - 1] == "--case"))]
    if cmd == "todo" and nxt in TODO_SHOW:
        if not tail:
            return argv[:i + 1] + rest
        if len(tail) == 1 and re.fullmatch(r"\d+", tail[0]):
            return argv[:i + 1] + ["show"] + rest
        return argv  # `todo list done …` is not a read: argparse refuses it as typed
    if cmd == "readme" and nxt == "show" and not tail:
        return argv[:i + 1] + rest
    m = re.fullmatch(r"([a-z]+)(\d+(?:\.\d+){0,2}(?:-\d+(?:\.\d+){0,2})?)", nxt)
    sp = _commands(parser).get(cmd) if cmd in ("todo", "phase") else None  # the commands whose action takes a number
    if sp is not None and m and any(a.dest == "action" and a.choices and m.group(1) in a.choices for a in sp._actions):
        return argv[:i + 1] + [m.group(1), m.group(2)] + rest
    return argv


def _wall_case(args, known) -> Optional[Path]:
    """The case a refusal belongs to, kept with its wall: the one el resolved — else the one the call names or the session
    holds, read without a write. A refusal raised before the case was resolved (a trace of substitution in the words)
    was kept without one, and `no item N.M` did not name it (the second hand, round 2, 2026-11-12)."""
    if isinstance(known, Path):
        return known
    if args is None or getattr(args, "cmd", None) in (None, "case", "check", "feedback", "help"):
        return None
    after = getattr(args, "case_after", None)
    if after is not None and getattr(args, "case", None) not in (None, after):
        return None  # two cases named: el refused to choose, and the wall does not choose either (the second hand, round 4)
    try:
        root = store.find_root()
        name = getattr(args, "case", None) or os.environ.get("EL_CASE")
        return store.resolve_case(root, name) if name else store.held(root)
    except Exception:  # noqa: BLE001 — the refusal comes first; a wall without its case is not counted, never raised
        return None


def _run(argv=None) -> int:
    parser = build_parser()
    args = None
    try:
        store.lock_space()  # one writer in the space at a time, from the first read to the last write (L7, 2026-10-10)
        calls = store.count_call()  # every call counts, a refused one too; the recitation below speaks on a case command
        glued = _glued_option(list(argv) if argv is not None else sys.argv[1:])
        if glued:
            raise StoreError(glued, 2)
        argv = list(argv) if argv is not None else sys.argv[1:]
        show_only = _readme_show(argv)
        argv = _habit_forms(parser, argv)
        args, extra = parser.parse_known_args(argv)  # a wrong call raises StoreError(2) in el's voice — see Parser.error
        after = getattr(args, "case_after", None)
        if after is not None:  # --case after the command: the call's own case, as before it
            if args.case is not None and args.case != after:
                raise StoreError(f"--case names {args.case} and {after} — one call acts on one case: keep one "
                                 f"(el --case <name> <command> …)", 2)
            args.case = after
        extra = _late_positionals(parser, args, extra)
        if extra:
            if (getattr(args, "cmd", None) == "todo" and getattr(args, "action", None) in ("reopen", "accept", "cancel", "done", "hold")
                    and not any(e.startswith("-") for e in extra)):  # a reason or a verdict; an item's words are never guessed
                # the words after an option are the text: `el todo reopen 1.3, 1.4 --by codex "why"` — the list typed
                # with a space let argparse take «1.4» as the text before --by, and the reason after it was «unrecognized»
                # (the polygon, 2026-10-10: three Codex reports — the printed example's own order refused)
                args.text = list(getattr(args, "text", None) or []) + extra
            elif (getattr(args, "cmd", None) == "log" and all(len(e.split()) > 1 for e in extra)
                  and (not any(e.startswith("-") for e in extra) or "--" in argv)):  # past `--` a phrase may start with `-`
                # phrases given one per argument are the event's lines (the owner's «yes», 2026-10-20; a live Codex session:
                # `el log RESULT 'headline' 'body'` eight times, refused «words after an option» with no option given) —
                # a lone word stays refused: an unquoted sentence must not become a line per word in a journal never edited
                args.text = "\n".join([args.text] + extra)
            else:  # in the voice of the command called, with its examples, as argparse said it before
                sub = next((a.choices.get(getattr(args, "cmd", None)) for a in parser._actions
                            if isinstance(a, argparse._SubParsersAction)), None)
                foreign = _foreign_option(parser, getattr(args, "cmd", None), extra,
                                          list(argv) if argv is not None else sys.argv[1:])
                if foreign is not None:
                    (sub or parser).error(foreign)
                called = list(argv) if argv is not None else sys.argv[1:]
                after_option = any(tok.startswith("--") for tok in called[called.index(args.cmd) + 1:]) if args.cmd in called else True
                words = "" if any(e.startswith("-") for e in extra) else (
                    " — words after an option are not joined to the text: put the text in one pair of quotes, before or "
                    "after the options" if after_option else " — the text is one argument: put it in one pair of quotes"
                    + ("; lines of an event — one quoted phrase each: el log RESULT 'what came out' 'the next line'"
                       if args.cmd == "log" else ""))  # an item's words are never guessed (Codex review, 2026-10-11: `add 1 a --case x b`)
                (sub or parser).error(f"unrecognized arguments: {' '.join(extra)}{words}")
        unused = _unused_option(args)
        if unused is not None:
            raise unused
        if args.cmd == "log" and args.type is not None and args.text is None:  # a type with no words: a usage, before any
            raise StoreError(usage_error("el log", "the following arguments are required: text"), 2,  # case is looked up
                             recovery=usage_recovery("el log"))
        shown = False  # a bare `el readme` that shows, not writes — a look that refreshes is not a write aimed at the case
        tag = ""  # the case a write through the hand went into, when another case is open — the output's first line says it
        trace = shell_trace(args)
        if trace:
            raise StoreError(trace, 2)
        if args.cmd == "help":
            words = [w for w in args.topic or [] if w.strip()]
            if len(words) == 1 and "-" in words[0].strip("-") and words[0].split("-", 1)[0].lower() in _commands(parser):
                words = words[0].split("-", 1)  # `el help case-new` is `el help case new` (the polygon, 2026-11-06)
            if [w.lower() for w in words] in (["topics"], ["topic"]):  # the list asked for is an answer, not a refusal
                print(f"doses: {knowledge.topic_list()} — open one: el help <topic>; a command's form: el <command> -h")
                return 0
            args.topic = " ".join(words)
            alias = HELP_ALIASES.get(tuple(w.lower() for w in words[:2]))
            if len(words) == 2 and alias:  # the forms el accepts are told as such (Codex, 2026-10-20: `help todo list` said
                print(alias)               # «not an action» of a form `todo list` runs)
                return 0
            if len(words) > 1:  # a command and its action (a live Codex session, 2026-10-15…19: `el help todo done` seven
                # times, «unrecognized arguments: done»): the action within the command; else the first word that answers
                usage = _action_usage(parser, words[1], only=words[0].lower()) if words[0].lower() in _commands(parser) else None
                pick = next((w for w in words if knowledge.resolve(w) is not None or _command_usage(parser, w)
                             or _action_usage(parser, w)), None)
                if usage is None and pick is None:
                    raise StoreError(f"no topic `{args.topic}` — topics: {knowledge.topic_list()}", 2, recovery="el help <topic>")
                if usage is not None:
                    print(usage)
                    return 0
                args.topic = pick
            if args.topic:
                dose = knowledge.resolve(args.topic)
                usage = (_command_usage(parser, args.topic) or _action_usage(parser, args.topic)) if dose is None else None
                if usage:
                    print(usage)
                    return 0
                if dose is None:
                    raise StoreError(f"no topic `{args.topic}` — topics: {knowledge.topic_list()}", 2, recovery="el help <topic>")
                print(dose)
                also = _also_names(parser, args.topic)
                if also:
                    print(also)
                return 0
            parser.print_help()
            print(f"\ntopics (open at the moment of need): el help <{knowledge.topic_list()}> — singular forms and common words work too (phase, item, proof, hint), and the name of a command or its action (mv, cancel)")
            return 0
        if args.cmd == "feedback":
            if args.wall is None and not args.title:  # the bare call asks the form: the dose answers, as before
                raise StoreError(usage_error("el feedback", "the following arguments are required: title"), 2,
                                 recovery=usage_recovery("el feedback"))
            if args.wall is not None:
                out = commands.feedback_wall(args.wall, args.expected, args.title, args.why, args.onboarding)
            else:
                out = commands.feedback(args.title or "", args.expected, args.actual, args.why, args.acceptance, args.repro,
                                        args.onboarding)
            print("\n".join(_carry_case(out.lines, args)))  # the PROBLEM line acts on the call's case (Codex, 2026-10-12)
            return 0
        if args.cmd == "onboarding":  # the project is the folder that holds .cases/ — or here, before the first case
            if args.show:
                print("\n".join(onboarding.marked()))
                return 0
            try:
                project = store.find_root().parent
            except StoreError:
                project = _git_top(Path.cwd())
            if project is None:  # a wall report, 2026-11-29: run in a folder of projects, it created CLAUDE.md there, and
                # every project below read the block — Claude Code reads the instruction files of every parent folder
                raise StoreError(f"no project here — no .cases/ in {_shown_dir(Path.cwd())} or above, and no git repository: "
                                 f"el onboarding writes the block into the instruction file agents read for a project "
                                 f"(CLAUDE.md · AGENTS.md · GEMINI.md), and every folder below would read it too — nothing "
                                 f"was written; run it in the project's folder · or the first case writes it there: el case "
                                 f"new \"name\" --goal \"…\" · to paste it yourself: el onboarding --show", 4)
            print("\n".join(onboarding.write(project)))
            return 0
        if args.cmd == "doctor":
            out = commands.doctor()
            print("\n".join(out.lines))
            return 0
        if args.cmd == "case" and getattr(args, "said", None) and args.action != "rename":  # the second text is rename's
            raise StoreError(usage_error("el case", f"unrecognized arguments: {args.said} — the text is one argument: put "
                                                    f"it in one pair of quotes"), 2, recovery=usage_recovery("el case"))
        if args.cmd == "case" and args.action == "new":
            if not (args.name or args.root) or not args.goal:
                raise StoreError("usage: el case new <name> --goal \"one line\" [--root] — with --root the name defaults to the "
                                 "project folder's", 2)
            root = _root_or_create()
            if args.root and not args.name:  # root mode: the project folder is the case — its name is the folder's (a
                args.name = root.parent.name  # report, 2026-10-30: help showed [name], and the call asked for it)
            if args.root:
                out = commands.project_new(root, args.name, args.goal)
                if store.LAST_DENIED is not None:  # a write denied on the way: no «created» over it
                    raise store.LAST_DENIED
                out.say(*store.hold_said(root, root.parent), *store.env_case_said(root.parent))  # EL_CASE decides (Codex, r5)
                store.mark_wrote(root, root.parent)  # the session that opened the case wrote it
                print("\n".join(out.lines))
                if commands._default_rules():  # said in root mode too (feedback 2026-10-08: unsaid, the agent added the line again)
                    print(TWO_HANDS_SAID)
                if onboarding.enabled() and not onboarding.scan(root.parent):
                    print(*_first_onboarding(root.parent), sep="\n")
                return 0
            case = commands.case_new(root, args.name, args.goal)
            if store.LAST_DENIED is not None:  # a write denied on the way (a parent's line): no «created» over it
                raise store.LAST_DENIED
            unkept = store.hold_said(root, case)  # the session that opened the case holds it (feedback 2026-09-27)
            store.mark_wrote(root, case)  # and wrote it — what another session's note may say
            # the moment a batch is born: 6 of 7 cascades on this machine started at the first `phase open` of a new case,
            # its adds sent in the same shell call (2026-11-30) — `&&` stops them at a refused open; a `|` would hide it
            said = [f"created: {case.relative_to(root.parent)} — now `el phase open 1 <Name> --goal \"…\"`; its items in "
                    f"the same call: `… && el todo add 1 \"…\"` — && stops at a refusal (no | between: a pipe hides it)", *unkept]
            known = commands.knowledge_line(root)
            if known:  # the moment a task starts: what the project already knows (the polygon, 2026-10-08)
                said.append(known)
            if commands._default_rules():  # the case was born with two hands: said at the moment it begins
                said.append(TWO_HANDS_SAID)
            if onboarding.enabled() and not onboarding.scan(root.parent):  # the first case: the agent's file learns the rhythm
                said += _first_onboarding(root.parent)
            if hints.enabled():  # something to imitate: a model imitates the form it sees (2026-09-16)
                said += ["", knowledge.EXEMPLAR]
                tip = hints.pick("case_new", root=root)
                if tip:
                    said.append(f"hint: {tip}")
            if not store.bare_reaches(root, case):  # bare commands go elsewhere — the old hand, or EL_CASE
                said = _carry_to(said[:1] + store.env_case_said(case) + said[1:], store.case_arg(case, root))  # (r18–19)
            print(*said, sep="\n")
            return 0
        if args.cmd == "sign":  # by the session, not the project: it works before the first case
            out = commands.sign(args.model, args.who)
            if store.LAST_DENIED is not None:  # a fill the system denied on the way is not «signed» (the second hand, r9)
                raise store.LAST_DENIED
            for w in out.warnings:  # a fill goes through the TODO door, and what the door repaired is said (Codex, 2026-10-10)
                print(f"warning: {w}", file=sys.stderr)
            print("\n".join(out.lines))
            return 0
        root = store.find_root()
        if args.cmd == "case":
            if args.action == "list":
                out = commands.case_list(root, everything=args.all)
            elif args.action == "rename":  # the name follows the work, on the owner's word (a report, 2026-12-04)
                target = store.hand(root, args.case)
                if not (args.case or os.environ.get("EL_CASE")):
                    _stood_elsewhere(root, target)  # before the folder moves (Codex acceptance, 2026-12-09)
                out = commands.case_rename(root, target, args.name or "", args.by, args.said or "")
            elif args.action in ("cancel", "reopen"):
                target = store.hand(root, args.case)
                act = commands.case_cancel if args.action == "cancel" else commands.case_reopen
                if not (args.case or os.environ.get("EL_CASE")):
                    _stood_elsewhere(root, target, reopen=args.action == "reopen")  # before the command acts
                out = act(root, target, args.name or "")
                if not (args.case or os.environ.get("EL_CASE")):
                    tag = _name_the_case(out, root, target)  # a write through the hand, like any other (Codex, 2026-11-07)
            else:
                if not args.name:
                    raise StoreError("usage: el case use <name or unique suffix>", 2)
                out = commands.case_use(root, args.name)
        elif args.cmd == "someday":  # the space's store of ideas, beside .howto/ (the owner's word, 2026-11-12)
            out = commands.someday(root, args.action)
        elif args.cmd == "check":
            if args.all:
                only = None
            elif args.case:
                only = store.resolve_case(root, args.case)
            else:
                try:
                    only = store.hand(root)  # the case in hand, like every other command (feedback 2026-09-09)
                except StoreError:
                    only = None  # nothing in hand (every case closed): the whole workspace
            out = commands.check(root, only, everything=args.all)
        else:
            case = store.hand(root, args.case, look=args.cmd in (None, "status")  # a bare `el log` reads like the entry:
                              or (args.cmd == "log" and args.type is None))  # a closed case's journal too (Codex)
            if not (args.case or os.environ.get("EL_CASE")) and _a_write(args, False) and not (
                    args.cmd == "log" and args.type is None) and not (args.cmd == "readme" and args.action in (None, "show")
                                                                       and args.file is None):
                # before the command runs: a refusal it prints (a `cp` into the case) must not lead into the wrong case
                # (Codex, round 2); a bare `el readme` is a write only when text is piped — said after it, below
                _stood_elsewhere(root, case, piped=args.cmd == "readme" and args.action is None and args.file == "-")
            if args.cmd is None or args.cmd == "status":
                out = commands.entry(root, case)
            elif args.cmd == "log" and args.type is None:  # bare: the journal's newest entries, as a bare `el todo` the plan
                if args.phase is not None or args.corrects is not None:  # `--phase=` too (Codex, round 4)
                    raise StoreError(f"bare el log shows the journal and takes no --{'phase' if args.phase is not None else 'corrects'} "
                                     f"— nothing was written; an event: el log DECISION \"…\" --phase N", 2,
                                     recovery="el help journal · el log -h")
                out = commands.journal_show(case)
            elif args.cmd == "log":
                out = commands.log(case, args.type, args.text, args.phase, typed=True, corrects=args.corrects)
            elif args.cmd == "todo" and args.action is None:  # bare: the plan, as a bare `el readme` shows the README
                out = commands.todo_show_all(case)
            elif args.cmd == "todo" and args.action == "fold":  # bare: every running phase
                out = commands.todo_fold(case, args.ref)
            elif args.cmd == "todo" and args.ref is None:
                raise StoreError(usage_error("el todo", "the following arguments are required: ref"), 2,
                                 recovery=usage_recovery("el todo"))
            elif args.cmd == "todo":
                parts = list(args.text or [])
                ref = args.ref
                # a list typed with spaces — `el todo done 3.2, 3.4 "why"` — reaches argparse as ref `3.2,` plus
                # text `3.4`: the numbers are gathered back into the ref (done · reopen · cancel · note take lists) — every
                # form of a number, a Later line too (a report, 2026-10-28: `cancel L7, L8, … "why"` gathered nothing, L8
                # became the reason's first word, and only L7 was cancelled, exit 0)
                one = r"(?:\d+\.\d+(?:\.\d+)?|[Ll]\d+)(?:\s*[-–]\s*[Ll]?(?:\d+\.)*\d+)?"  # a number or a range of them
                while ref.endswith(",") and parts and re.fullmatch(rf"{one}(?:,\s*{one})*,?", parts[0]):  # a part may be a
                    # list itself — `1.2-1.3,1.4` (the second hand, 2026-11-06: only 1.1 was cancelled, the rest became the reason)
                    ref += " " + parts.pop(0)
                args.ref = ref
                text = " ".join(parts)
                refusal = commands.later_refusal(args.ref, args.action)
                if refusal is not None:  # a line of the general list takes words and pockets; the rest after it is in a phase
                    raise refusal
                refusal = commands.pocket_word_refusal(args.action, args.ref, parts)
                if refusal is not None:  # `edit 1.6 note '…'` means the note, not new words for the item (2026-10-10)
                    raise refusal
                if args.action == "add":
                    out = commands.todo_add(case, args.ref, text, args.before, why=args.why or "", notes=args.note or [],
                                            expect=args.expect or "", fact=args.fact or "")
                elif args.action == "done":  # the kinds of evidence first (one or several), then what came out (F20)
                    kinds = []
                    while parts and commands._is_kind_token(parts[0]):
                        kinds.append(parts.pop(0))
                    if not kinds and parts:  # the first word is not a kind: the refusal names it and lists the four
                        kinds.append(parts.pop(0))
                    out = commands.todo_done(case, args.ref, kinds, " ".join(parts), fact=args.fact)
                elif args.action == "why":
                    out = commands.todo_why(case, args.ref, text)
                elif args.action == "expect":
                    out = commands.todo_expect(case, args.ref, text)
                elif args.action == "show" and re.fullmatch(r"\d+", args.ref.strip()):
                    out = commands.phase_show(case, int(args.ref))  # a phase by its number (2026-10-08)
                elif args.action == "show":
                    out = commands.todo_show(case, args.ref)
                elif args.action == "fact":
                    out = commands.todo_fact(case, args.ref, text)
                elif args.action == "note":
                    out = commands.todo_note(case, args.ref, text, edit=args.edit, drop=args.drop)
                elif args.action == "edit":
                    if not text:
                        raise StoreError("usage: el todo edit N.M \"new text\"", 2)
                    out = commands.todo_edit(case, args.ref, text)
                elif args.action == "move":
                    if not text:
                        raise StoreError("usage: el todo move N.M N.K", 2)
                    out = commands.todo_move(case, args.ref, text)
                elif args.action == "hold":
                    out = commands.todo_hold(case, args.ref, text, check=args.check)
                elif args.action == "resume":
                    out = commands.todo_resume(case, args.ref)
                elif args.action == "reopen":
                    out = commands.todo_reopen(case, args.ref, text, by=args.by, runs=args.run or [])
                elif args.action == "accept":
                    out = commands.todo_accept(case, args.ref, text, args.by, runs=args.run or [])
                elif args.action == "brief":
                    out = commands.todo_brief(case, args.ref, sample=args.sample)
                elif args.action == "cancel":
                    out = commands.todo_cancel(case, args.ref, text)
                elif args.action == "due":
                    out = commands.todo_due(case, args.ref, text)
                elif args.action == "after":
                    out = commands.todo_after(case, args.ref, text)
                else:
                    out = commands.todo_drop(case, args.ref)
            elif args.cmd == "phase":
                if args.action == "show":  # the habit of other CLIs: one phase shown, as `el todo show N` (2026-10-08)
                    out = commands.phase_show(case, args.n)
                elif args.action == "open":
                    out = commands.phase_open(case, args.n, args.text, args.goal, why=args.why)  # name may come from the plan
                elif args.action == "agree":
                    out = commands.phase_agree(case, args.n, args.text)
                elif args.action == "resume":
                    out = commands.phase_resume(case, args.n)
                elif args.action == "plan":
                    if not args.text:  # the phase and the goal given stay in the door (Codex, acceptance of 1.89.0:
                        given = " ".join((args.goal or "").split())  # one line, as the plan stores it (Codex, round 3)
                        goal = shlex.quote(given) if given else '"one line"'  # it planned phase 3 «Rollout»)
                        flag = "--goal=" if given.startswith("-") else "--goal "  # `-rollout` is a value only so
                        raise StoreError(f"phase plan needs a name: `el phase plan {args.n} \"Name\" {flag}{goal}` — "
                                         f"English, 1–3 words: it names the file phases/{args.n}-name.md", 2)
                    out = commands.phase_plan(case, args.n, args.text, args.goal)
                elif args.action == "cancel":
                    out = commands.phase_cancel(case, args.n, args.text)
                elif args.action == "note":
                    out = commands.phase_note(case, args.n, args.text, edit=args.edit, drop=args.drop)
                else:
                    if args.result and args.text and " ".join(args.result.split()) != " ".join(args.text.split()):
                        raise StoreError(f"phase close got two summaries — «{args.text}» and --result «{args.result}» — nothing "
                                         f"was written; one of them: el phase close {args.n} \"what it delivered\"", 2)
                    args.text = args.text or args.result  # `--result` is the summary by another name (2026-11-29)
                    if not args.text:
                        raise StoreError(f"phase close needs a summary: `el phase close {args.n} \"what it delivered\"`", 2)
                    out = commands.phase_close(case, args.n, args.text, reflect=args.reflect, align=args.align, rest=args.rest,
                                               howto=args.howto, path=args.path)
            elif args.cmd == "readme":
                if args.action == "set":
                    if not args.a or args.b is None:
                        raise StoreError("usage: el readme set <prefix> \"text\" (a State line; \"\" removes it)", 2)
                    out = commands.readme_set(case, args.a, args.b)
                elif args.action == "add":
                    if not args.a or not args.b:
                        raise StoreError("usage: el readme add <section> \"line\"", 2)
                    out = commands.readme_add(case, args.a, args.b, phases=args.phases)
                elif args.action == "edit":
                    if not args.a or not args.b or (args.c is None and not (args.phases and args.a.lower() == "path")):
                        raise StoreError("usage: el readme edit <section> <k> \"new text\" · el readme edit state <prefix> \"text\""
                                         " · el readme edit path <k> --phases 3,4", 2)
                    out = commands.readme_edit(case, args.a, args.b, args.c, phases=args.phases)
                elif args.action == "touch":
                    out = commands.readme_touch(case)
                elif args.action == "drop":
                    if not args.a or not args.b:
                        raise StoreError("usage: el readme drop <section> <k> · el readme drop state <prefix>", 2)
                    out = commands.readme_drop(case, args.a, args.b)
                else:
                    if args.file is None:  # bare `el readme`: piped text is a write, nothing piped is a question
                        text = "" if show_only else _piped_text()  # `readme show` only shows
                    else:
                        text = sys.stdin.read() if args.file == "-" else _read_given_file(args.file, case)
                    # nothing to write is not a broken README (feedback 2026-09-22: «F1 · sections … got none» read
                    # as damage): the bare call shows the README and the ways to write it
                    shown = not (text.strip() or args.file is not None)
                    if not shown and args.file is None and not (args.case or os.environ.get("EL_CASE")):
                        _stood_elsewhere(root, case, piped=True)  # the text is in: a write, asked before it (Codex, round 7)
                    out = commands.readme_show(case, root) if shown else commands.readme(case, text)
            elif args.cmd == "order":
                out = commands.order_cmd(root, case, args.adopt)
            elif args.cmd == "facts":
                out = commands.facts(case)
            elif args.cmd == "migrate":
                out = commands.migrate_cmd(case, args.apply)
            elif args.cmd == "mv":
                out = commands.mv(case, args.old, args.new)
            elif args.cmd == "relink":
                out = commands.relink(case, args.old, args.new)
            elif args.cmd == "spawn":
                out = commands.spawn(root, case, args.name, args.goal)
                if not (args.case or os.environ.get("EL_CASE")):
                    _stood_elsewhere(root, case)
                    tag = _name_the_case(out, root, case)  # its first line is the parent's journal; the child is named below it
                child = getattr(out, "child", None)  # spawn holds the child it opened: its write, not the parent's
                if child is not None:
                    store.mark_wrote(root, child)
                    if getattr(out, "unkept_from", None) is not None:  # the hand stayed on the parent: the child's doors name it
                        k = out.unkept_from
                        out.lines[k:] = _carry_to(out.lines[k:], store.case_arg(child, root))
            elif args.cmd == "done":
                out = commands.done(root, case, args.summary, howto=args.howto, by=args.by)
            else:  # pragma: no cover
                parser.print_usage()
                return 2
            wrote = store.touched() and args.cmd not in (None, "status", "spawn")
            if wrote and store.is_open(case) and not shown and not _looks(args):
                commands.sync_owner_waits(case, out)  # what waits for the owner, true at the write that changed it
            if store.LAST_DENIED is not None and _a_write(args, shown):
                # a write the system denied on the way, wherever a handler swallowed it (the second hand, round 8: `readme
                # --file` met a denied TODO rebuild, warned, wrote README and answered exit 0): the write is refused whole —
                # before the session's marks below, which say «this session wrote here» (round 12)
                raise store.LAST_DENIED
            if wrote:
                if not (getattr(args, "case", None) or os.environ.get("EL_CASE")) and _a_write(args, shown):
                    # before the hand is held: a refusal puts every byte back; a brief that draws a sample writes its
                    # pick to the journal, so it is a write here too (Codex acceptance, 2026-12-09)
                    _stood_elsewhere(root, case, piped=args.cmd == "readme" and args.action is None and args.file in (None, "-"))
                if not (getattr(args, "case", None) or os.environ.get("EL_CASE")):
                    store.hold(root, case)  # the case this session last wrote to stays its hand (spawn holds the child)
                    if not shown and not _looks(args):
                        tag = _name_the_case(out, root, case)
                else:  # a write named by --case or EL_CASE is that call's; the hand moves only by `case use` (the owner's
                    # word, 2026-10-11: «--case one call; switching the hand works explicitly, another way» — a report:
                    # `--case <nested> log …` moved the session's hand, and its next plain write landed in the nested case)
                    mine = store.held(root) if getattr(args, "case", None) else None  # an exported EL_CASE is the hand itself
                    if mine is not None and mine.resolve() != case.resolve():
                        out.say(f"hand: stays on {mine.name} — --case acts on this call only; to work on in {case.name}: "
                                f"el case use {case.name}")
                if store.is_open(case) and not shown and not _looks(args):
                    store.mark_aimed(case)  # and a fresh session without a hand starts there (2026-10-07)
                    store.mark_wrote(root, case)  # this session works here — what another session's note may say
        if store.LAST_DENIED is not None and _a_write(args, shown):
            raise store.LAST_DENIED  # the same door for a command that came here another way
        nudge = commands.acceptance_as_text(locals().get("case"), _written_text(args))
        if nudge:
            out.say(nudge)  # last: the line a `tail -1` reader keeps
        recital = _recite(args, locals().get("root"), locals().get("case"), calls)
        if recital:  # the command keeps its last line — the one a `tail -1` reader takes (Codex, 2026-10-07)
            last = max((i for i, ln in enumerate(out.lines) if ln.strip()), default=len(out.lines))
            out.lines[last:last] = recital
            first = next((i for i, ln in enumerate(out.lines) if ln.strip()), None)  # a one-line write: the recital
            if tag and first is not None and not out.lines[first].startswith(tag):  # went above it, and `head -1` kept
                out.lines[first] = tag + out.lines[first]  # the recital — it names the case too (Codex, 2026-11-07)
        for w in _carry_case(list(out.warnings), args):
            print(f"warning: {w}", file=sys.stderr)
        print("\n".join(_carry_case(out.lines, args)))
        return 0
    except (StoreError, OSError) as caught:
        if isinstance(caught, OSError):  # a write the system denied outside el's write door (a folder, a move): the same
            if caught.errno not in store.DENIED:  # refusal, through the same carry of --case (the second hand, round 19)
                raise
            e = store.denied(Path(caught.filename) if caught.filename else None, caught,
                             to=Path(caught.filename2) if getattr(caught, "filename2", None) else None)
        else:
            e = caught
        restored = store.rollback()  # the refusal is whole: what this command wrote before it is put back
        lines = _refusal_lines(e, restored, unmade=store.UNMADE)
        called = list(argv) if argv is not None else sys.argv[1:]
        if _invoked(called) != "feedback":  # el keeps its own walls; a report's refusal — parsed or not — is not one
            parsed = locals().get("args")
            call = ({k: getattr(parsed, k, None) for k in ("cmd", "action", "ref")} if parsed is not None
                    else {"parsed": "no"})  # a call el could not read: said as such, never guessed (round 3)
            if call.get("cmd") == "todo" and call.get("action") == "add":  # what the add read — the add's own reader
                call["target"] = ("later" if str(call.get("ref") or "").strip().lower() in commands.LATER_WORDS
                                  else commands.add_target(str(call.get("ref") or "")))
            if call.get("cmd") == "phase" and call.get("action") in ("open", "plan"):  # the phase it meant to make: a later
                call["target"] = str(getattr(parsed, "n", ""))  # «phase N does not exist» names this refusal (2026-11-30)
            if parsed is not None and (getattr(parsed, "case", None) or getattr(parsed, "case_after", None)):
                call["case_named"] = "yes"  # it named a case, found or not: never counted as another case's (Codex, r5)
            wall_case = _wall_case(parsed, locals().get("case"))
            if call.get("target") and call.get("cmd") == "todo" and call.get("action") == "add" and wall_case is not None:
                # the number this add would have taken, read after the rollback — the files are as they were before it: the
                # first add that takes it says the numbers moved (a wall report, 2026-12-02: one of five adds refused, the
                # four after it took 2.1–2.4, not 2.2–2.5, and the agent ticked 2.2 with another item's result)
                took = commands.add_would_take(wall_case, call["target"])
                if took:
                    call["took"], call["said"] = took, " ".join(str(t) for t in (getattr(parsed, "text", None) or []))[:200]
            seen = store.record_wall(called, e.code, "\n".join(_refusal_lines(e, [])),  # the refusal itself, first line first
                                     case=wall_case, call=call)
            # a consequence of a refusal el already named is no circling: the batch went out before the first answer was read
            # (a wall report, 2026-11-29: four adds after one refused open each asked «the same wall 2/3/4 times»)
            if seen.again >= 2 and not getattr(e, "consequence", False):  # el sees it circling (the polygon, 2026-10-07)
                lines = _refusal_lines(e, restored, seen=seen, unmade=store.UNMADE)
        if args is not None and args.cmd in (None, "status") and e.code == 4 and "every case here is closed" in str(e):
            try:  # the moment a new task begins in a finished project: what it already knows, above the door (2026-10-08)
                known = commands.knowledge_line(store.find_root())
            except StoreError:
                known = None
            if known:
                lines[-1:-1] = [f"  {known}"]
        lines = _carry_case(lines, args)
        if args is not None and args.cmd in (None, "status"):
            # the entry explains itself on stdout (feedback #4) — and only there: printed to both streams,
            # a terminal with 2>&1 showed the same refusal twice, as two failures (feedback 2026-09-14)
            print("\n".join(lines))
            if e.code == 4 and "no `.cases/`" in str(e):
                print(knowledge.onboarding_start(Path.cwd()))
        else:
            print("\n".join(lines), file=sys.stderr)
        return e.code


CASE_COMMANDS = commands.CASE_COMMANDS


def _is_command(words: str) -> bool:
    """The agent's field is itself an el command line (`el todo resume 1.1`): it is printed as a door, with the call's
    `--case` — the carry never leaves a runnable command without it (Codex, rounds 10–11 of the acceptance of 1.76.0)."""
    try:
        argv = shlex.split(words)
    except ValueError:
        return False
    if len(argv) < 2 or argv[0] != "el":
        return False
    import contextlib, io
    try:
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            build_parser().parse_args(argv[1:])
        return True
    except (SystemExit, Exception):  # el's parser refuses with StoreError: not a command line
        return False


def _stood_in(root: Path) -> Optional[Path]:
    """The case whose folder the shell stands in: the deepest case under .cases/ that holds the cwd — None outside them.
    Root mode's project case holds the whole project, so standing in it says nothing."""
    try:
        here, base = Path.cwd().resolve(), root.resolve()
        here.relative_to(base)
    except (OSError, ValueError):
        return None
    best: Optional[Tuple[Path, Path]] = None
    for c in store.all_cases(root):
        try:
            cr = c.resolve()
            cr.relative_to(base)
        except (OSError, ValueError):
            continue
        if (here == cr or cr in here.parents) and (best is None or len(cr.parts) > len(best[1].parts)):
            best = (c, cr)
    return best[0] if best else None


def _stood_elsewhere(root: Path, case: Path, piped: bool = False, reopen: bool = False):
    """A write through the hand from inside another case's folder: two things the agent did point two ways — it took one
    case in hand, and it stands in another — and el does not guess which one it meant (feedback 2026-12-07: `el case use
    <nested>`, then `cd .cases/<parent>`, then `el todo note 1.4.1 …` — the note went into the nested case, under its own
    1.4.1, and the tag on the first line went unread; only the next command showed it). Refused before the hand is held:
    the run puts back what the command wrote, and the three doors run as printed."""
    stood = _stood_in(root)
    if stood is None or stood.resolve() == case.resolve():
        return
    # the doors are named, not rebuilt: whether a call runs in a case is that case's rule (closed, a closed parent, a
    # reopen of an open case, a log a closed case still takes) — a rebuilt retry met each of them in turn (Codex
    # acceptance, rounds 2–6); `case use` is printed whole only where it runs: the hand holds open cases
    here, hand = commands._word(store.case_arg(stood, root)), commands._word(store.case_arg(case, root))
    pipe = " with the same text piped in" if piped else ""  # stdin cannot ride in a command (Codex, round 3)
    doors = [f"name the case for this call — the one you stand in: el --case {here} <the same call>{pipe} · the one in "
             f"hand: el --case {hand} <the same call>{pipe}"]
    if store.is_open(stood):
        doors.append(f"or take the one you stand in for every next write: el case use {here}")
    else:
        doors.append(f"{here} is closed — what it takes now is its own rule (el help cases)")
    raise StoreError(f"you stand in the folder of the case {here}, and this write goes to the case in hand, {hand} — el does "
                     f"not guess which one you meant: nothing was written", 4, recovery=" · ".join(doors))


def _name_the_case(out, root: Path, case: Path) -> str:
    """A write whose case el chose — the hand, not the call — names that case on its first line while another case here
    is open (a report, 2026-11-07: `el case use A` was refused behind `| tail &&`, the next `el log` went into B, the
    hand, and said «→ JOURNAL.md» — a file every case has; the misplaced event was seen only in git diff). The first line
    is the one a `head -1` reader keeps and the one a whole reader reads first. One open case: nothing to tell apart.
    Whether the line names the case already is not read from its words — a name in the agent's text, a top case's path
    in a nested one's TODO, took the tag away (Codex, 2026-11-07); `case new` and `case use` say their case themselves
    and never come here."""
    if not any(c.resolve() != case.resolve() and store.is_open(c) for c in store.all_cases(root)):
        return ""
    first = next((i for i, ln in enumerate(out.lines) if ln.strip()), None)
    if first is None:
        return ""
    tag = f"[{store.case_arg(case, root)}] "
    line = out.lines[first]
    out.lines[first] = commands.Stored(tag + line) if isinstance(line, commands.Stored) else tag + line
    return tag


def _carry_case(lines: List[str], args) -> List[str]:
    """`--case` acts on one call (1.60.0), so a command el prints in the answer to such a call names the same case —
    or, run as printed, it acts on the case in hand, another one (Codex acceptance, 2026-10-11: the recovery of an
    accept refused under `--case` accepted an item of the other case). Commands that already name a case are left as
    they are; help, feedback, sign and the like act on no case."""
    name = getattr(args, "case", None) if args is not None else None
    if not name or getattr(args, "cmd", None) not in (None, "feedback", *{c.split()[0] for c in CASE_COMMANDS}):
        return lines
    stored: List[str] = []
    if any(not isinstance(ln, commands.Stored) and commands.CARRY_RE.search(ln) for ln in lines):
        try:  # the agent's own words in the case, to tell «el order works» of a fact from a door el composed (Codex, ten rounds)
            stored = commands.case_words(store.resolve_case(store.find_root(), name))
        except (StoreError, OSError):
            stored = []
    return [ln if isinstance(ln, commands.Stored) else commands.carry_case(ln, name, stored, _is_command) for ln in lines]


NAMES_A_COMMAND = store.NAMES_A_COMMAND  # one reader of «this line is a door» (store.list_refusal asks it too)


def _refusal_lines(e: StoreError, restored, seen: Optional["store.WallCount"] = None, unmade=()) -> List[str]:
    """A refusal reads from both ends (the polygon, 2026-10-07: of 1587 el calls agents piped 22 % through `tail -1` and
    22 % through `head -N`; 84 of 190 refusals reached them as the legend line alone — `exit 2 = wrong usage` — the
    reason and the door cut off). The first line says what is wrong, the last line is the door: `recovery:` when the
    refusal has one, else the message's own last line, which names the command in four refusals of five and the limit or
    the violation in the fifth — never the legend (2026-10-27). What el adds
    (the legend, the same-wall question, the files put back) goes between them. A one-line refusal is the reason and the
    door at once, so it comes first and has no legend; a `tail -1` reader met that door on the first hit, and on the
    same wall again it reads the question instead (pm-haiku-9: the question set above the line was all a `head -1`
    reader saw)."""
    head, *rest = f"el: ERROR [exit {e.code}] {str(e).rstrip()}".split("\n")
    restored = [p for p in restored if not _session_memory(p)]  # el's own memory of the session (its hand, its walls) is no
    # file of the agent's: named, it took the last line from the door (Codex, 2026-12-17: `tail -1` of an F4 refusal read
    # «put back as it was: …/el-hands-…» instead of the reason)
    put_back = ["  put back as it was: " + " · ".join(_shown_word(p) for p in restored)] if restored else []
    gone = [d for d in unmade if not _session_memory(d)]  # folders the command made and the rollback took away again
    if gone:
        put_back.append("  made, then taken away again — none of it is left: " + " · ".join(_shown_word(d) + "/" for d in gone))
    if store.STUCK:  # a write el could not take back: said, never covered by «nothing was written» (the second hand, 2026-11-08)
        put_back.append("  NOT put back — still holds this command's write: " + " · ".join(_shown_word(p) for p in store.STUCK))
    legend = f"  exit {e.code} = {getattr(e, 'meaning', '') or store.EXIT_MEANING.get(e.code, '?')} — `el help errors`"
    # asked of the circling only: the same refusal with its numbers, or its kind within minutes — not the kind met once
    # per item over a long session (the radio with Codex, 2026-11-07: «the same wall 31 times» on the first brief of 330.9)
    again = (f"the same wall {seen.again} times this session with these numbers" if seen and seen.exact else
             f"the same kind of wall {seen.again} times in {store.WALL_RECENT_MIN} minutes" if seen else "")
    if seen and seen.total > seen.again:
        again += f" ({seen.total} this session, other numbers too)"
    wall = ([f"  {again} — did this refusal tell you how to get through? If you are "
             f"guessing, that is el's defect, not yours: el feedback --wall --expected \"what the refusal should have "
             f"said\" (el writes what it printed and the commands)"] if seen and seen.again >= 2 else [])
    if e.recovery:
        return [head, legend, *wall, *rest, *put_back, f"  recovery: {e.recovery}"]
    if not rest:
        return [head, *put_back, *wall] + ([] if NAMES_A_COMMAND.search(head) else [legend])
    # the message's own last line ends the refusal, a command or not: the legend under it was all a `tail -1` reader met
    # (a live wall report, 2026-10-27: «phase plan answered only `exit 3 = rule violation, nothing was written`» — the limit
    # and the way through stood above it); the legend, a code's meaning, sits after the reason as everywhere else
    return [head, legend, *wall, *rest[:-1], *put_back, rest[-1]]


_shell_word = commands.shell_word  # one owner of «a word of a call as one shell line» (the report doors and the wall)


def _session_memory(path: Path) -> bool:
    """A file of el's own session memory — one this command wrote as such (store.remember(…, memory=True): the writer
    says it) — or that memory's folder, made on the way. Never told by place or by a name's shape (Codex, rounds 5, 12,
    13, 14: a folder under the project root, a root case beside `.cases/`, «release-sign/», «000…-asks/» were each
    hidden as memory)."""
    try:
        real = Path(os.path.realpath(path))
    except (OSError, ValueError):
        return False
    if real in store.MEMORY:
        return True
    base = store._hands_base()
    if base is None:
        return False
    try:
        home = Path(os.path.realpath(base))
    except (OSError, ValueError):
        return False
    return real == home or real in home.parents


def _shown_word(path: Path) -> str:
    """A path in a refusal line as one line — a control character, a line separator or an odd byte in its name written
    the shell's way (Codex, rounds 10 and 12: line breaks and U+2028 in a folder's name split the rollback line)."""
    text = _shown(path)
    return text if not any(ord(c) < 32 or ord(c) == 127 or 0xDC80 <= ord(c) <= 0xDCFF or c in "\u0085\u2028\u2029"
                           for c in text) else _shell_word(text)


def _shown(path: Path) -> str:
    try:
        return path.resolve().relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        return str(path)


def _git_top(start: Path) -> Optional[Path]:
    """The nearest folder at or above `start` that holds a git repository (`.git`, a folder or a worktree's file) — the
    project a bare `el onboarding` writes into when no `.cases/` exists yet; None when there is none."""
    for d in (start, *start.parents):
        if (d / ".git").exists():
            return d
    return None


def _shown_dir(d: Path) -> str:
    """A folder as a person reads it: from the home folder when it is under it."""
    try:
        return "~/" + d.resolve().relative_to(Path.home().resolve()).as_posix()
    except ValueError:
        return str(d)


def _root_or_create() -> Path:
    try:
        return store.find_root()
    except StoreError:
        root = Path.cwd() / store.CASES_DIR
        store.make_dirs(root)  # a refused first case leaves no empty `.cases/` behind (the second hand, 2026-11-08)
        return root


def _carry_to(lines: List[str], name: str) -> List[str]:
    """Every el command in `lines` names the case `name` — the doors of a case this session's bare commands do not reach."""
    return [ln if isinstance(ln, commands.Stored) else commands.carry_case(ln, name, [], _is_command) for ln in lines]


def _read_given_file(name: str, case: Path) -> str:
    """The file `--file` names, read from where el runs — a refusal with the path that works, never a traceback (the second
    hand, round 15: Order's printed `el readme --file README.md` died from the project root)."""
    readme = shlex.quote(os.path.relpath(store.file_path(case, "README.md"), os.getcwd()))
    try:
        return Path(name).read_text(encoding="utf-8")
    except FileNotFoundError:
        raise StoreError(f"no file {name} from here ({os.getcwd()}) — a path is read from where el runs; this case's README "
                         f"is {readme}: el readme --file {readme}", 2) from None
    except IsADirectoryError:
        raise StoreError(f"{name} is a folder — --file takes a file: el readme --file {readme}", 2) from None
    except UnicodeDecodeError as e:
        raise StoreError(f"{name} is not UTF-8 text (byte {e.start}) — el reads UTF-8 only", 2) from None
    except OSError as e:
        raise StoreError(f"cannot read {name}: {e.strerror}", 4) from None


def _first_onboarding(project: Path) -> List[str]:
    """The block written at the first case — the agent's file learns the rhythm. A convenience beside the work, never the
    work: where the system denies it (the second hand, 2026-11-08: AGENTS.md a link into a protected folder refused the
    whole first case and left an empty `.cases/`), the case stands and el says what it did not write."""
    try:
        return onboarding.write(project)
    except StoreError:
        store.LAST_DENIED = None  # taken on purpose: the case stands, the line below says what was not written
        return [f"onboarding block not written — {', '.join(store.READ_ONLY_FILES) or 'the agent file'}: {store.READ_ONLY}; "
                f"the case stands — where el may write that file: el onboarding"]


def main():  # pragma: no cover
    sys.exit(run())
