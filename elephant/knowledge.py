"""Knowledge doses for `el help <topic>` — the manual lives inside the tool.

Each topic is one screen the agent opens at the moment of need, instead of reading everything
up front. Sourced from .cases/RULES.md of the elephant-cli repo; keep both in sync when rules change.
"""

EXEMPLAR = """a well-led item looks like this — pockets in the owner's words, the proof promised before the work (el help practice):
  - [ ] 1.2 choose the database
    - why: the data model, the migrations and the cost for years depend on it
    - note: find out the volumes, the cost, the migration path, how many environments we keep
    - note: the numbers come from [Menuka](../people/menuka-perera.md) — read her card before the call
    - expect: the chosen DB with its case [file: docs/db-choice.md] · load on a prototype [run: k6 → p95] · budget and horizon [owner]"""

# The block an agent's instruction file carries (CLAUDE.md · AGENTS.md · GEMINI.md) — one source: `el onboarding` writes it
# between marks with a fingerprint, the entry keeps it fresh, ONBOARDING.md shows the same text (a test holds them equal).
# The owner's word, 2026-09-25: a strong push is not a long one — why, the rhythm in three moments, one IMPORTANT line.
# The owner's word, 2026-10-06: the report reflex — el cannot see its own defect, so it cannot say so in the moment; the
# agent that hits the wall is the only sensor, and the permission to report unasked is given here, before el speaks.
# The owner's word, 2026-12-09: he names places by voice («look in howto», «in people», «someday») before el runs —
# el never hears him, so the words that map to .cases/ · people · .howto/ · .someday/ live here.
# The owner's word, 2026-12-21: «it works, but sometimes I have to say all this» — he asks what is left instead of reading
# TODO, and repeats «write it down», «we settled this», «close it». Said in chat before any call of el, they live here too.
ONBOARDING_BLOCK = """## Elephant — память работы в `.cases/`

Ты начинаешь без памяти, и следующий агент начнёт так же — у него будет только `el`. Чего нет в `el` — сделанного, решений, причин, — для него не существует. Форму держит `el`: порядок, отказы, подсказки; содержание — ты.

**Начало — `el`.** Первая строка `thread:` — цель → фаза → пункт → шаг. Перескажи владельцу не его словами: что из этого следует, чего он не сказал (помечай «вывожу»), что спросишь. Его же слова в ответ — эхо, а не понимание.

**Места — словами владельца.** Он говорит голосом и коротко; слово о месте — адрес, в любом написании распознавания: «el cases», «дела» — `.cases/` (начни с `el`, все дела — `el case list`) · «people», «люди» — `.cases/people/`, карточка на человека (`el help people`) · «howto», «как это делается» — `.howto/`, рецепт задачи · «someday», «идеи на потом» — `.someday/` (`el someday`). «Посмотри в howto, как это делается» — открой рецепт и иди по нему, не придумывай заново.

**Его слова — что сделать.** В TODO он может и не смотреть: он спрашивает тебя. «Что осталось», «где мы» → `el` и `el todo`, ответ списком: что за ним, что сделаешь ты, что ждёт даты или людей, — словами дела, без номеров; сказал «сделал» — отметь пункт и покажи, что осталось. «Запиши», «чтобы не потерялось» → сразу в дело, и скажи куда. Сказал, как работать впредь («всегда», «в следующий раз», «так не делай»), — это правило, запиши его без просьбы: `el readme add context "rule: …"`, а для всего проекта — в этот файл, вне меток `el`; прежнее правило об этом же замени, второе рядом не пиши. Прежде чем спросить его, поищи ответ из корня проекта — `grep -ril "<слово>" .cases .howto`; решённое не спрашивай заново. «Закрывай», «на сегодня всё» → «Конец» ниже, и списком — что ждёт его дальше.

**Работа — пункт за пунктом.** **IMPORTANT: закончил пункт — сразу `el todo done N.M <вид> "что вышло"`, не в конце сессии** (вид — `file:путь` · `ref:след` · `run:"команда → исход"` · `owner`). Решение — `el log DECISION "что · вместо чего · почему"`. `.howto/` — что здесь уже умеют, по рецепту на задачу: берёшься за задачу — открой её рецепт, упёрся — `grep -ril "<слова ошибки>" .howto/`; решил новое — `el log PROBLEM` и рецепт `.howto/<глагол>.md` с первой строкой `when: <слова беды>`, чтобы следующий не решал заново. Не для этой фазы — `el todo add later "…"`.

**`el` подвёл — отзыв сразу, не спрашивая.** Отказал там, где работа права; строка без честной починки или врёт; пришлось обойти `el` или гадать — прервись и запиши `el feedback "…"`, пока точный вывод перед глазами (форма — `el help feedback`), и работай дальше обходом. Разрешения не нужно; в конце скажи владельцу, что отзыв лежит.

**Конец — снова `el`.** Order чист, State правдив: `el readme set next "…"`, а если всё верно — `el readme touch`. Сделанное принимает другая рука — свежая сессия или субагент с чистым контекстом: `el todo brief N.M` печатает ему задание; `[/]` в TODO — сделано, ждёт приёмки. `[/]` прошлой сессии принимаешь ты — для неё ты вторая рука: перезапусти каждое `run:` и принеси, что вышло сейчас — `el todo accept N.M --by <ты> --run "команда → исход" "…"`.

README, TODO, JOURNAL — только через `el`: правку руками ловит отпечаток. Строки `hint:` и `Order` — команды тебе, с номером: сделай или скажи, почему нет. Знание дозами: `el help start`, потом `el help <тема>`.

Нет `el` → `git clone https://github.com/MykhailoDmytriakha/elephant-cli`, затем `./elephant-cli/install.sh`."""

ONBOARDING = """start here — no `.cases/` from this folder upwards
  el case new "name" --goal "goal in the owner's words"        a case folder under .cases/
  el case new --root "name" --goal "…"                          or: this folder IS the project (root mode)
then: `el` shows where the case stands · `el help start` — how a day goes · `el help where` — what goes where"""


def onboarding_start(here) -> str:
    """The start-here dose for this folder: root mode writes README.md here, so a folder with its own README.md is not
    offered it (the polygon, 2026-10-07: Haiku took the advice and walked into the next refusal)."""
    if (here / "README.md").exists():
        return "\n".join(ln for ln in ONBOARDING.split("\n") if "--root" not in ln)
    return ONBOARDING

TOPICS = {
    "philosophy": """philosophy — why Elephant exists and what every change and every report is weighed against
(the owner's word; the tool carries it to every machine it runs on — a report written in these words is fixed in one pass)

What it is: the memory of WORK, not of text. Work is done by agents with no memory between sessions, and everything given
them instead of memory grew until nobody read it. A case is a folder: a goal in the owner's words, the now (README), the
plan (TODO), the history (JOURNAL) — and the TOOL keeps their shape, not the agent's discipline. Success: any agent on any
machine enters a case in one screen and continues instead of starting over; the owner opens README and TODO and sees where
the work stands, without being in the session.

Proof from the bottom up (the blueprint of a formal proof: a statement is proved when every statement it imports is):
work is one tree — case · phase · item (an item may hold sub-items, one level down), one node shape at every size. A
leaf ends one of two ways: done with evidence someone other than the writer can check, or cancelled with a reason. A
parent never types its own status — it is assembled from its children. The tool is the auditor at every step: a crooked
step is refused with the command that does it right; an unclear one is an Order line with its fix. Structure does what
intelligence alone does not: many agents, one work. The tool checks structure and freshness; the truth is the owner's —
so the top of the tree, the owner's goal, is closed by the owner's word, not by the fastest agent.

Every report and every change is weighed against four holes — name the one you see:
- proof from the bottom up — something ended below and is not visible above, or there is no legal move up
- the tool keeps the order — the order of the work is held by the agent's discipline, not by the tool
- the record does not lie — a line says more or less than is true: «done» on the cancelled, a cut text, a dead pointer
- knowledge in doses — the agent does not get what it needs at the moment it needs it

The principles a fix is held to:
- the tool keeps the form, the agent the content; a limit is a refusal, and its number comes from a live case
- every printed line resolves and has an honest fix — a line closable only by spoiling good work teaches to skip it
- every record has an edit through the same door (edit · touch · plan again · reopen · relink · cancel)
- rendered, not written: nothing about children is typed at the parent; a rendered line is whole, never counted, never cut
- refuse the structure, show the content: the tool cannot judge meaning — it names it and gives the ways out
- a rule lives at the write door: it holds the record written now, never the history (the phase you work in IS the door)
- evidence is a thing, not a phrase: a file anyone opens · a trace a person checks · a run a machine repeats · the owner's word
- an action is not an event: the journal grows only from what changes the next reader's knowledge
- two ends for every branch — done with evidence or cancelled with a reason — and a way back with a reason (reopen)
- instructions do not retell the tool: knowledge lives in `el help`, a project carries one short block (el onboarding)
- the system grows only from live use: a report from a real case → a principle → a change → a measurement → a test;
  the agent that hit the wall writes the report itself, at once and unasked — it is the only one who saw it

Rules and life (the owner's word, 2026-09-29): sometimes you hold to the rule, sometimes to life, and the two do not always
agree. The tool never pretends they do: every rule has a legal way out for life — the owner's word, a cancel with a reason,
a phase out of turn with its reason — and the record says which one was held, at every level it rises to. A rule with no
way out teaches to fake; a way out with no trace dissolves the rule. Life that hits the same rule again and again changes
the rule — by a measurement from a live case, not by a complaint. And the tool does not get stuck inside its own rules
(the owner's word, 2026-10-07): when the way agents actually work shows a better form, the form follows the reality —
a fresh agent run session after session on a real case is such a measurement.

The tool sees its own walls (the owner's word, 2026-10-07: «not one report means the self-repair loop does not work»):
el keeps the session's refusals and, at the moment it sees a wall itself — the same refusal again, the end of a session
with refusals in it — asks for one line, what the agent expected; the refusal, the exit code and the commands it writes
itself. el sees the wall, only the agent sees whether the work was right; the honest path must be the cheapest, or the
agent tells the owner and el never learns.

A report is not a spec: it is weighed against these, and the fix goes to the hole, not to the symptom — sometimes as an
honest alternative to what was asked. Decided not to do: an external database or JSONL as the source of truth · hidden
node ids in TODO · reading dates or dependencies out of free text · deleting files by the tool · reminders before a live
check · a second copy of the stamp.""",

    "model": """the model — work is a graph the tool can check (F18–F21; concept of 2026-09-04)
- one node shape at three sizes: case · phase · item. Each has a statement (Context / `goal:` /
  the item text), a status the tool computes, evidence when done, and edges to other nodes. An item
  carries its pockets under it (F22): `why:` — what it is for, `note:`… — what to know, `result:` +
  proof lines — what came out (Prove2Me: statement, description, proof — separate lines, one node).
  An item may hold sub-items N.M.K one level down (F25) — the same node again, the item assembled from them
  as a phase from its items; deeper is a nested case.
- the collapsed line: what a node looks like at its parent is RENDERED from the node's own
  header, never typed — a file's line from `summary:`, a phase line from `goal:` or `result:`
  (plus the path to its file), a nested case's line from its README (progress · next · closed).
  Links, `progress:`, `last:`, `as of:` and the `cases:` block are Elephant's: edit the source, not the line.
- edges: uses = `[name](path)` in an item, phase file or decision (a bare `docs/x.md` counts too) ·
  after = `— after: N.M, case` (F19) · child = nested case, phase file · evidence = `done` → RESULT
  with a KIND: file · ref · run · owner (`el help evidence`) — the tick, the kind and the RESULT are one write.
- two ends for every node (F20): done with what came out, or cancelled with a reason —
  `el todo cancel` · `el phase cancel` · `el case cancel`. A parent closes only when every
  child ended: an open item holds its phase, an open phase holds its case, a BROKEN child its parent.
  The other direction is shown, not forced: every item of a phase ended → Order says close it or
  add what is missing — the owner decides, the tool names the moment. Phases are one pipeline
  (in order, one in flight); work on its own clock is a nested case (`el spawn`), one line at the parent.
- computed on entry: `dates:` (due today · overdue · deadline), `unblocked:` (open items whose
  blockers are done), and the Order block — what is out of place plus the command that fixes it.
  Nothing in the work points at a file → it is named (F21): link it, park it in archive/, delete it.
- refused (exit 3/4): grammar and stamps, dead links in README/TODO, dependency cycles, dropping
  what others wait for, closing over open children, done without a kind or an outcome. Shown, never
  refused: summaries, duplicates, budgets, unreferenced files, blind items, items ticked before the
  kinds existed (`untyped` in the `evidence:` count). The tool checks structure; the owner checks truth.
- the machine (F23, F24; the owner's word, 2026-09-25): one course at three sizes — proposed (the general list,
  `el help later`) → agreed (`phase agree`) → in work → done → accepted or returned (`el help acceptance`) →
  closed; from any state, cancelled with a reason. Three roles: the owner sets the direction and agrees the scope,
  the agent decomposes and delivers, el keeps the order — and what one hand did, a fresh session accepts. The entry
  opens with `thread:` — goal → phase → item (why) → first: the Order debt it has not named → next: what is
  subordinate to what, and one direction: a debt below is a step of the thread, not a second voice. A `next:` written
  before work that landed since carries its age beside it — «next, written before 16 RESULT (as of …)» — and the door:
  your words, el does not judge them; it says how old they are.""",

    "start": """a day with el
1. `el` (or `el status`) — prints the case in hand, what to do now first: `thread:`, the counts (`dates:`,
   `unblocked:`, `acceptance:` …), the `## Order` block — what is out of order and the command that fixes each
   line — and a `hint:`; then, under a mark line, the case on disk: README (the "now"), TODO (phases), journal
   headlines. The head is what to read even when the screen is cut. `thread:` says what is subordinate to what. Then retell it to the owner — not in the owner's words:
   where the case stands, the next step, what follows from it that nobody said (marked as your inference) and
   what you would ask; words that repeat the owner's words prove nothing (el help practice: RETELLING) — then go. How the whole
   thing fits together: `el help model`. The line under Order may be a `hint:` — el saw something in the case you
   can do better; do it, or say why not. Every 10 el calls of a session the next command on the case adds two
   `recite` lines — where you stand, and what is not ticked since your last done (EL_RECITE=0 switches it off). How strong agents lead a case: `el help practice`.
2. Work as usual. When something is worth remembering — `el log <TYPE> "…"`. Commands that depend on each other in
   one shell call go with `&&` — no `|` between them (a pipe hides el's exit code): a refused `phase open` then
   stops the adds behind it, instead of each one failing on the phase that was never made.
3. Every new file in docs/ research/ … starts with `summary: <one line>` right under its title —
   README Links is rendered from those lines, so the map never rots (F14).
4. .howto/ is what this project already knows how to do, one recipe per task — the `howto:` line of the entry names
   them: taking a task, open its recipe first. Stuck? grep -ril "<error words>" .howto/ — maybe it is solved.
   Solved a problem yourself → `el log PROBLEM "problem → root cause → fix"` AND write a recipe
   file into .howto/ (first line `when: <error words>`). The phase close asks for it anyway: a PROBLEM of the phase
   no recipe answers → `--howto .howto/<verb>.md` or `--howto "none: why"` (el help phases).
5. Finished a piece → `el todo done N.M <kind> "what came out"` — the kind of evidence first:
   file:<path> · ref:<trace> · run:"<command → outcome>" · owner (`el help evidence`); not needed after all → `el todo cancel N.M "why"`;
   a phase → `el help phases`; the case → `el done "…"`. Done by you is accepted by another hand: `el todo brief N.M`
   prints the prompt for a fresh session (`el help acceptance`). Not for this phase → `el todo add later "…"` (`el help later`).
6. Before you stop: `el` again — if Order says "State is behind", read State: something changed →
   `el readme set next "…"`; still true as it stands → `el readme touch`. The next session
   starts from that line.
7. An old case? Its closed phases are history — leave them. The phase you work in is held to the
   current form: Order names what it lacks (a promise in the goal, expect on items, a kind on ticks).
8. Never edit README.md / TODO.md / JOURNAL.md by hand — Elephant is the only write door; hand edits
   are detected by the stamp and moved aside.
9. The Elephant block in CLAUDE.md / AGENTS.md is el's: `el onboarding` writes it where your agent reads, `el` keeps it
   current after every update (el help onboarding).""",

    "order": """order — the case keeps itself tidy (F14, F15, S5, P12)
Every `el` entry ends with `## Order`: each line = one thing out of place + the command that fixes it.
Many of one kind are one line with a count on the entry; `el order`, asked for, names each file (2026-11-06).
The entry (and a bare `el readme`, and the recitation) checks the files the work in flight touched — arrived or changed
since the phase in flight opened; the files from before it are history, counted in one line and not reproached: raw logs,
old runs and accepted proofs kept on purpose are not asked to change. `el order` and `el check` look at every file.
- a `summary:` over 150 chars → rephrase line 2 of each file, one by one — a script that cuts them loses the claim.
  A file that is a proof of a done item with its version is left out on purpose and the line says so: an edit would
  change the version an acceptance stands on.
- `next:` that names only steps that are over (their items done, their phase closed — a close that resumed another phase
  leaves it behind) → el names it, never rewrites it: el readme set next "…".
- files without `summary:` → add `summary: one line` as line 2 of the file (under its title);
  descriptions already written in README Links → `el order --adopt` moves them into the files
  (markdown only — a file with no body keeps its description in the Links line). A proof of a done item with its version:
  describe it in Links, and `--adopt` writes line 2 and keeps the version — an edit by hand changes the version an
  acceptance stands on. A proof of a closed phase is history: left as it is, by Order and by `--adopt`. The Order line
  names the door each file has.
- folder without a description → `el readme add links "docs/ — что здесь"` (the folder line is
  yours; the file lines under it are rendered by el from the summaries).
- two files sharing their text (≥ 50 % of the smaller one's phrasing appears verbatim in the other)
  → relate them: link one from the other, saying in words how it differs; or merge. Shared vocabulary is not shared text: two
  documents on one subject share the names and dates and stay two documents.
- a file over 24 KB of markdown → split by summary or trim. There is no folder total: a byte
  count cannot tell deliverables from water.
- State is behind → RESULT/PHASE events were logged after `as of` → read State: `el readme set
  next "…"` when something changed, `el readme touch` when it is still true (moves `as of` only).
- broken link(s) → the target is gone from where the link says (README, TODO, journal, phase files,
  documents) → moved with `el mv` links follow by themselves; moved without el → `el relink
  old new` rewrites every link, the journal included; gone for good, or an example written as a
  link → `el relink old none` turns those links into literal text (the words stay, the claim of
  a file goes) — a dead link outside the project too (a temporary folder): retiring writes no file
  there. In the journal only file-looking targets count (`docs/x.md`, not `path`). Every door reads
  a link the same way: `<path with a space>`, a title after the path (`docs/x.md "caption"`), a
  reference definition on its own line (`[label]: docs/x.md`), an image inside a link and el's own
  `[a b.md](ev/a b.md)`; words in brackets (`[note](see below)`) are no link. Give relink the target as
  Order prints it — from the document it is written in. A name el cannot read back in a link — a `[`,
  `]`, `<`, `>`, a backtick, a line break or a tab, two spaces in a row, a parenthesis that pairs with none, a spaced name with no
  folder and no extension, a name read as an address (`http:x`) — is refused by `done`, and by `mv`
  and `relink` of a proof, before anything is written, with the rename that reads back; a definition
  moved onto a name with a space is written `[label]: <path>`.
  A link may name a file of the project outside the case (`../../.howto/x.md`): give relink the path as Order
  prints it; read two ways that both have links, it asks for the absolute path rather than guess. A line cited
  after the path — `file.py:514`, `:12-30`, `#L514` — and CommonMark's `<path>` point at the file: live while it
  is there, and `el mv` carries the tail and the form along.
- a file nothing in the work points at (F21) → link it from an item, a phase file or a decision
  (RESULT/DECISION evidence counts, the rendered index and plain journal chatter do not), park it
  in archive/ (`el mv`), or delete it. Shown, never deleted by el. archive/ is parking, like legacy/: what lies
  there is checked by nothing (summary, copies, the folder's description) — a proof parked there keeps its version.
- an item after something gone (cancelled or dropped) → `el todo after N.M <refs|none>` or cancel it.
- a phase whose every item ended → close it (`el phase close N "…"`) or add what is still missing
  (`el todo add N "…"`); the line names what the close needs first (RESULT, reflect:, align: —
  `el log --phase N …`). A phase with no items says nothing. Shown until the phase ends (F20).
Nothing here is refused (Elephant does not write those files); it is shown on every entry until fixed.
Why: a limit on README alone pushed the water one layer down — new files were cheap, merging never
happened. Now the lower layer is visible from the top, and the top is rendered from it.""",

    "files": """three files per case + folders by content
- README.md — the "now": Context (goal in the owner's words) · State (progress, last result, next
  step, what we wait for) · Decisions · Problems (open only) · Links. Always current, stale lines
  are removed, not kept. Written via `el readme`.
- TODO.md — phases only: `- [ ] N Name` with items `N.M`; a closed phase collapses to one summary
  line. Written via `el todo` / `el phase`. An item's number is for life: drop and move never
  renumber (move puts N.M before N.K, or `last`), a new item takes the next free number — so a
  batch of commands aimed at numbers you just read stays correct; gaps in the numbers are normal.
- JOURNAL.md — history, newest on top, a report for the owner who was not in the session. Written
  via `el log`.
- Everything else lives in folders by KIND of content: phases/ research/ scripts/ docs/ logs/
  meetings/ data/ … (English lowercase names, created with their first file). Each .md file there
  starts with `summary: <one line>` under its title (F14); README Links is rendered by el: your
  folder line (`- docs/ — что здесь`) with the files nested under it, described by their summaries.
  Sub-folders (docs/notes/ …) render one level deeper, each file by its own summary; their line
  `- docs/notes/ — …` is yours and optional. A file that is not .md (pdf, html, png, a script) has
  no body to read: describe it with a Links line — `el readme add links "docs/council/send.html —
  what it is"` — and it renders as a link among the folder's documents; undescribed ones stay
  folded into one `other:` line. A link to a folder (a dependency tree, a shared stand) is one name
  in `other:` — el never walks behind it; so is a sub-folder tree with no document and nothing
  described in it (a copied stand, an export): documents are drawn at any depth, material is named.
  A line you wrote for a file Elephant does not render (outside the content folders) stays as
  written — nothing in Links is dropped silently.
  A document is one question per file, and the answer first: the line under `summary:` (or the first
  paragraph) says the conclusion, the breakdown follows — the owner reads the Links line, then the top of
  the file, and should not scroll for the answer. Two questions in one file dilute the summary and bury
  both answers: make it two files (feedback 2026-09-16: «why-x-and-router-flow.md»).
  Recipes are NOT per-case: they go to the project-root .howto/.
- README State carries lines el owns: `progress:` (from TODO), `last:` (newest RESULT),
  `as of:` (the journal entry State was last rewritten against, S5), `ждёт: [<case>](…)` (a nested case a phase
  waits for, F6). Yours: next, ждёт, due …
  — `el readme set <prefix> "…"` sets one, `el readme set <prefix> ""` (or `el readme drop state
  <prefix>`) removes it once it stops being true; a stale State line is a lie the owner reads.
  Other sections are ordered lists: `el readme add <section> "line"` · `el readme edit <section>
  <k> "line"` · `el readme drop <section> <k>` — the whole story: `el help readme`.
- Exactly five sections (F1): a topic of your project (a budget, a roster) is a State line
  (`- budget: …`), or a file with `summary:` — its line lands in Links by itself.""",

    "readme": """readme — one line at a time; the whole file rarely
README is the map of the case — what the owner and the next agent read first (the polygon, 2026-10-29: on the first
screen the path, the owner line and a counted progress answered the owner's questions +0.60 of 5 better):
- the path — `## Path` right after Context: a few big strokes of what the case went through, each «Name — what became
  true», and the phases standing on it: `el readme add path "Prices — every good has a checked price" --phases 3,4,6-9`
  · new words: `el readme edit path 2 "…"` (a new name takes its phases along) · more phases onto it: `el readme edit
  path 2 --phases 10` · `el readme drop path 2`. Group by meaning, not by time; up to about seven strokes, however many
  phases. At a close: `el phase close N "…" --path K` (K — the line's position or name); a closed phase on no line is
  named in Order. el draws on each line how many phases stand on it and links to them (the first, «…», the last two),
  the phase in flight (`▶ now:`) and how many closed phases the path holds; each phase keeps its place as `path:` in
  its own file, under `result:`.
- what waits for the owner — two lines right under `opened:`, where the owner looks first. el draws its own from the
  structure, at the write that changes it: `waits for the owner:` — the scope of a running phase (only his words agree
  it), the word that closes a ready case, done items for a second hand (a fresh session or his word). What only you
  know — a question, a decision, a check only he can make — is your line: `el readme set owner "…"` («nothing» when
  nothing); el asks for it at `set next`; a closed or cancelled case takes both down.
- State lines go by prefix: `el readme set next "…"` sets or creates `- next: …` (a new case starts with el's own
  «next: open phase 1»; `phase open` takes it down — your next step is yours to write); `set <prefix> ""`
  (or `drop state <prefix>`) removes it. `progress:` / `last:` / `as of:` are Elephant's — derived on
  every write, refused to set or drop.
- the other sections are ordered lists addressed by position (1 = first bullet):
  `el readme add decisions "2026-09-05 · X over Y — why"` (to the end) ·
  `el readme edit decisions 3 "new text"` (in place, order kept) · `el readme drop decisions 3`.
  Plain lines (no `- `) are a paragraph, not a list — no position reaches them: the first of Context is the case goal,
  `el readme edit context goal "…"`; the others only a whole rewrite (`el readme --file <a copy of README.md>`). A line
  that changes on its own is a bullet: `el readme add context "…"`, then edit/drop k. Words where k goes
  (`el readme drop context "knowledge:"`) are refused with the lines numbered and the command for the one they begin.
- a link in a README line is read from the case, where README lives and the owner clicks: `[x](docs/x.md)`; one typed
  from the project root (`.cases/<case>/docs/x.md`, `src/app.py`) is rewritten to the case and said; one that leads
  nowhere is refused before the write — `check` would call it a broken link (F16).
  Sections: Context · Path (when it has a line) · State · Decisions · Problems · Links (your folder lines; file lines are
  rendered).
  Drawn by el, never typed: State `opened:` (when and with which goal the case began), `progress:` (past twelve phases
  the ended ones as a count, the living ones by name), `last:`, `as of:`,
  `ready:`/`closed:`; under your Decisions lines the five newest decisions of the journal (`el log DECISION`), dated,
  under «from the journal — history, not the case's rules»; a rule that holds from now on is your own Decisions line.
  A decision that turned out wrong is corrected where it lives: `el log DECISION "what is true" --corrects "words of the
  old one"` — el names the old one at the front of the new — a quote and its place in the journal («поправка к «…» (date time ·
  pN, событие k): …»), README shows the correction,
  the journal keeps both. A result or a problem that turned out wrong is corrected the same way — `el log RESULT "what
  came out" --corrects "words of the old one"` (PROBLEM alike); when the old one is an item's result (`1.1: …`), the
  correction names the item first, the journal keeps both and `last:` says the new words — the item's own line in
  TODO is changed by its own door, which el prints with your new words in it: `el todo done 1.1 <its proof> "…"`.
  A typo, not a wrong result: `el todo done N.M <a
  proof it has> "the right words"` restates it without an event. A drawn line edited by hand is kept as your own line, and
  el says so — the journal still reads the old way until a correction says otherwise.
- `set` writes State only: a prefix that names a line of another section is refused with the
  edit command for that line — it never quietly opens a second line in State.
- Order says «State is behind»: RESULT/PHASE events landed after `as of`, or el's own decisions that change the work
  (an item accepted, sent back, cancelled). Read State: something changed → `el readme set next "…"`; still true as it
  stands → `el readme touch` (moves the anchor only). Only these two read State whole and put `as of` on the newest
  journal entry; another State line set (`owner`, your own prefixes) is that line, and the anchor stays. el cannot
  tell truth, only freshness — the thread and the recitation say it beside `next:`, the line it is about.
- `el readme --file README.md` rewrites the whole file — rare; el re-renders what it owns.
  Bare `el readme` (nothing piped) prints the entry's head — thread, counts, Order, hint — then the README and these
  doors; it writes nothing. A stdin left open and empty is not a write: after half a second it is a question.
- text with `$` (sums): single quotes — inside double quotes the shell eats `$150` and el refuses
  the trace it leaves (a double space, an orphan `.72`) rather than record a hole.""",

    "journal": """journal events — `el log <TYPE> "text"` (a bare `el log` shows the newest entries)
Types: PHASE (phase opened/closed, with outcome) · DECISION (chose X over Y, why) ·
PROBLEM (problem → root cause → fix) · RESULT (measurement, number, verdict — in plain words).
- An event is something that changes what the next reader should know. Actions (read a file, ran
  a command, edited a line, moved a TODO item) are NOT events — git holds those; el itself
  writes none since 0.9 (a decision behind an edit → `el log DECISION` yourself).
- Every phase needs at least one RESULT before it can close.
- No open phase? The entry lands in p0 — the case-level lane (gathering info, talking it over).
- `--phase p1`, `--phase 1` or a unique phase name select the phase explicitly. Without it the event goes
  to the phase whose items the text names (`RESULT "2.3: …"` → p2, said in the output); items of several
  phases or none → the phase in flight. A version like `1.20.0` is not an item.
- Long text is split automatically into a headline + body lines; keep headlines meaningful.
  Your own line breaks are kept: each line after the first becomes a body line (up to 5) — fields
  written one per line stay one per line. A link is never cut: a long one stands whole on a body
  line of its own (a link el cut before 1.68.0 is read whole and written whole at the next write).
- An event is not editable afterwards — so a text with a trace of a shell substitution is refused
  (inside double quotes `$150` leaves a double space, `$12.34` an orphan `.34`, `$2–2,5` a dash
  glued to `2,5`): write sums in single quotes; a negative number takes the minus sign −2.
- A link in an event points at a file; the file moved without `el mv` → `el relink old new`
  rewrites the journal through the stamp door (Order names such links); gone for good, or the link
  was an example → `el relink old none` makes it literal text. Examples: write them in backticks.
  A headline the new path pushes past 200 sends its tail into the body — the words stay. A link's
  name that spells the file (its file name, as `done` writes it, or its path) follows the file.""",

    "todo": """todo items — `el todo <action> N.M …` (a bare `el todo` shows the plan of the case in hand)
- `el todo add N "text"` (`--before N.K` puts it in place, not at the end) · `el todo done N.M <kind> "what came out"` · `el todo edit N.M "text"` ·
  `el todo drop N.M` · `el todo hold N.M "waiting for: …"` / `el todo resume N.M` · `el todo cancel N.M "why"` ·
  `el todo due N.M YYYY-MM-DD` · `el todo after N.M "N.K, case"` · `el todo move N.M N.K|last|K`.
- done needs the KIND of its evidence and what came out (F20): `el todo done 2.4 file:evidence/receipt.pdf "fee paid"`
  — kinds: file:<path> · ref:<trace> · run:"<command → outcome>" · owner, several at once when the proof is several
  things; the journal gets `RESULT · N.M: file [receipt.pdf](…) — fee paid` and under the TODO line el writes
  `result: fee paid` with one proof line per kind. A second done on a done item ADDS a proof and keeps the result: words
  with a NEW proof say what that proof shows — a RESULT of it in the journal; words with no new proof restate the result;
  a file of the case in a new version is a new claim and writes a RESULT — the same outcome? the same words. Who checks
  each kind: `el help evidence`.
  The words are for the owner who was not in the session — what came out for the item, in plain terms, answering
  its `why:`; a commit hash, a function name, an operator is a trace, and a trace is proof (ref:<hash> · file:<source>),
  not the words (el warns when the words read like a code trace).
  Nothing came out? Then it was not done: `cancel N.M "why"`.
- the plan moves with the work: TODO answers the owner's «what is left», and a result logged beside it (`el log RESULT` naming
  no item) moves nothing there. An item that ended → `done` (it writes the RESULT: no second `el log`) · a step of it
  the owner should see → `el todo note N.M "…"` · a step with its own proof → a sub-item `el todo add N.M "…"`, then
  `done` it · a step with its own clock → `el spawn`. el names this at the RESULT (feedback 2026-10-02).
- sub-items N.M.K (F25; feedback and the owner's word, 2026-10-06: a spike's probes and their dead ends stayed in the
  chat, and the owner reads the question with its probes under it): `el todo add 2.3 "probe: the code drops late events"
  --expect "[run: grep …]" --fact "the code drops them"` → `2.3.1`, under 2.3, four spaces in. A sub-item is an item one
  level down — pockets, `done` with its proof and `--fact`, hold, cancel, reopen, accept, show, all by `N.M.K`.
  · a path refuted is DONE with what it proved — `--fact "the code does not drop them"`: the next agent does not try it
    again; a path dropped untried is `cancel 2.3.4 "why"` — `[-]`, it STAYS in sight with its reason, as part of how
    the question was answered (a cancelled item leaves TODO; a cancelled sub-item does not)
  · the item is assembled from its sub-items: `done 2.3` is refused while one is open, `cancel 2.3` ends the open ones
    with the same reason, a sub-item changes its end only after `reopen 2.3`; el draws the tally on the item line
    (`— sub-items: 2 done · 1 cancelled · 1 on hold`) — never typed
  · one level only: no sub-items under a sub-item — work that deep, or on its own clock, is a nested case (`el spawn`)
  · `move 2.3.4 2.3.1` (before) · `move 2.3.4 last` · `move 2.3.4 K` — out from under 2.3 as an item of phase K (a
    probe that grew) · `move 2.3.4 later`; the item moves to another phase with its sub-items
- waiting for the outside — a ticket in another team's queue, an approval, a reply: `el todo hold N.M "waiting for:
  what, whose"` — `[~]`, not ours to do now and not broken; `[ ]` would read «do me now». The reason is required; the
  entry's thread names the wait; it came → `el todo resume N.M`, then do it. Is there a command that tells the wait
  is over (a probe, a status call)? `--check '<command>'` — the next agent comes without memory and tests the wall
  instead of guessing; el never runs it, the thread names it; a hold again keeps it, `--check none` takes it away.
  A wait on an item of this case is
  `el todo after N.M "N.K"` instead — el lifts it by itself when N.K is done. A wait that leaves the phase nothing
  else to do — a check that comes later — is the inspector rule (`el help phases`): an item of the phase where it
  happens, and this phase closes on what it proved.
- a tick taken back: `el todo reopen N.M "why the result no longer holds"` — the item is open
  again (the phase cannot close over it, its dependents are blocked again), the journal gets a
  DECISION and the old RESULT stays as history. `resume` only lifts a hold.
- the second hand (F23): `el todo brief N.M` prints the prompt for a fresh session · its verdict:
  `el todo accept N.M --by codex --run "make test → 12 OK" "what was checked"` (one `--run` per `run:` proof, re-run
  now) or `el todo reopen N.M --by codex --run "make test → 3 fail" "what is wrong"` — el help acceptance. In a case with two hands el renders the
  mark: `[/]` done, awaiting acceptance · `[x]` accepted — the legend under the TODO title says so while one is owed.
- the general list (F24): `el todo add later "…"` → `## Later`, `Lk` · `el todo move Lk N` takes it into a phase ·
  `el todo move N.M later` puts an open item there with its pockets — el help later.
- a block at once: done, reopen and cancel take a range `3.1-3.5`, a list `3.1, 3.4`, or both `3.1-3.3, 3.5` (one phase
  per call) — one journal line names every number, so nothing is reused by mistake.
- numbers are for life: drop, hold and move never renumber; a new item takes the next free number
  above everything still referred to (an `after`, a journal line), gaps are normal. `move N.M N.K`
  puts the item before N.K, `move N.M last` — last; `move N.M K` (a bare phase number) sends it to
  the end of phase K under a new number there, and every `after` pointing at it is rewritten.
- dependencies (F19): end the text with `— after: N.M, N.K, case-name` or `el todo after N.M "…"`
  (`none` clears). Targets must exist, no cycles; an item others wait for cannot be dropped, only
  cancelled — its dependents are then shown as blocked by something gone, with two exits. An item done
  in a closed phase is not gone: the close folds it out of TODO, el reads it back from the phase file —
  the edge is met, `todo show` prints its proofs as the input. On entry
  `unblocked:` lists open items whose blockers are all done (by due date, then position) and
  `blocked:` the rest — candidates, not the owner's `next:`.
- cancel N.M "why" — the item stopped being needed: it leaves TODO and the reason goes to the
  journal as `DECISION · снято …`. Not `done` (that would say it was completed), not `drop`
  (that says nothing).
- dates: end the text with `— due: YYYY-MM-DD` (add/edit) or `el todo due N.M YYYY-MM-DD`
  (`none` clears). The case deadline is a State line: `el readme set due "2026-09-13 · what"`.
  On entry `el` prints `dates: today … · due today · next 7 days · overdue · deadline in N days`;
  an overdue item is an Order line with its three exits: done · due <date> · cancel "why".
- a live project re-cuts itself often: plan the next phase (`el phase plan`), move items across
  phases, cancel what died, move files with `el mv old new` (links follow the file).
- case rule «items link their material» (the owner reads only README and TODO, the work lives in
  documents): `el readme add context "rule: items link their material"`. Then `todo add`/`edit`
  warn when the text has no `[name](docs/file.md)`, and Order names the open items without one.
  Opt-in: a coding case rarely needs a document per item.
- the item's pockets (F22) — lines under the item, in one order, each ≤ 150 visible chars:
  `why:` what it is for (one; `el todo why N.M "…"`, "" removes) · `note:` a constraint, who to call, what to
  bring, a link to the document (several; `el todo note N.M "…"`, `--edit k "…"`, `--drop k`; a list
  `N.M, N.K` puts one note under several items — a problem met in one environment is expected at the
  same step of the next) · `expect:` what done will look like, written BEFORE the work, with the proofs it
  will take in brackets — `[file: docs/x.md] [run: k6 → p95] [owner]` (one line; `el todo expect N.M "…"` replaces it whole); at
  `done` el holds the record to it: `expect: 2 of 3 filled — missing [run: …]` (filled by kind: what a proof
  shows, el does not judge — it does not show the promise? the item is not done: `el todo reopen N.M "why"`) · `result:` + proof lines,
  written by `done` only. `todo add … --why "…" --note "…" --expect "…"` sets them at once. why/note/expect
  are yours and count in the 300 lines; result and proof lines are el's and do not. An accepted item of a running phase
  folds: its why, notes and expect stand in the phase file (`## Accepted items`), TODO keeps the line, the result and the
  fact, `el todo show N.M` shows it whole, a reopen brings them back; items accepted before 1.96.0, and done ones of a case
  with one hand — `el todo fold [N | N.M]`. Each pocket has its own
  command: `el todo edit N.M note "…"` would be the item's new words — el refuses it and names `el todo note`.
- `fact:` — the fifth pocket: what the item is expected to establish (open) or has established (done); `-` says
  none. Every item of a RUNNING phase says what work is expected (`expect:`) — el warns at add and Order names
  the gaps; a fact is expected only where knowledge is the outcome (el help facts).
- cut items by what they leave behind: one outcome with its own proof per item. Two items whose proof is one
  artifact were one item — its steps go to `note:` lines or the phase file; an item that leaves nothing checkable
  is a step of another. el says so when an `expect:` names an artifact another item promised or left.
- `el todo` — the whole plan; `el todo show N` (or `el phase show N`) — one phase: its lines, a closed one with its file.
- `el todo show N.M` — the item's card when you pick it up: its pockets, the proofs of the items it comes after
  (`— after: N.K`, F19) as its inputs, and what it feeds. A chain hands its artifacts forward; a side branch on
  its own clock is a nested case, and `after: <case>` joins it.
""",

    "evidence": """evidence — what `done` stands on (F20; the owner's word, 2026-09-14)
A tick is not a proof. `el todo done N.M <kind> "what came out"` — the kind of evidence comes first,
then the words; the tick, the kind and the RESULT are one write. Four kinds, and who can check each:
- file:<path>                a thing anyone can open — photo, pdf, receipt, letter, screenshot,
                             transcript, export, saved response, or the source file itself when the case
                             drives code. NOT a markdown you wrote in the case about the work: that is your
                             own text with a link on it — el warns, and names the thing behind it (a run,
                             the source or spec file, the saved response). One file proving every item of a
                             phase is a report, not four proofs — el warns at `done` and the Digest counts
                             distinct proofs.
                             The path is read from the case folder first, then from the project root
                             (`file:src/app/parser.ts`); a path that climbs out of the case
                             (`file:../../.howto/x.md`) is taken when it lands inside the project; the tool
                             checks the file is there and writes the link from the case. A file OF THE CASE also gets its version — `· #1a2b3c4d`,
                             the content it was done against (see «version» below). The strongest kind.
                                                          → tail `— file: [receipt.pdf](evidence/receipt.pdf)`
- ref:<trace outside>        a request number, a case number on a portal, a URL, a letter in the
                             mailbox, a commit hash — a person can check it outside the case; the tool checks only
                             that a trace is named. A screenshot or pdf turns a ref into a file; a ref
                             that names a file in reach gets a warning: that is a file, say file:.
                                                          → tail `— ref: R000123-000001`
- run:"<command → outcome>"  a machine check — tests, a build, a measurement; the tool checks the
                             arrow (`->` is fine, el writes →), a repeat is the proof. QUOTE the value:
                             unquoted, the shell reads `>` as a redirection and the outcome lands in a file.
                             The command as it ran — flags and all; what it needs beyond its line (the
                             folder, a setting, the input, a login) goes into a note the brief carries:
                             el todo note N.M 'to re-run: …' — the second hand re-runs from the brief alone.
                                                          → tail `— run: python3 -m unittest → 219 OK`
- owner                      the owner's word — talked and agreed, a meeting without a recording,
                             a rule the owner confirmed. Nothing to check, and it says so honestly.
                             The agent's own word is not a kind: the agent writes the record, so it
                             leaves a file instead.        → tail `— owner`
The list is closed on purpose: a fifth spelling is refused (exit 2) with this list; a kind that is
really missing comes through `el feedback` and, if it is needed, becomes one.
Where it shows (F22, since 1.10.0): under the TODO line of a done item el writes `result: <what came out>`
and one proof line per kind (`- file: [receipt.pdf](evidence/receipt.pdf)` · `- ref: …` · `- run: …` ·
`- owner`) — the tick, the words and the proofs are separate lines, a click away for the owner and outside
the 100-char count; several kinds in one `done` when the proof is several things; a second `done` on a done
item adds a proof (the words stay unless given) and writes no RESULT — the tick is not new; a line added by mistake,
before acceptance: `el todo reopen N.M "which line and why"`, then `done` with the right proofs — nothing accepted is
lost, the reason stays in the journal; a folder is not a file proof — name the one file that shows it (an index of
the outputs), or `run:` for the command that made them; a file of the case in a new
version is a new claim: it asks for words and writes a RESULT — edited only (a summary, a typo)? give the result's own
words again, a note about the edit would stand as the item's outcome. At `phase close` the block travels into the phase file, links
re-based. On entry `evidence: 11 done · file 3 · owner 8 — el checked: file exists, a case file its version · run, ref, owner:
as reported` counts the done items of the open phases and says what el itself verified: a file exists, and a file of the
case is still the version it was done against; a run is as the agent
reported it, nobody repeated it — `check` passing means structure and form, not proof. el never runs a check itself: running it
is the agent's job and the agent's responsibility (the owner's word, 2026-09-22) — el records what was reported.
Version (L8; feedback and the owner's word, 2026-10-02): a path is not the thing that was checked — a note accepted
as version A and then replaced by B kept its `[x]` everywhere. `done` writes the version of a file of the case on its
proof line (`- file: [note.txt](docs/note.txt) · #1a2b3c4d`: 8 hex of the sha256 of its content; a line ending is not
content). In a phase not closed yet a proof whose file changed since (or can no longer be read) is said by `todo show`, `brief`, the entry (Order, and
`acceptance: … · 1 on a version since changed`), `el facts` (its fact is under question) and `check` (a violation);
`accept` refuses it — the acceptor would sign bytes the doer never claimed — and so does `phase close`. Three honest
moves: `el todo done N.M file:<path> "what this version is"` records the new version (a RESULT; an acceptance starts
over, the old verdict stays in the journal) · kept a copy of the version done against before going on (`cp map.html
map.v1.html`)? `el todo done N.M file:<the copy>` moves the proof there, at once, whether or not the file changed yet —
the same bytes, so the doer, the acceptance and the result stay; words given with the move go to the journal, no other
RESULT; a copy beside the file, of its type, el finds and names itself. The copy lies inside the case: el versions the
case's files only, so a copy in the project (`.backup/`) is refused with the `cp` that puts it in the case (feedback
2026-12-02). Make the copy before any `done` names it: a copy that was a proof line of its own, in other bytes, is a new
version when it changes — an acceptance does not record which bytes it saw (feedback 2026-12-05) · `el todo reopen N.M "why"`. Several items
on one file are one door: `el todo done 2.1-2.4 file:<path> "what this version is"` — one command, one RESULT. A
file that only grows (a log, a sheet) still asks it: el says when the file reads appended (the version done against
as its beginning), as a hint — 8 hex prove no beginning, and an addition can take back what was proven (2026-11-30). A proof
whose file is gone holds `accept` and `phase close` the same way: moved — `el relink old new` carries the version when the
bytes are the same; kept as a copy — `done` on it; else `reopen`. el's own rewrites carry the version along —
`el mv`, `el relink`, `el order --adopt` rewrite documents (in this case and the cases above it), and that is not a
change of content — the version follows in TODO and in the file of a closed phase alike; a change the author made before
them stays a change. One proof line per file: a range that mixes
open and done items goes through the same door, and a version is never dropped by a proof given without one. No version: a file of the project (source code lives on — its fixed version is a commit,
`ref:<hash>`, its truth a run), the case's own files (README · TODO · JOURNAL, phase files: el writes them), a proof
written before 1.35.0, a closed phase (history). In root mode the project folder is the case: the version goes where el
already sees case content there — a folder of a known kind (docs, evidence, letters …) or one Links lists — not code.
Old records: an item ticked before 1.5.0 has no kind and counts as `untyped` — read, never nagged: the
rule lives at the write door, not at the read. The exception is the phase in flight — it IS the write door,
so there `check` counts a tick without a kind (el help phases). Attach evidence later through the same door —
`el todo done 2.9 file:evidence/abstract.pdf` on a done item attaches it, keeps the result and writes no journal
event: the journal grows from new knowledge, not from bookkeeping. Words beside the new proof are new knowledge — they
go to the journal as its RESULT, the result stays; words with the proofs it has restate the result. `reopen N.M "why"` clears the result and its proofs (why and notes stay): the result no longer holds.
Two ends without evidence stay: `cancel N.M "why"` (not needed) · `reopen N.M "why"` (refuted).""",

    "phases": """phases — `el phase plan|open|close N "Name"`
- plan: `el phase plan 3 "Rollout" --goal "one line"` — names the NEXT phase while the current one
  runs: a `- [ ] 3 Rollout — intent` line in TODO, no phase file, no journal event. Park its items
  there now (`el todo add 3 "…"`); it opens later with `el phase open 3` (name and goal come
  from the plan). One phase in flight stays the rule: planned is not open — items go into a plan, work does not:
  `done` in a planned phase that could open now is refused with `el phase open N` (feedback 2026-10-05: the refusal at
  close taught the fix after the work). A plan is rough when
  made: the same command on a planned phase re-plans it (new name and/or goal); once open, the
  goal lives in the phase file (`goal:` line) and the TODO line follows it (F18).
- open: `el phase open 2 "Server database" --goal "one line"` — creates phases/2-server-database.md
  (goal:/result: header + free body for details, dead ends, drafts). Name: English, 1–3 words.
- while it runs: items live in TODO (`el todo add 2 "…"`, `el todo done 2.1`), the story lives
  in the phase file. TODO holds WHAT, the phase file holds HOW and WHY.
- close: needs in the journal — a RESULT for pN, `DECISION · reflect: <lesson about the process>`
  and `DECISION · align: <next phase re-planned with what we now know>` — and every item of the
  phase ended: done with an outcome or cancelled with a reason (F20; an open item holds the phase
  open). A phase of one item — done, accepted where two hands rule, none cancelled on the way, no PROBLEM without a
  recipe — closes by its result alone: reflect and align are written when there is a lesson (the owner's word,
  2026-11-06; its PHASE event says «коротко: один принятый пункт», and the next phase asks nothing more of it).
  Then `el phase close 2 "what it delivered"` fills result:, collapses TODO to one line
  `- [x] 2 Name — result · date · [phases/2-name.md](phases/2-name.md)` (the path is a link — it opens
  from the editor), lists the items under `## Items at close` in the phase file with their links
  re-based (`docs/x.md` → `../docs/x.md`, the same files as from TODO), updates State. Said wrong? The same close
  again with other words restates them — the phase file, its TODO line, a DECISION with the old words and the new;
  `--reflect`/`--align` given again take their Digest lines. The acceptance and the date stand. `--path K` puts the
  phase on line K of the README path (its position or name) — the moment you know best what the phase was; without it
  the close asks once (el help readme). A close is no check:
  what it would ask is in Order and in the thread.
- cancel: `el phase cancel 2 "why"` — the branch is not needed: its items are cancelled with it,
  the file says `result: снято: …`, TODO keeps one line marked «снято», progress shows ✗.
- back from cancel: a phase cancelled while still PLANNED comes back with `el phase plan 2 "Name"
  [--goal …]` — its items return under their old numbers, a DECISION says so. A phase that ran
  before it was cancelled keeps its story; plan the work again under the next number.
- the next phase will not open until the previous one passed all of the above — a cancelled phase
  passes by itself (it never ran); a phase that is still open must close or be cancelled; a phase
  planned below and never opened must open first or be cancelled: phases are one pipeline, in
  order, one in flight — unless something found makes N come first: `el phase open N --why "what was found"`
  (F24, the owner's word 2026-09-25: a hidden blocker) — the planned ones below stay planned, a DECISION says why,
  one phase in flight still. A dead end: `el phase close N "…" --rest later` — the open items go to the general
  list with their pockets, the gates are the same (`el help later`). The scope the owner agreed:
  `el phase agree N "the owner's words"` — at the boundary, before opening; under the case rule «two hands»
  Order names a running phase without it (`el help acceptance`). It is no lock: the work goes on while the owner is
  away, and a close without it marks the phase line «scope not agreed by the owner» — he sees it before his word
  closes the case. His words said before and written only after the close still go in the same way: `phase agree N`
  on such a phase writes them, and the mark becomes «scope agreed by the owner, recorded after close» (2026-12-09).
  The words el draws on a closed phase's line are el's, and it reads the line by them — «снято:» first, «· acceptance:»,
  both marks: a close or a restate whose words hold one is refused — say it otherwise. el finds its own mark by drawing
  its tail again from the phase's items at close (the count, then the mark); a line where that tail is not found is left
  as it is.
- a detour (F26, the owner's word 2026-10-06): life goes sideways in the middle of a phase — something comes up that
  has to be done first («the furniture arrives: sign the lease»), or a step back must be redone («the bolt must be
  longer»). `el phase open K "Name" --goal "…" --why "what came up"` while phase P is in flight: P pauses — `[~]` in
  TODO with `hold: phase K Name — why`, ⏸ in progress, a DECISION in P's story — and K runs, one phase in flight
  still. When K closes or is cancelled el resumes P by itself and names its next item: the detour has a return
  address. K takes the next free number (numbers are for life — ⏸ ▶ show the order of work); a detour inside a
  detour unwinds one at a time; work in a paused phase stays legal — a write into it names the phase in flight and
  its door, the journal keeps the event where `--phase` put it; `el phase resume P` (`phase open P` says the same) by
  hand only when nothing is in flight. A detour is a stage of its own (steps, gates, a file); a single step is an item `--before`, a step of
  an item its sub-item, a branch on its own clock a nested case.
- waiting for the second hand (two hands, 2026-11-06): a phase whose every item is done and only the acceptance is due
  is not paused for the next one — its work is over. `el phase open K` opens the next without `--why`; the finished phase
  stands `[~]` with `hold: every item done — waits for its second hand, then its close`, a DECISION in its story says what is due, and
  nothing resumes it into flight. The acceptance counts as before; when its last item is accepted, `accept` names the
  close: `el phase close P "…"`. An item still open holds the pipeline as always; one hand: an ended phase is closed.
- the inspector rule (the owner's word, 2026-11-09: «like building a house: we built what we could; the inspector
  came and said do this and this; a crew was sent, finished it, and we moved on»): a phase promises what it can prove
  now and closes on it. A check that comes later — on deploy, in someone else's acceptance, when a bug may repeat — is
  not a wait of this phase: it is an item of the phase where it happens (`el todo move 1.4 5`; `el todo after 5.1 "1.2"`
  points back at the work it checks). One someone else makes, or a repeat that may come, returns as a new phase when it
  comes — the waiting item ends `el todo cancel 1.4 "the acceptance in main checks it; a return comes as a new phase"`.
  What the inspector finds is new work where it is found; the closed phase keeps what it proved. No state «waits»:
  where a phase is left with nothing but waiting — a hold, a pause with `--why`, the return from a detour, the close,
  an `after` into a phase that has not run — el names these doors.
- out of turn: work parked under a planned phase that cannot open yet (another phase running, or a planned phase below
  it that would need `--why`) may end before its turn (it ran alongside) — `done` lets it in. A planned phase with no
  unfinished phase before it (planned below the one in flight) closes through a detour: `el phase open N --why "…"`,
  then close — the refusal and Order name it (L4, Codex 2026-10-05: close and open refused each other). Otherwise
  `el phase close N "…"` closes it straight from the plan once every item ended — the file is born
  at close, the journal says it ran alongside, progress shows ✓; `open` stays refused. Every gate
  still applies, logged under that phase: `el log --phase N RESULT|DECISION "…"`. Next time, work
  that runs on its own clock is a nested case, not a phase: `el spawn "name" --goal "…"` (P11) —
  its own phases, its own agent, one rendered line at the parent when it closes.
- the phase in flight is held to the current form; closed phases are history. A legacy case, an old phase:
  read as they are, never nagged, never migrated by hand. The phase you WORK in is the write door itself
  (the owner's word, 2026-09-17): its goal promises proofs, every open item carries `expect:`, every tick
  carries a kind — Order names what is missing there, `check` counts a tick without a kind there as a
  violation, and nothing is asked of the phases before it. Start on an old case: migrate it if it is
  pre-el, then bring only the running phase to order.
- acceptance is a promise, and a promise is items. The `goal:` names what must be TRUE when the phase closes,
  one proof per criterion, in the brackets `expect:` uses — `--goal "discount applied [run: trace shows the outbound
  pricing call] [run: discount fields non-zero] [run: rerun shows the changed total]"`. Each criterion
  with words is covered by an ITEM whose `expect:` carries the same slot (`el todo add N "…" --expect "[run: trace
  shows …]"`) and proved when that item is done with a proof of that kind — the phase is proved by its items
  (Prove2Me). While the phase runs, Order names a promised proof no item works towards; `phase close` REFUSES
  over an unproved promise (finish the item, or correct the goal line); the Digest says `phase promise: 3 of 4
  proved — [run: …] by 2.3 · not proved: [run: …]`. A baseline, an HTTP 200, a manual computation are steps —
  RESULT events and notes — not the criterion (feedback 2026-09-16: a phase closed on a baseline, `check` 0).
  The expectation lives at every size of the node: Context for the case, `goal:` for the phase, `expect:` for the item.
  The case is held to its Context the way a phase is held to its goal (the owner's word, 2026-10-05): a slot in Context
  (`registration works in three regions [run: e2e by region → 3 of 3]`) is covered by a phase whose goal carries the
  same slot (the same words, case and spacing aside), proved when that slot is proved inside the phase — by its items,
  not by the phase being closed; a bare `[owner]` by an owner's word in the case; one phase serves one promise. Order names
  a promise no phase carries — with the phases' slots of that kind beside it, the same in other words is the common
  case — and `el done` refuses over an unproved one. Two exits: a phase that proves it, or the promise corrected in the
  owner's words: `el readme edit context goal "…"`. Planning or opening a phase prints the promises no phase carries
  yet: copied into its goal, the words match. Two slots of one kind need two proofs — `[run: tests] [run: load]` is
  «1 of 2 filled» with one run, at done, in the Digest and in a goal.
- a fork — either one is enough (the owner's word, 2026-10-09): slots side by side with `|` between, the words before
  them — `--goal "in hand or a claim filed [file: photo] | [ref: claim number]"` — are ONE promise, proved by either
  side; in a goal and in Context alike. Each branch is an item with its own slot. A fork has a point where it is
  decided, and el holds it: the `done` that proves one side names the other side's open items, Order keeps them until
  they end — `el todo cancel N.M "why it is no longer needed"` writes the point into the journal («развилка … решена»)
  — and the close and the Digest say which side kept it. «Or» written in words between two slots is two promises to el:
  the moment you write it, el offers the fork form. An item is one branch: a fork lives in the goal, not in `expect:`.
- the recipe question (P8; the owner's word, 2026-09-25 — 48 PROBLEM events and four recipes on the tool's own case):
  a phase that logged a PROBLEM no recipe answers closes with `--howto .howto/<verb>.md` (the file exists, its first line
  is `when: <the error words>` — grep finds it next time; logged as a link) or `--howto "none: why nothing repeats"`;
  a PROBLEM that names `.howto/…` is answered already; a phase without PROBLEM is not asked. `el done` asks once for the
  PROBLEMs no phase close answered. The close door only: a phase closed before the rule is never asked again.
- `el phase close N "what it delivered" --reflect "the lesson" --align "what changes next"` — the two DECISIONs
  P8 asks for and the close in one command; the gates are the same, nothing is logged if another gate refuses.
  The words only: el writes `reflect:` and `align:` itself (typed in front, they are taken once).
- `el phase note N "…"` (`--edit k` · `--drop k`) — what the phase has to know: a permit that expires, a
  service to call, a problem seen one stage earlier. Under a planned phase it waits in TODO (`parked:` on
  entry counts items, notes and journal events logged with `--phase N`); `phase open` writes the parked
  journal events into the file as `## Before opening`; `phase close` moves the notes into the file.
- the closed phase file opens with `## Digest`, rendered at close — items (and how many distinct proofs
  stand behind them), notes, phase-level results (item results live under their items below), problems,
  decisions, reflect, align, all from the journal events of that phase; then `## Notes` (yours) and
  `## Items at close` with every item and its pockets, links re-based. Poor journal, poor digest.
""",

    "cases": """cases — units of work longer than a session
- `el case new "name" --goal "…"` — new case folder .cases/YYYY-MM-DD-name/ with the three files.
  Name it in the owner's own words, any language: Cyrillic is transliterated into the folder name
  and the name itself stays as the README title.
- `el case list` — where every case stands: open ones first, each on the line it shows at its parent
  (progress · next · due, rendered from its own README), closed ones as a count plus the latest few,
  cases from before el (README never stamped, outside the grammar) as one count line — `--all` names
  every closed and legacy one, `el --case <name> migrate` reads a legacy case; current marked *;
  `el case use <name>` — switch the hand.
- The case outgrew its name (a second person, a wider goal) → ask the owner. `el case rename "<new name>"` without his word
  writes nothing and prints the question — it names the old name and the new one; put it to him and quote his ANSWER:
  `el case rename "<new name>" --by owner "да, переименуй"`. Only his direct yes to THIS rename counts — a general word
  («do everything», a standing goal, an approve of other work) is not one (the owner's word, 2026-12-04). el cannot hear
  him and does not read meaning; it holds a closed form: the answer begins with a plain yes (yes · да · ага · согласен …),
  speaks of the rename (rename · переименуй, or the new name) and holds no question and no «no» — a yes with a question
  or a «but not …» after it is quoted alone. A yes taken back further on, or a yes to another name,
  passes as forged words would — the answer stands quoted beside the rename in the journal, where the owner reads it.
  The folder keeps its date of birth and takes the new words (transliterated); README, TODO and JOURNAL take the new
  title; every link into the case follows — the one part of its path that names the folder changes, in every case of the
  space and in `.someday/` — and so does every session's hand. What el leaves as it is, it names, each on its line: files
  outside the cases (CLAUDE.md, a recipe), a person's card, a case from before el, a symbolic link that no longer opens
  after the move (measured before and after), a link in a form el's reader does not rewrite yet (L15, L23). A closed
  case is opened first; the project case of root mode changes its title only. A file, not the case: `el mv old new`.
- The hand is the session's: the case it last wrote to or took (case new · spawn · case use), else the case a write
  was last aimed at — where the last agent stopped, even if its last word was `readme touch` — which it then holds;
  another agent writing in the same tree does not move it. `--case <name>` (or EL_CASE) names a case for one command —
  a look or a write, typed before the command or after it; the hand stays and the output says where, and every command
  el prints in that answer carries the same --case; the hand moves only by `el case use <name>` (and by case new,
  spawn, a plain write). A harness that gives el no session id keeps that rule: set EL_SESSION, or pass
  --case. A write through the hand, while another case here is open, says its case first: `[<case>] logged: …`;
  a refused `case use` says where the hand stays. A write through the hand from inside ANOTHER case's folder (you `cd`
  into the parent, the hand is on its child — both have a 1.4.1) is refused: el does not guess which you meant, and
  names both cases — `el --case <name>` before the same call, or `el case use` for the next writes (feedback
  2026-12-07); the check comes before the command, so a refusal of its own never speaks for the wrong case. A subagent shares its parent's session — and so its hand: el
  cannot tell them apart (Claude Code names a subagent to hook scripts only). `case new` or `spawn` that takes the
  hand from another open case says so with the way back; a subagent that opens a case for its own work gives the
  hand back (`el case use <the parent's>`) and names its case on each call (`el --case <its> …`). One agent works one case at a time. In a tree the entry names the other open cases by their top: a parent
  with `(+K open nested)` — its own Links list its children. A fresh session that lands on a case another live session
  holds is told so under the entry's first line, with `el case use` to take its own. Where el keeps a session's hand,
  its locks and walls: the temp folder, never the project (EL_HANDS_DIR · EL_LOCK_DIR move them).
- Rule of nesting: know what to do → an item N.M; do NOT know the cause / needs its own research /
  longer than a session → `el spawn "name" --goal "…"` — a nested case of the same shape inside
  the parent. Parent and child point at each other with links the editor opens: the parent's phase shows
  `waits: [<child>](<child>/README.md)` and its State `ждёт: [<child>](…)` — drawn by el from `waits:`, gone when the
  child ends, not yours to set or drop; the child's Links shows `parent: [<parent>](../README.md) · фаза N`.
  `el done "outcome"` in the child writes one summary line back and returns the hand. A close cut off between the two
  records (a killed process): the parent still waits for a closed child — its Order names it, and `el --case <child>
  done '…'` in the closed child delivers what it recorded, nothing in the child written twice.
- `el done "outcome"` closes the case (all phases and nested cases must be closed first). A top case that asks two
  hands (the rule line in Context) is the owner's: the agents' `el done "outcome"` makes it READY — State `ready:`, the
  entry says it awaits the owner — and the owner's word said to you closes it: `el done --by owner "his words"` (quoted on
  the `closed:` line and in the journal). Work resumed — a phase opened — the ready line goes by itself. A nested case
  is closed by its own `done`: its parent's acceptance is the second hand.
  `el case cancel "why"` ends it the other honest way — open phases collapse with the reason.
  A closed case takes no new phase — «closed» over work of today is a record that lies: `phase open|plan` there is
  refused with the door, `el --case <name> case reopen "why it goes on"` (the closed line goes, a DECISION says why, the
  case takes phases again and closes later the same way; a closed parent opens first — the owner's word, 2026-10-14).
  Reading is never refused: the bare `el` of the session that held the case shows it closed — what came out and that
  door; a fresh session where every case is closed meets the door itself.
  At a parent that waits for it the outcome becomes an item, so it is an item's size: ≤ 100 visible chars of YOUR
  words — the case is named by the item's proof line (a link to its README), never appended to the text. A cancel reason
  lands as «снято: <reason>», so 93 of the 100 are yours. el checks either before writing anything and says the number
  (feedback 2026-09-29). Under the two-hands rule the parent's new item is `[/]` until the parent's second hand accepts it.
- the case's `closed:` line carries how its work was accepted, at either end (done or cancelled) — `acceptance: 16 of 16
  done accepted — the owner's word 16 · re-ran 0 of 16 run proof(s)` — and the parent draws its line about the child from
  it (el help acceptance). The tally is el's drawing: it is not counted in the README budget.
- the parent's Links carries a `cases:` block rendered from each child's own README (progress ·
  next; closed ones as a count plus the latest few) — never typed by hand (F18), redrawn at every write of the child's
  README, so the parent's file reads the child as it is now (L5, 2026-10-06; a parent README edited by hand waits for
  its own next write — el does not rebuild another case's file from a child's command); a child from before
  el shows as legacy → migrate, a child whose stamped README el cannot parse any more as BROKEN →
  check; both hold the parent open.
- Root mode: `el case new --root "my app" --goal "…"` makes the PROJECT FOLDER itself the top
  case (README/TODO/JOURNAL in the project root; refused if a README.md, TODO.md or JOURNAL.md already
  exists there — keep it and use the ordinary form). Those three files lie outside .cases/: a
  .gitignore rule for .cases/ does not cover them — ignore them too, or commit them on purpose.
  Feature cases live in .cases/ as usual and report their outcome back to the project on `done`.""",

    "where": """what goes where
- read / ran / edited a line            → nowhere, git holds it
- fact needed to continue the case      → README State or Decisions (via `el readme`)
- solved a problem                      → `el log PROBLEM` + a recipe in .howto/ (when: line); the phase close asks
                                           once for every PROBLEM no recipe answers: --howto .howto/<verb>.md · "none: why"
- a way to do a frequent operation      → .howto/<task-verb>.md; its script → scripts/
- received a file / doc / log / meeting → a case folder by kind, `summary:` as its line 2;
                                          Links picks it up by itself (folder line is yours)
- wrote a document                      → one question per file, the answer right under `summary:`,
                                          the breakdown after it (el help files)
- a person the cases deal with          → .cases/people/<name>.md, `summary:` as line 2 (role · what they
                                          own · how to reach); cases link to the card (el help people)
- two files sharing their text (Order names them) → link one from the other saying how it differs, or merge
- finished for today                     → `el` → Order says "State is behind"? rewrite State
- closed a phase                        → `el phase close N "…"` (does TODO+journal+README itself)
- took a measurement                    → `el log RESULT "…"` + the number in README State
- a step of an item ended               → TODO moves, not only the journal: the item ended → `done`; a step of
                                          it → `el todo note N.M`; a step with its own proof → `el todo add N.M` (a sub-item)
- a piece of work has a date            → `— due: YYYY-MM-DD` at the end of the item; the case
                                          deadline → `el readme set due "YYYY-MM-DD · what"`
- an item is no longer needed           → `el todo cancel N.M "why"` (not done, not drop)
- a file moves or gets renamed          → `el mv old new` — links in README/TODO/JOURNAL and
                                          the documents are rewritten, a name that spells the file
                                          too, and a promise of it — `[file: old]`; Order names
                                          broken links
- cause unknown or work too big         → `el spawn` — a nested case
- the case outgrew its name             → ask the owner the question `el case rename "…"` prints; his yes:
                                          `el case rename "…" --by owner "да, переименуй"` — the folder, the
                                          titles, the links and the hands follow (el help cases)
- el itself misbehaves                → `el feedback "title" --actual … --expected … --onboarding …`""",

    "stamp": """stamp — the write-door fingerprint
- The last line of the three files is `stamp: <hash>` over everything above it. Only el writes it.
- A hand edit makes the stamp mismatch. On the next el write the file is re-parsed: valid lines
  stay, invalid ones move to <FILE>.recover.md, the write proceeds with a warning.
- If a *.recover.md exists: re-enter its lines through el commands, then `rm` the file (the
  warning prints the exact command). Data is never lost silently.""",

    "feedback": """feedback — telling Elephant it is wrong (the door when the tool does not let you through honestly)
el refused what the work needs, a printed line has no honest fix, a kind or a form is missing? Do not
forge the record (no `done` on a cancelled item, no path written as text) — report it and go on by a workaround.
No asking (the owner's word, 2026-10-06): write the report the moment you notice, go on with your work, and at the end
tell the owner the report is there. A wall you worked around in silence is met by the next agent again.
el keeps this session's refusals (1.45.0, the polygon: thirty-odd walls in nineteen sessions and not one report): it sees
its walls, not whether your work was right there — that only you see. So the cheapest report is one line:
  el feedback --wall --expected "what you expected"   the last refusal el kept — it writes what it printed, the exit
                                                       code and the session's refusals; you write what you expected
  el feedback --wall                                   the walls kept this session, numbered — then --wall K
The same wall again — the same refusal with its own numbers, or its kind within 10 minutes (an agent circling) — and the
end of a session (`readme set next`, `readme touch`) with walls in it, ask you — once per wall. The kind met once per
item over a long session is not asked (1.83.1: «the same wall 31 times» on the first brief of an item); its count stays. The full form, for what el never refused (a lie on the screen, a missing door, a lever):
  el feedback "short title" --actual "…" --expected "…" --onboarding "…" [--repro "…"] [--why "…"] [--acceptance "…"]
  title          what el did wrong, in a few words — it becomes the file name
  --actual       what el printed or wrote, verbatim, with the exit code — what happened, not what you feared
  --expected     what should have happened instead
  --repro        the commands in order, from a clean case, so the reader can replay it
  --why          which hole it shows, in the words of `el help philosophy`: proof from the bottom up · the tool keeps the
                 order · the record does not lie · knowledge in doses — and the principle it breaks
  --acceptance   how to see it is fixed — a check someone can run; it becomes the test
  --onboarding   a word on the Elephant block in your instruction file (CLAUDE.md · AGENTS.md; `el onboarding --show`
                 prints it): «enough» · a line it lacks · a line that sent you wrong · a line el already says in the
                 moment, so the block can drop it — quote the line you mean
Title, --actual, --expected and --onboarding are required; the other three are what makes the report fixable in one pass.
Why every report speaks of the block (the owner's word, 2026-09-27): it is the first dose, read before el says anything,
and only you live with it. Every agent reads it at every start, so it earns a line only for a habit needed before el
speaks (start with `el`, tick at once, end with `el`); what el can say in the moment belongs in its output — a refusal,
Order, `hint:` — a report of depth 2, not a line in the block. «enough» is a full answer; a longer block is not a better one.
Three depths — say which one you bring (feedback 2026-09-25: reports stayed at the first, the tool grew by the third):
  1 a wall    el refused, crashed or printed a line that lies — the exact output is the report
  2 a dose    the way exists, but you could not find it, or the refusal did not teach the fix
  3 a lever   («move 37») el's own behavior breaks a principle of `el help philosophy` — Order sends you past a gate,
              a mark says «checked» where one hand did it. Name the rule that lets the dishonest path exist and propose
              the form in which the honest path is the only one: a state, a mark, a refusal, a rendered line — not one
              more warning on top. That is how `[/]` came (1.27.0): the fix is in the form, not in the discipline.
              Not a lever: --force or --skip, a larger limit without a measure of a live case, an opt-in line nobody
              writes — each keeps the dishonest path open. At this depth --actual is where el lets the disorder in,
              --expected the form in which it cannot happen, --acceptance a test a careless agent can no longer pass.
The report goes to the maintainer of el and may end up in a shared repository: no business data — no names of projects, clients,
people, internal APIs or endpoints, no ticket, case or request numbers, addresses, sums. Describe the SHAPE
(«an item with an endpoint path and a flag name, 103 chars»), invent a neutral example of the same form.
Valuable to the reader: the exact output and exit code · the source line you read (`commands.py:NN`) · what you
did instead · Actual checked against the live case (a fear written as a fact is the first thing that fails).
A report is not a spec: it is weighed against the principles (`el help philosophy`) and may get an honest alternative.
Where it lands: `<elephant-cli clone>/feedback/<date-time-title>.md` (the title transliterated like a case
name; a second report in the same minute gets `-2`, never overwrites), its header carrying the date and the el
version — nothing else from your environment, not even the case name. It does not travel by itself: anyone may
clone elephant-cli, few may push to it — the owner carries the file to the maintainer's clone (its feedback/ folder);
until then it lies there and nobody has read it. Tell the owner it is there.
In your own case: `el log PROBLEM "el: <title> — workaround: …"` so the next agent does not hit the same wall
twice; after `git pull` raised the el version, try the wall again.""",
    "practice": """how strong agents lead a case — weak against strong, by moment (the owner's word, 2026-09-16)
The agent woke up with no memory, a good notebook (.cases/) and good search. What separates a case that
merely gets ticked from one the next agent can continue is below; each `hint:` line el prints points here.

ENTRY
  weak    reads README, TODO, ten journal entries and starts working
  strong  reads them and says in its own words where the case stands and what the next step is — the hand-over
          is accepted, not just read; then works item by item, recording as it goes, not at the end

RETELLING (the owner's word, 2026-09-25: «he notices more than I said — and I see he understood»)
  weak    «You want Scrum.» — the owner's words back: clear, and it proves nothing — the same words match always;
          three times in one session such an echo looked like understanding and the work went the wrong way
  strong  «Scrum: a backlog, a sprint goal, the scope fixed while the sprint runs — do you size the items, and in
          what?» — what follows from the words, marked as inference and open to the owner's check; the question at
          the seam; what it changes for the goal. Surplus asserted as fact is the echo's twin: story points are not
          in the Scrum Guide — say «I infer», not «we will have»

ACCEPTANCE
  weak    el todo done 2.3 … and the phase closes on the doer's word
  strong  el todo brief 2.3 → a fresh session opens the files, re-runs every `run:` proof, holds the result to `why`
          and to `expect` → el todo accept 2.3 --by codex --run "make test → 12 OK" "…" · or el todo reopen 2.3 --by
          codex --run "make test → 3 fail" "what is missing"

AN ITEM
  weak    el todo add 3 "database"
  strong  el todo add 3 "choose the database" --why "data model, migrations and cost depend on it" \
            --note "find out volumes, cost, migration path, environments" \
            --expect "chosen DB with its case [file: docs/db-choice.md] · load on a prototype [run: k6 → p95] · budget [owner]"
          one action with a checkable outcome; why and note in the owner's words; the proof promised before the work.
          Cut by what is left behind: one outcome with its own proof per item — four items proven by one file were
          one item with four steps (steps go to its notes)

A CHAIN
  weak    3.1 analyze · 3.2 look in the DB · 3.3 combine — all three proven by research/notes.md
  strong  3.1 why was it disconnected → [file: research/why-disconnected.md]
          3.2 what the DB holds for group X → [file: research/db-group-x.md]
          3.3 the answer — after: 3.1, 3.2 → [file: research/answer.md], and it links both inputs
          each step leaves its artifact, the next one imports it; `el todo show 3.3` prints the inputs; a side
          branch on its own clock is a nested case and `after: <case>` joins it (the owner's sketch, 2026-09-16)

RESULT AND FACT
  weak    el todo done 4.1 run:"grep trace -> no call" "checked the trace"          — what you did
  weak    ... --fact "checkout never calls the pricing API"   — three traces became «never»: a sample stated as always
  strong  el todo done 4.1 run:"grep 3 DEV traces -> no outbound pricing call" "trace read across three DEV pods" \
            --fact "in 3 DEV traces of checkout, no outbound pricing call — not seen, not proved absent"
          the result is the work, the fact is what is now known WITHIN what was observed — where, how many, what
          would refute it; the next agent builds on the fact (el facts) and knows how far it reaches

A QUESTION WITH NO KNOWN PATH (a spike)
  weak    one item «investigate the drop», three probes in the chat, two of them dead ends — TODO stands still and the
          next agent tries the same dead ends again (feedback 2026-10-06)
  strong  el todo add 2 "find why the metric drops at 02:00" --why "…" --expect "cause reproduced [run: …]"
          el todo add 2.1 "probe: the code drops late events" --expect "[run: grep …]" --fact "the code drops them"
          el todo done 2.1.1 run:"grep -rn late_event src -> no filter" "no filter in the code" \
            --fact "the code does not drop late events (searched src, not the vendored libs)"
          el todo cancel 2.1.3 "not needed: 2.1.4 found the cause first" · el todo done 2.1 … once each has ended
          each path a sub-item under the question, in the order taken; a refuted one is done with what it proved, a
          dropped one stays in sight with its reason — the owner reads the question and how it was answered, top down

DONE
  weak    el todo done 3.2 owner "done"                                  — the agent's word dressed as the owner's
  weak    el todo done 3.2 file:testing/what-i-did.md "see the write-up"  — the agent's own text with a link on it
  weak    el todo done 4.1 file:x.md "Commit a1b2c3d4e5 removed region == EU check and gutted update()"
          — a code trace; the owner asked «why was it disconnected» and reads TODO without a terminal
  strong  el todo done 4.1 ref:a1b2c3d4e5 "disconnected on purpose in the merge: the region check is gone, so
          checkout no longer reaches the pricing call" — the answer in the owner's words, the hash where it belongs: the proof
  strong  el todo done 3.2 file:docs/db-choice.md run:"k6 run load.js -> p95 48ms" owner "Postgres; budget 200$/mo confirmed"
          a thing anyone opens, a run anyone repeats, the owner's word for what only the owner can confirm; el then
          holds the record to the promise: `expect: 3 of 3 filled` — or names what is short

A PROBLEM
  weak    fixes it and moves on — the next agent hits the same wall
  strong  el log PROBLEM "error text → root cause → fix" and a recipe .howto/<verb>.md whose first line is
          `when: <the error words>` — found by grep by an agent who does not know it exists

PARKING AN IDEA
  weak    a backlog item, a TODO in the code, a note to self — forgotten
  strong  el phase plan 5 "Roof" --goal "…" · el phase note 5 "lamps under the eaves" · el todo add 5 "…" ·
          el log --phase 5 DECISION "…" — parked where it will be needed; `parked:` counts it on entry, it
          surfaces in the phase file when the phase opens. Decompose only what you work on.

A DOCUMENT
  weak    research/why-x-and-router-flow.md — two questions in one file, `summary: analysis of X and the router`,
          the answer somewhere in section 4
  strong  research/why-x-disconnected.md — `summary: X was disconnected on purpose in the API merge`, the
          first paragraph is the conclusion, the breakdown follows; the router flow is its own file.
          One question per file, the answer first: the owner reads the Links line, then the top

PEOPLE
  weak    the secretary is described in the Links of every case, in slightly different words, one of them stale
  strong  one card, .cases/people/court-secretary-3.md — `summary: sets hearing dates · no phone · in person on
          Tuesdays 10–13` — and every case links it: `note: read [the secretary](../people/court-secretary-3.md) first`.
          Personal data lives inside .cases/ and hides with the cases (el help people)

A WORKAROUND
  weak    the crutch stays for months and becomes the architecture
  strong  el readme add problems "open · <root problem> · workaround: <what we do> · until: 2026-12-01 (<what fixes it>)"
          — counted on entry; past the date, Order asks: fixed, or move the date?

ACCEPTANCE
  weak    phase 4 «Discount»: items «build the baseline», «compute the discounted values by hand», «call
          checkout» — all done, all proved (HTTP 200, five cost rows); phase closed; check 0. The DEV trace
          later: no pricing call, discount = 0. The proofs proved the baseline, not the goal.
  strong  --goal "discount applied end to end [run: same request finds the customer's discount group]
          [run: trace shows the outbound pricing call with the group id] [run: discount in the response
          logs] [run: the rerun shows the changed total]" — four criteria, four items with the same
          slots in their expect, four proofs; the baseline is a RESULT on the way, not a criterion. The close refuses
          until each criterion is proved; the Digest shows which item proved which
  strong  the way to a criterion is found as you go: the criterion item is named when the phase opens, last — the
          beacon; «submit the access request», «get the approval» come later, before it: el todo add 2 "…" --before 2.1

A WAIT ON THE OUTSIDE
  weak    `[ ] 2.1 check the port` while the access ticket sits in another team's queue — reads «do me now»
  strong  el todo hold 2.1 "waiting for: ticket REQ-1, network team's queue" --check './check-port.sh' — the entry's
          thread says `waiting: 2.1 «…» — is it over? `./check-port.sh` — it came: el todo resume 2.1`; the next agent
          runs the check, not the calendar; resumed, the probe runs and proves the criterion

CLOSING A PHASE
  weak    reflect: "tests passed on DEV and UAT"           — that is a result
  weak    align: "curl ready to hand to the stakeholder"    — that is a deliverable
  strong  reflect: "ask WHY before going, not after"        — a lesson about how you worked
  strong  align: "phase 3 loses the 2024 items; hearing needs copies prepared" — what changes in the next plan
          the Digest is rendered from what you logged: poor journal, poor digest — that is the honest mirror

""" + EXEMPLAR + """
""",
    "people": """people — the cards of the people the cases deal with (L10; the owner's word, 2026-09-16)
A secretary, a stakeholder, a service you call: they appear in several cases, and a line in one case's Links
goes stale in the next. One card per person, outside the cases and inside .cases/ — personal data hides with
the cases under the same .gitignore rule:
  .cases/people/menuka-perera.md
    # Менука Перера
    summary: stakeholder of pricing-disc-api · decides on budget and release dates · Teams, answers before noon
    ## How to work with her
    - show a ready curl and numbers, not a description
    ## What she owns
    - PROD acceptance, the signature on a contract change
- the file name is Latin, lowercase, hyphens (a role when the name is unknown: court-secretary-3.md);
  `summary:` is line 2 — the dose an agent reads before calling or writing: role · what they own · how to reach.
  The body is free: how to work with them, what they own, what they never answer. Not their history —
  that lives in the journals of the cases.
- a case points at a card like at any file: `el todo note 2.4 "read [Menuka](../people/menuka-perera.md) first"`
  or a Links line; the link is checked like every link (F16), a card without `summary:` is named in Order.
- el writes nothing here — you write the card, like a recipe in .howto/. Later, if the cards are read:
  `el who <name>` (the summary line at the moment of need) and «appears in cases: …» rendered from the links.""",
    "facts": """facts — the chain of what is known (the owner's word, 2026-09-17)
A result is the work: «servers up, no errors», «trace grepped across three pods». A fact is what is now KNOWN
and later work builds on: «in 3 DEV traces of checkout, no outbound pricing call». Not every item yields a
fact — starting servers does not; grepping the trace does. The fact chain is made of facts only, like the
proved statements of a theory: found and proved once, then built on, not re-derived by the next agent.
- `fact:` is the fifth pocket. Expected while the item is open (`el todo add … --fact "…"`, `el todo fact N.M
  "…"`), established once done. `done` on an item with an expected fact asks for the verdict: `--fact confirmed`
  · `--fact "the fact as it turned out"` · `--fact -` (none came out). The journal RESULT carries it.
- `el todo fact N.M =` keeps the result's words as the fact — one symbol, at `done` too (`--fact =`); a sharper fact: `el todo fact N.M "…"`.
- the entry shows the newest facts themselves under the `facts:` count — the next agent reads what is known first.
- many facts at once — paths tried and closed, things measured, each with its source — live in a document, not in
  pockets: a table «what was tried · why closed · reopen if · source» is the strong form. Name it in Context:
  `el readme add context "knowledge: [doors.md](docs/doors.md) — what it holds"`. From then on the entry of EVERY
  case of the project — a new one too — says `knowledge: …` with the command that reads it, and `el facts` lists it;
  the words after the link are what every agent reads about it — how far to trust it goes there (the file's own
  `summary:` stands in when the line has none).
  Measured (2026-10-08): a fresh agent planning in a new case never opened a sibling case's document without that line
  and proposed closed paths again; with it, it read the document at its third call. A phase close names the door when
  the case keeps documents and none is named; el does not judge which one is knowledge — you do.
- `el facts` renders the chain: ✓ established · · expected (open) · ? under question (rests on an item that is
  open again — refuted, and el never reopens the dependents itself: finish the base, rewire `after`, or reopen)
  · ✗ dead branch (cancelled, with its reason, from the journal). Done items without a fact are counted as work.
- a fact written on a done item (`el todo fact N.M "…"`) is its own RESULT — knowledge the next step stands on, so
  State is read again before you stop: still true → `el readme touch`. Written at `done` with `--fact`, it rides the
  same RESULT (feedback 2026-10-05 asked the anchor to stay put; kept: a RESULT is knowledge, the owner's word 2026-09-17).
- the chain has edges: `— after: N.K` says what a fact rests on; `el todo show N.M` prints the inputs.
- a question with no known path (a spike): its paths are sub-items under it (`el todo add N.M "probe: …" --fact "…"`,
  F25) — the expected fact is the hypothesis; a path tried and refuted is DONE with the fact as it turned out (negative
  knowledge is knowledge: the next agent does not walk it again); a path dropped untried is cancelled with its reason
  and stays in sight (✗ in `el facts`). The question ends when each path has (el help todo).
- a fact carries its bounds (feedback 2026-09-22: four samples read as «the fallback is always safe», a direct
  API response as end to end): what was observed, where, how many — and, when it matters, what would refute it.
  Not seen is not absent · a sample is not always · a direct call is not end to end · the owner's decision (keep
  the fallback) is a decision, not evidence that the fallback works — it goes to the journal as DECISION, the
  fact stays as open as it was. Unknown is a legitimate state: an expected fact stays open, `--fact -` says none
  came out; el does not judge the words, the agent answers for them.
- what the strong form looks like: `result:` says what the work produced, `fact:` says what is true now, and the
  expectation written before the work (`expect:`, expected `fact:`) stands next to both — confirmed or refuted
  is knowledge either way. `el help practice` shows the pair.""",
    "acceptance": """acceptance — done by one hand, accepted by another (F23; the owner's word, 2026-09-25)
Why: the agent who did the work already knows what it meant and reads that into the result; a fresh session knows
only what lies in front of it. Anthropic's ART campaign (2026-09-23: 949 sessions, 119 tasks) never let a worker accept
its own task — a supervisor did: the same model with a clean context. el launches nobody: it prints the brief and
records the verdict.
- accepted, an item of a running phase folds: TODO keeps its line, result, proofs, fact and signatures; its why, notes and
  expect stand in the phase file — `el todo show N.M` reads it whole, a return (`reopen`) puts them back into TODO.
- the same at the top: the agents' `el done` makes a top case ready, the owner's word closes it (`el done --by owner
  "his words"`) — items take a second hand, the case takes the owner's (el help cases).
- acceptance is not an item and not an [owner] slot: written as text («accept 1.1 with a clean hand, not this session»)
  every next session reads «not this session» as itself, and the slot waits for the owner alone (a live map, 2026-10-07:
  four fresh sessions stopped there). The rule lives in one Context line, `rule: two hands`; the door is `accept`.
- `el todo brief N.M` — the prompt for a FRESH session (a new chat, another agent, a subagent with a clean context):
  the case goal, the phase goal, the item with the owner's `why`, what was expected before the work, what the doer
  says came out, the proofs as paths from the project, the two verdict commands. Its first line says which hand reads
  it: done in another session — the task is yours, do it; done in this one — paste it to a clean subagent or the next
  session. No second agent at hand? The owner pastes it into a new chat.
- a document of the case is judged by deriving, not rereading (the polygon, 2026-10-09): when a proof is a markdown
  inside the case, the brief asks the acceptor to write down from the sources FIRST — every path tried and closed with
  its numbers, the condition for returning to each as the source states it (none stated: «not stated», never
  supplied), the final status, the bars — and only then to compare; the
  sources' experiments are read, not re-run; the verdict carries both counts («sources: N closed paths · document: M ·
  missing: …»). Rereading checks what is in a document; what it lost shows only when derived again. And «missing»
  is bounded by the question (feedback 2026-12-07: one item returned six times for source details the document did
  not repeat): a detail left out is a return only when it makes a statement false or changes a path, its return
  condition or the status.
- a spot check (the polygon, 2026-10-10: forty-five acceptances said «accepted», a random six re-checked by another
  engine said none could be trusted): `el todo brief N.A-N.B --sample K` — el picks K done items at random, writes the
  pick in the journal and prints the brief for them; the doer cannot choose them, and the same sample is printed again
  until each has its verdict (accept confirms, reopen returns). The count rises as how far the rest can be trusted —
  `spot check: 6 picked at random of 42 · 2 returned · 4 confirmed` on entry and in the Digest. Many accepted and none
  checked: the close line of the phase names it first. Another engine is the strongest hand for it.
- the verdict — `el todo accept N.M --by codex --run "make test → 12 OK" "what you checked and how"` → under the item
  `accepted: codex · another session · 2026-09-25 · re-ran 1 of 1` and `DECISION · принято N.M: …` with a body line
  `re-run: …` per command; the return — `el todo reopen N.M --by codex --run "make test → 3 fail" "what is missing or
  wrong"` → the tick and the acceptance go, the reason and the re-runs stay in the DECISION. One event holds a headline
  and 5 body lines (the brief says the size): a verdict longer than that is refused with its budget in numbers — keep
  in the words what decides it, each re-run its own short `--run`, a longer comparison in a file of the case named in
  the words, where your brief lets you write one.
- re-run, not re-read (the owner's word, 2026-09-25: «the second hand runs the commands and says it worked»): every
  `run:` proof of the item is re-run by the acceptor, one `--run "<command> → <what came out now>"` each; accept
  refuses without them and names them. Could not run one here — `--run "<command> → not run: why"`, counted as not
  re-run (`re-ran 0 of 1 (1 not run)`), said, not hidden. A result that differs is a return, not an acceptance.
  el runs nothing itself — it asks and records what was said. The owner's word needs no re-run.
- a done proven by the owner's word alone (`el todo done N.M owner "his words"`) is accepted by that word in the same
  write — only he could confirm it, and he did; a file or a run beside it waits for a second hand as any proof does
  (a wall report, 2026-11-30: the close asked `accept --by owner` with the same words again).
  el compares word for word only a pair it knows: no more re-runs than proofs, laid in order, and one command →
  one outcome on both sides. A proof holding several runs in one line («tests → 12 OK; lint → clean») takes one
  --run per command it holds; then el says «not compared» and shows both records — your eyes decide. accept prints
  every re-run it kept and how it counted them on the item.
- signed hands (L8, the owner's word 2026-10-05: «provider, model and number»): `done` writes under the item
  `done: Anthropic Claude Code · Opus 5.5 · session 70cc2077 · 2026-10-05`, and `accept` adds its own signature with how
  independent it is — `… · another engine: OpenAI Codex · GPT-6.1 Sol · session 3f2a91c0`: same session (it checked
  itself — refused since 1.83.0, below) · same model (another hand of the same mind) · another model · another engine (another provider — the
  strongest check, other blind spots). The hand is the session, the mind is the model. Provider, tool and session come
  from the harness (Claude Code and Codex give them; VS Code Copilot names itself — COPILOT_AGENT — and gives no session);
  no harness names the model — say it once per session: `el sign "Opus 5.5"` (el asks for what it does not know of the hand —
  harness, model, session — three times a case, then writes `?` without asking; it never refuses) (`--as "Provider Tool"` for a harness el
  does not know; bare `el sign` shows the signature); said after the first done, it fills this session's `model ?`
  lines too (a subagent's acceptance keeps its own: its model is what it said on the call). No session id from the harness: name one first, in the terminal
  you keep — `export EL_SESSION=<8 letters or digits> && el sign "Gemini 3.8 Flash"` (el prints the line with a fresh
  name); `EL_SESSION=x el sign …` lasts one command and the next done would not find it (2026-10-06).
  Who did an item is read from its signature, not guessed from the journal; an item done before 1.38.0 reads as before.
- the marks (a live report, 2026-09-25: `[x]` on one hand's work read as «checked» to everybody): in a case with two
  hands el renders the box from the item — `[ ]` open · `[/]` done, awaiting acceptance (half of an x: one hand of
  two) · `[x]` accepted, finished · `[~]` on hold. A legend under the TODO title says so while an item is owed. The
  mark is rendered, not written: `done` makes `[/]`, `accept` makes `[x]`, `reopen` makes `[ ]`. A case without the
  rule keeps `[x]` for done.
- the session: `done` writes the doer's session under its RESULT (`session: 1a2b3c4d` — the harness's own id: Codex
  CODEX_SESSION_ID, Claude Code CLAUDE_CODE_SESSION_ID, Copilot CLI COPILOT_AGENT_SESSION_ID; EL_SESSION only where the
  harness names none — set inside one
  that does, it changes nothing: one thread playing two hands is one hand, 2026-10-10); `accept` compares: another session · clean-context subagent
  (`--by subagent` in the doer's session) · session not given · the owner's word; same session is refused (below). Provenance, not proof:
  a subagent shares its parent's session id — and its signature: the model `el sign` gave the session is the parent's, so a
  subagent names its own on the verdict, `EL_MODEL='<its model>' el todo accept …` (else the line says `acceptor's model
  not given`). Not known? Leave it unsaid: a name is a family word with its version (Opus 5.5, gpt-6.1-sol, o3) in up to six
  words; a sentence about not knowing, a bare number or a date read as no model — el compares only named models, and
  «another model» stands only between two of them.
  A reopen `--by` from the doer's own session is the doer's correction, not an acceptor's return, and is not counted as one.
- a subagent with a clean context is a clean hand (the owner's word, 2026-10-07: «a subagent from the same session with a
  clean context, that knows nothing — that is a clean hand»): hand it `el todo brief N.M` as its prompt, it answers
  `el todo accept N.M --by subagent …` and the line says `clean-context subagent` — el sees the session, not the context,
  so the kind is recorded as said. The entry and the close name the hand you are: items done in another session are
  yours to accept; items done in this one go to a subagent, the next session or the owner.
- `--by self` is refused: a self-acceptance is not an acceptance — and so is a verdict from the doer's own session
  not said to be a subagent (1.83.0, the radio with Codex 2026-11-07: «accepted … by codex» from the doer read as
  an independent acceptance): nothing is written, the item stays [/], the refusal names the hands that can; a
  hand of the doer's session that names itself is a subagent (`--by subagent`); a line written so before reads as
  written. The owner's word passes: `--by owner "the owner's
  words, as said"` — el writes them as a quote (`слово владельца: «…»`), never as the agent's account of them; one word
  for many items is one quote over a range, and the record shows it was one word.
- a file of the case is accepted as a version (L8, 2026-10-02): `done` wrote the content's version on the proof line;
  if the file changed since, `accept` refuses — you would sign bytes the doer never claimed; a verdict holds only for
  the version it was given for, so after the doer records the new one, you check it again — and names the moves:
  the doer records this version (`el todo done N.M file:<path> "…"`, the acceptance starts over), or moves the proof to
  a copy kept of the version claimed, inside the case (`el todo done N.M file:<the copy>`), or you return it (`el todo reopen N.M --by
  <you> "…"`). A change after your acceptance is said on entry and holds the phase close.
- the tally rises with the work (feedback 2026-09-29: sixteen items accepted on one blanket word read ✓ everywhere above
  the item): one count, by kind — `3 of 4 done accepted — another session 2 · the owner's word 1 · re-ran 2 of 4 run
  proof(s)` — on the entry, in the Digest of a closed phase, beside the closer's words on the phase's own line (TODO, its
  `result:` that README Links draws, the close output — feedback 2026-10-05: «accepted by a second hand» stood over «same
  session 8»), in the case's `closed:` line (done or cancelled) and so at its parent; a cancelled phase keeps each item's
  `accepted:` line, and the case counts them. The box says the
  state, the tally says how it was reached — like the kinds of evidence, counted beside the mark, not in it.
- two errors, two guards: the acceptor catches «done is not what was expected»; «expected is not what the owner
  meant» only the owner catches — at the start, when the agent retells the task (el help practice: RETELLING).
- stuck: an open item returned 3 times → an Order line with three honest exits: cut it smaller · cancel it with the
  reason · finish it; `el todo show N.M` lists the reasons.
- the case rule — a new case is born with it (`case new` writes the Context line; feedback 2026-09-25: opt-in meant one
  hand always); an older case takes it by the same line: `el readme add context "rule: two hands — the owner agrees each
  phase's scope, a fresh session accepts each done item"`; the owner drops it with `el readme drop context k`. It makes
  the entry count `acceptance: k of n done accepted`, Order names the done items
  nobody accepted and a running phase whose scope the owner never agreed (`el phase agree N "…"` — no lock: a close
  without it is marked on the phase line), and `phase close` refuses over an unaccepted item — a fresh session
  accepts, or the owner's word.
- a refused verdict is kept by the session with the version each item stood on: the same words, once the item stands on
  another version, are refused — they were not given for it; on the same version they pass. A version is which file
  holds which bytes: a copy of the version claimed and `el mv` keep it, two files that swap contents do not (2026-11-06).""",

    "onboarding": """onboarding — the block your agent's instruction file carries (S6; the owner's word, 2026-09-25)
An agent starts with no memory; what it reads first is its instruction file — CLAUDE.md (Claude Code), AGENTS.md (Codex,
Cursor, Copilot and most others), GEMINI.md. The Elephant block there is the push: why (you have no memory, the next agent
is you), the rhythm in three moments (start with `el` and retell with surplus · tick each item at once · end with `el`),
one IMPORTANT line, and the report reflex — el let you down → `el feedback` at once, unasked (the owner's word,
2026-10-06: el cannot see its own defect, so the habit is needed before el speaks), and the owner's place words — «el
cases», «people», «howto», «someday» are addresses: .cases/ · .cases/people/ · .howto/ · .someday/ (the owner's word,
2026-12-09: he says them by voice before el runs, and el never hears him), and what his words ask for — «what is left»,
«write it down», «from now on …», «close it» (2026-12-21: he asks you instead of reading TODO). The rest el says itself, in the moment:
`thread:`, Order, `hint:`.
- `el onboarding` — where the block is, it is refreshed there; where it is nowhere, el picks the file the running agent
  reads (CLAUDE.md under Claude Code, else an instruction file that exists, else AGENTS.md) and adds the block at the end.
  Your own text is never touched; a link (CLAUDE.md → AGENTS.md) is one file. It writes into a project only — the
  folder that holds .cases/, else the root of the git repository you stand in; in a folder of projects it refuses
  and writes nothing (2026-11-29: agents read the instruction file of every parent folder).
- `el case new` in a project without the block writes it the same way — the first case teaches the agent's file the rhythm.
- the block sits between marks with a fingerprint of its text: `<!-- elephant onboarding 1.25.0 · 3f2a9c1b7d20 … -->` …
  `<!-- /elephant onboarding -->`. After `git pull` brings a new el, the next `el` refreshes a stale copy itself
  («onboarding refreshed in CLAUDE.md»); a release that leaves the text as it was changes nothing.
- edited by hand inside the marks → not overwritten: an Order line, and `el onboarding` rewrites it (keep your own lines
  outside the marks); a block pasted by hand (the heading, no marks) → an Order line, `el onboarding` takes it under marks
  in place.
- `el onboarding --show` prints the block and writes nothing — to paste it where el does not look (.cursor/rules/, a
  global ~/.claude/CLAUDE.md). `EL_ONBOARDING=0` switches the automatic part off.
- the block changes from the word of those who start from it: every `el feedback` carries `--onboarding` — «enough», a
  line it lacks, a line that sent you wrong, a line el already says in the moment (el help feedback).""",

    "later": """later — the general list and the phase boundary (F24; the owner's word, 2026-09-25)
What is not for the running phase does not break it: it goes to the general list, and the next phase is formed from
that list at the boundary — when a phase closes, or earlier by the owner's word. Not a backlog that eats thoughts:
every boundary is a moment of return, and a counter names what the boundaries keep passing by.
- `el todo add later "cache warm-up on deploy" --why "…"` → the last section of TODO, `## Later`:
  `  - [ ] L3 cache warm-up on deploy — since: 2026-09-25`, pockets under it like an item; the number is for life.
- at the boundary `el phase close N "…"` prints the list; each line gets a decision — into a phase: `el todo move L3 5`
  (it becomes 5.k; the phase may be planned or open) · not needed: `el todo cancel L3 "why"` (several: `el todo cancel L3, L5 "why"` — a list, not a range) · kept: nothing to do,
  it counts the boundaries. A line three closes passed by → an Order line asking by name. A line that is a check made
  elsewhere, or a repeat that may come, is not kept waiting: what it finds returns as a new phase when it comes — cancel
  it with that reason (the inspector rule, `el help phases`).
- the other way: an open item not for this phase → `el todo move 4.7 later` (with its pockets; a date or a dependency
  stays behind — they belong to an item of a phase); a done item stays where it was done.
- a Later line takes words and pockets only (edit · why · note · cancel · drop · show); done, dates, dependencies and
  acceptance come after `move Lk N` — the refusal names that move.
- a thought whose moment is known («this is for phase 5») parks at that phase: `el todo add 5 "…"` into the plan,
  `el phase note 5 "…"` — `parked:` counts it until the phase opens.
- the order of phases is decided at the boundary too: a hidden blocker makes a planned phase come first —
  `el phase open 5 --why "the pipeline blocks the migration"`: the planned ones below stay planned, a DECISION says
  why, one phase in flight still. A dead end → close early by the owner's word: `el phase close 4 "…" --rest later`
  — the open items go to the general list, nothing is lost.
- the last boundary is the case's close: its open Later lines go up the tree by themselves — a nested case gives them
  to its parent's general list, a top case files each as an idea in `.someday/` beside `.howto/` (`el help someday`).""",

    "someday": """someday — the ideas a closed case did not get to (the owner's word, 2026-11-12)
Not every Later line is done in its case. When the case closes, its open Later lines go up the tree by themselves, as
everything in el rises from below: a nested case gives them to its parent's general list (each with where it came
from), a top case files each as one idea in `.someday/` — beside `.howto/`, in the project's root. The close says so in
one line: how many went, how many ideas wait there. Nothing else reminds: the close is the moment.
- a file per idea, named by its words: `.someday/warm-the-cache-on-deploy.md` — the list of names is the overview.
  Inside: the idea as its title, `from: [case](…/README.md) · L3 · since … · carried …`, then its why and its notes.
  The case's journal says where each line went; no `[ ]` stays in a case nobody opens again.
- `el someday` lists the ideas · an idea taken into work: `el todo add later "…"` (or into a phase) in the case that
  takes it — its file stays as the record of where the thought began.
- cases closed by an older el still hold their ideas: the entry names them while they wait —
  «N Later line(s) wait in M closed case(s) → el someday gather». `el someday gather` files each once; the closed
  cases are not written (an old record is read, never rewritten), and a repeat finds the ideas there already.
- `.someday/` travels with the project like `.howto/`. The ideas carry the cases' words: a project that keeps `.cases/`
  out of git keeps `.someday/` out too (its own .gitignore — el does not touch it).""",

    "limits": """the numbers (all enforced at write time)
README: 200 lines / 8 KB of YOUR text → warning · 300 lines / 12 KB → refusal; a POINTER line (Links, State)
  ≤ 150 chars (warning) — Decisions, Problems and Context are text, bounded by the byte limit only. The nested
  Links lines el renders from the files are reported, not counted — you cannot shorten them in README, and the
  file index must not squeeze out what the owner writes.
TODO: ≤ 300 lines (100 before 0.20: a rollout through five environments × 17 steps is structure, not water; 200 before
  1.96.0: a live case met it inside a running phase, half its lines finished items — those fold now, `el todo fold`); item text ≤ 100 VISIBLE chars (80 before 0.21: `<Env>: [<Block>] <Action> -> expect
  <Result>` is one action with its checkable outcome) — markdown links [name](path) count as `name`, nothing
  else is exempt: an item over 100 is rephrased, not recounted (the owner's word 2026-09-15 — verb first, the
  path stays, the filler goes); a refusal cuts at the last boundary of meaning (— ; : · ,) and offers the rest
  as the item's note in a ready command (`el todo add N '…' --note '…'`); no boundary fits → rephrase: the refusal
  names the words a cut would lose and offers no cut (a live report, 2026-10-02: a cut shown as a suggestion was taken
  and the claim lost a word); an opaque id (a hash, a generated entity id) is a trace, not words — it goes to a note;
  pockets (F22): `why:` / `note:` ≤ 150 visible chars each and they count in the 300 lines — a pocket has no place
  for a rest, so its refusal never offers a cut: it says what counts (link names, with their share), what a cut
  would lose, and that the context goes to a file linked by a short name (feedback 2026-10-05: one voice at every
  door — item, pocket, phase note, a plan's intent, whose rest becomes a phase note); `result:` and the
  proof lines under it are el's — reported, not counted, and so is the line of a closed phase (close writes it, no door
  shortens it: a case of 194 closed phases kept its lines for the open one, 2026-10-28); a refusal names which phase
  holds the lines and the way out — written whole: el cuts nothing in README, TODO or a phase
  file (the owner's word, 2026-09-25 — a cut part is lost to the reader; `result:`, `closed:`, `last:`, Links, the TODO
  phase line and the Digest carry the whole text);
  phase name — English, 1–3 words; items go one level down at most — sub-items N.M.K (F25); deeper is a nested case.
JOURNAL: event headline ≤ 200 chars (soft 180 — said once, by `el log`, for the line you just wrote); long text
  splits automatically into headline + up to 5 body lines of ≤ 160 chars, each ending at a space; body beyond that →
  put the story in the phase file — the refusal says how many chars of these very words fit.
The machine (F23, F24): an open item returned 3 times → Order «stuck»; a Later line three phase closes passed by →
  Order asks by name — both shown, never refused; the numbers are a first guess, moved by a live case.
Warnings are about THIS write: a command warns only about lines it introduced; history is `check`'s business,
  and `check` says it once per rule («F2 · pointer line over 150 — lines 14, 15, 18 (3 lines)»).
Lower layer (shown, not refused): file `summary:` ≤ 150 chars (measured 2026-10-14 on 533 live files: over 150 — 9 %)
  — over it, an Order line asks to rephrase line 2 of the file (Links shows it whole, never cut: a limit asks the source,
  it never cuts the copy); a file that is a versioned proof of a done item is frozen — its version holds an acceptance —
  so Order does not ask, and `done` says it while the edit is still cheap; a file over 24 KB → split by summary
  or trim; two files where ≥ 50 % of the smaller one's phrasing is verbatim in the other → duplicate.
  No folder total (dropped in 0.11): a byte count cannot tell deliverables from water.
Why limits exist: they keep the entry screen readable and squeeze water out — the detail belongs
in phase files and folders, pointers belong in README. A limit on the top layer alone moves the
water one layer down — that is why the lower layer has a budget too (F15).""",

    "migrate": """migrate — a legacy case into Elephant's grammar (P13)
A legacy file = README/TODO/JOURNAL that el never stamped and the grammar rejects (written
before el, or by hand since). Every write into it is refused — rebuilding by grammar (S4)
would move most of it into .recover.md, and that is not migration.
- `el migrate` — dry run: which files are legacy, what maps where, what stays in the archive
  for review. Changes nothing.
- `el migrate --apply` — copies the legacy files byte-for-byte into legacy/<date-time>/ (verified),
  then writes the canonical files atomically; any failure puts the archive back.
What maps: README sections by name (goal/context/summary → Context; decisions; problems/risks/
open → Problems; links) · TODO headings → phases (English 1–3 words, else `Legacy N`), checkbox
lines → items (long ones trimmed; a phase with all items done is closed, its phase file says
`migrated from legacy` and P8 gates skip it) · JOURNAL → not converted: guessing types would be
lying; the new journal opens with one PHASE event pointing at the archive — re-enter what still
matters with `el log`.
After apply: `el` (Order shows what to rewrite), `el readme set next "…"`, `el check`.
A case from before el in hand — the one touched last — is named, not shown: the entry prints what it is and `el migrate`,
plus el's own open cases (`el case use <name>`); its files stay on disk as they are (a live project, 2026-09-25: the raw
README and TODO filled 27 KB). A folder with no README where el stamped nothing is from before el too: `el case list`
counts it with the legacy ones and `--all` names it — BROKEN is only a case el wrote that broke since.""",

    "errors": """exit codes and what to do
A refusal reads from both ends: its first line is what is wrong (`el: ERROR [exit N] …`), its last line is the door — the
    command that gets you through (`recovery: …`, or the message's own last line — a command, else the limit or the
    violation, never this legend); `| tail -1` and `| head -1` each keep half. What el adds (this legend, the same-wall
    question, the files put back) sits between them. A word that is no command (`el next`, `el list`, `el phaseclose`)
    is answered with the command it names.
0 — done. 1 — internal error: el broke on its own code, never on your work — it says so first line (what broke,
    where in el), puts back what the command wrote, and its last line is the report to send — `el feedback --wall …`
    where el kept the crash, the whole `el feedback "el crashed: …" --repro … ` where it could not. 2 — wrong usage: the message names what is missing, prints the command's
    examples (for `feedback` its whole dose) and `el help <topic>`; the library's bare `usage:` line is never the answer.
3 — rule violation: the write was REFUSED, no file was touched — a command is one change: what it wrote before the
    refusal is put back byte for byte, and the message names it (`put back as it was: …`); fix the input as it says.
    "outside Elephant's grammar and was never stamped" = a legacy file → `el migrate` (see `el help migrate`).
4 — precondition not met: no .cases/ from here upwards · every case closed · a case file missing ·
    a phase not ready to open/close · another el command has held the space past the wait (one writer at a time:
    run the same command again) · the system lets nothing be written here (a read-only sandbox): `cannot write <file>`,
    nothing was written. The message names the check and a recovery command.
A look needs no write: where nothing may be written, `el`, `el todo` and `el order` still show the case — drawn now from
    the files as they are — and say in one line what they could not refresh (`read-only here: not refreshed — README.md`).
Warnings: a write warns only about what it introduced (an old long line is not your business today); `check` shows
    the soft layer once per rule with the line numbers. `violations: N` is what to read; warnings are the lower layer.
Diagnostics without any writes: `el doctor`. Facts that save an investigation:
- el writes AGENTS.md / CLAUDE.md only between its onboarding marks, never a byte outside them (el help onboarding);
- el never changes your shell's cwd (a child process cannot);
- errors go to stderr; the bare `el` entry prints its refusal on stdout instead, once — it explains itself where it is read.""",
}


# What an agent types for a topic, in the words it has in its head — singular forms and the common nouns of the
# craft (feedback 2026-09-16: `el help phase` was a wall). The list of doses stays closed; the door is wider.
ALIASES = {
    "phase": "phases", "plan": "phases", "digest": "phases", "close": "phases", "open": "phases",
    "detour": "phases", "detours": "phases", "pause": "phases", "paused": "phases",
    "case": "cases", "spawn": "cases", "nested": "cases", "list": "cases",
    "init": "cases", "new": "cases", "create": "cases", "root": "cases",  # the first word an agent types (feedback 2026-10-08)
    "rename": "cases",
    "file": "files", "folder": "files", "folders": "files", "summary": "files",
    "doc": "files", "docs": "files", "document": "files", "documents": "files",  # `el help docs` (a wall report, 2026-12-10)
    "limit": "limits", "numbers": "limits", "error": "errors", "exit": "errors", "codes": "errors",
    "item": "todo", "items": "todo", "pocket": "todo", "pockets": "todo", "note": "todo", "notes": "todo",
    "due": "todo", "after": "todo", "dates": "todo", "done": "evidence", "proof": "evidence", "proofs": "evidence",
    "sub": "todo", "subitem": "todo", "sub-item": "todo", "sub-items": "todo", "spike": "todo", "probe": "todo",
    "hypothesis": "todo", "investigation": "todo",
    "kind": "evidence", "kinds": "evidence", "expect": "practice", "hint": "practice", "hints": "practice",
    "best": "practice", "practices": "practice", "craft": "practice", "log": "journal", "event": "journal",
    "events": "journal", "problem": "journal", "decision": "journal", "result": "journal", "stamps": "stamp",
    "recover": "stamp", "rule": "model", "rules": "model", "graph": "model", "howto": "where", "recipe": "where",
    "recipes": "where", "legacy": "migrate", "migration": "migrate", "problems": "order", "until": "order",
    "workaround": "order", "report": "feedback", "bug": "feedback",
    "fact": "facts", "chain": "facts", "knowledge": "facts",
    "accept": "acceptance", "accepted": "acceptance", "mark": "acceptance", "marks": "acceptance", "checkbox": "acceptance",
    "rerun": "acceptance", "re-run": "acceptance", "brief": "acceptance", "review": "acceptance", "reviewer": "acceptance",
    "verdict": "acceptance", "hands": "acceptance", "supervisor": "acceptance", "return": "acceptance", "stuck": "acceptance",
    "onboard": "onboarding", "instructions": "onboarding", "claude.md": "onboarding", "agents.md": "onboarding",
    "backlog": "later", "pool": "later", "general": "later", "triage": "later", "boundary": "later", "thread": "model",
    "machine": "model", "agree": "phases", "scope": "phases",
    "why": "philosophy", "principles": "philosophy", "principle": "philosophy", "idea": "philosophy", "direction": "philosophy",
    "holes": "philosophy", "hole": "philosophy",
    "person": "people", "who": "people", "contact": "people", "contacts": "people", "participants": "people", "team": "people",
}


def resolve(topic: str):
    """The dose for what the agent typed: the topic, its alias, or its singular/plural form; None when nothing fits."""
    key = topic.strip().lower()
    for cand in (key, ALIASES.get(key), key.rstrip("s"), key + "s"):
        if cand and cand in TOPICS:
            return TOPICS[cand]
    return None


def topic_list() -> str:
    return " · ".join(sorted(TOPICS))
