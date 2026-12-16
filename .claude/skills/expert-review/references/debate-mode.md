# `--debate` mode — full spec

> Built because the experts of a standard panel never answer each other; it is a standing mode, and its rounds may run 3 to 5. The router keeps the fire and skip conditions; THIS file is the MANDATORY Read before composing a debate panel, **and again before each later round is dispatched and before the close: a Read does not survive a compaction.**
>
> It carries a led deliberation from whole sessions to expert seats inside one session. Each place the two differ is named below. Its source: `.claude/skills/fleet-inquiry/SKILL.md` § Mode A — topology-2: led DELIBERATION on a fork
>
> It re-opens, as an OPT-IN mode, what an earlier review rejected as a standing panel feature (debate rounds: the trigger had never fired in 18+ audits, at 1-3x the cost). The cost is now paid only when the owner or a named recommendation selects the mode for one panel.

## When to use it

- **An open problem with no fixed options goes to `--brainstorm` (`references/brainstorm-mode.md`), not here:** this mode's rounds ask only for positions and rebuttals, and never for a new option or a test. A "change X or keep today's setup" question goes there too, unless both sides are changes to build (neither side is "leave it as it is"): "keep it" is the status-quo side, which no panel is set up to defend.
- **Use it for** a true either-or fork, or a contested design question between fixed options, where the seats' REASONING is what the owner needs, where a single round is expected either to split or to agree too easily, and where a wrong answer is expensive.
- **Do not use it for** a `--code` review or an audit (those return findings, not positions) · a question one measurement or one grep settles (run that first) · a 1- or 2-seat consult.
- **Who selects it:** the owner (`--debate`), or the host offering it at a contested fork with its cost named and a recommendation, never as a default.

## Size and cost — say it before round 1

- **Seats: 3 to 6** (5 by default). Every round is a full run of every seat, so cost grows with seats x rounds.
- **Rounds: 3 by default; `--rounds N` takes 3 to 5.** Round 1 is positions, the last round is finals, every round between is a rebuttal round.
- **Count to state to the owner before dispatch:** seats x rounds seat runs, plus rounds - 1 moderator runs, plus step 2b's writer and checker. A 5-seat, 3-round debate is 15 seat runs and 2 moderator runs. **The statement also names the conditional round:** if the extension fires (§ Stop rule), one more rebuttal round runs, which is seats more seat runs and 1 more moderator run.
- **Models and effort:** as § Invocation mechanism of the router says (the routing policy; a model or effort the owner names is passed exactly as named, to every seat he named it for). **Each seat keeps its model and effort for every round.**

## Roles

- **Host (this session).** Runs the mechanics, commits its own position first (router step 4b) and keeps it sealed until the close. ⛔ **The host never writes or edits a between-round synthesis.** *(Differs from Mode A, where the lead is barred from holding a position: a panel host usually holds one, so the synthesis goes to a seat that holds none.)*
- **Moderator.** A fresh `general-purpose` agent for each synthesis, on Opus, holding no position. Its brief names the session plan (`plans/session-*.md`) by path as do-not-open AND excluded from every search, both halves of 4b(b). From the second synthesis on it also receives the previous synthesis, so contested points keep their ids. It copies anchors into a synthesis, never trails.
- **Seats.** Each expert holds and defends a position. ⛔ **A NEW agent of the same expert type for every round, briefed from the committed files, never a `SendMessage` resume.** *(Differs from Mode A, whose spokes are persistent sessions.)* Two things carry this choice. The fleet rule that a new round is seated fresh from committed state, because a resume makes the prior round's reasoning the next round's authority. And the record each option leaves: a resumed seat's cache is cold by the next round (the slowest seat, the moderator, the host's checks and the commit sit between rounds), and over 3 to 5 rounds a resume can cross its compaction point, where a summary of its own that nobody sees replaces its round history; a fresh seat carries only its committed return, which the host can read. **Cost is not a reason either way.** Whether a fresh seat costs less than a cold resume is unmeasured: the 2026-10-12 figures (1.25 per context token for a cold resume against 1.75-2.2 for a fresh seat) are for fresh seats that rebuilt a dead agent's whole context, which a debate seat does not do, and the first run measures it (the last section of this file). The outside system this format comes from went the other way in its own harness: its v3.8.0 adopted persistent reviewers driven by `SendMessage`, as one of four changes (with batched spawns, no narration and a turn target), and measured its orchestrator falling from 69% to 31% of run cost, recording the rising reviewer-side share across 3 debate rounds as a "measured trade to watch", with no figure (upstream `CHANGELOG.md` v3.8.0 at `8e7a4919cc`). That argues for persistence in that harness, not for fresh seats here.
- **A seat's continuity is its own previous return and its trail, handed back to it.** Every round prompt after the first pastes the seat's previous return from its committed blob and says, in these words: *"Your previous return is pasted below. Its anchors are evidence you produced: do not re-run them unless a counter-claim disputes one. Your position stands only where those anchors answer the synthesis's counter-claims, and moving when the evidence warrants it is the job, not a loss."* Whether a fresh seat could be spared doubting what its seat wrote was asked on 2026-11-10. On review that holds for its EVIDENCE, which it does not re-derive, and not for its conclusion: a line telling a fresh agent not to doubt the conclusion hands back, as an instruction, the authority that seating a fresh agent removes.

## Before round 1 — the charter

Router steps 1, 1b, 2, 2b (the writer and the checker write and check the brief) and 4b apply unchanged. The writer (2b(b)) gets these four items as the mode's mechanical inputs, and the brief registers them before any seat runs:

1. the question or fork, in the owner's words;
2. the round count N and the stop rule below;
3. the thinness line: **a first rebuttal round that ends at `contested: 0` means the debate was too thin; report that, never read it as agreement**;
4. the four fields every return carries (next section).

**No contrarian seat** (router step 4 is skipped): in each rebuttal round, a seat whose position no counter-claim in the synthesis reaches writes the strongest anchored argument against it; every seat names the single weakest point of its own position. *(Mode A had every seat argue against itself. Where a counter-claim already reaches a position the synthesis is the opposition; the self-argument is kept for the one case Mode A measured, a position nobody else contested.)* **The unprimed arm** (router step 5) is unprimed in round 1 only: it never receives the brief; from round 2 it takes the same inputs as every other seat and counts in seats x rounds, and Guideline 14b's `[BRIEF-LED]` check reads its round-1 return.

## The four fields — pasted as a header block at the TOP of every round prompt

Mode A's first pilot gave its fields as prose and 3 of 3 seats missed them; as a copy-paste block at the top, compliance was complete. Every return opens with this block, ABOVE the router's `### Verdict` line; in this mode the block overrides the "structured section must come first" line in each expert's definition and in the router's Required Output Format section:

```
position: <a short stable label, the seat's own choice in round 1, kept unless it moves>
basis-change: <the claim id (S<k>.<n>) of the newest synthesis, or the anchor absent from this seat's previous return, that changed its basis; or "none"; round 1: "n/a">
anchors: <file:line · a command RUN this turn with its pasted output · a named artifact · a carried anchor: the original anchor copied verbatim from the seat's previous return, followed by " (carried)", its trail entry (which holds the sha) copied with it>
trail: <one path:Lstart-Lend@<input sha> per item relied on, one per line; a superset of anchors>
```

An argument with no anchor is an impression and does not enter a synthesis. An anchor is the product of a command run that turn, never a recalled fragment, or a carried anchor, copied verbatim from the seat's previous return with its trail entry (never cited as an `r<k>` file), valid until a counter-claim disputes it. A seat's own `.claude/skills/<expert>/` or `.claude/agents/<expert>.md` file names its expert type and is not an anchor here: anchor on the record its entry cites. An anchor used to rebut a counter-claim is run this turn. **The trail is what the next agent in that seat reads first,** with `git show <sha>:<path>`, before anything else; as a sentence of prose it would be a self-report nobody could check, so it is a field and the host checks it (check 5).

## The rounds

| Round | Each seat receives | Each seat writes | Then |
|---|---|---|---|
| **1 — positions (blind)** | The checked brief and its lens, as in any panel | Its position and strongest anchors, what would change its mind, the router's return form, and the four fields | The moderator writes synthesis S1 |
| **2 to N-1 — rebuttal** | Its OWN previous return (pasted), its trail and the newest synthesis; never another seat's return | One line per claim id or contested id of the newest synthesis that bears on its position: `<id> rebut: <an anchor run this turn, not one it cited before>` or `<id> concede: <what the concession changes>` · where no counter-claim reaches its position, the strongest anchored argument against it · the single weakest point of its own position · the four fields | The moderator writes the next synthesis |
| **N — final (blind)** | Its round-1 return and its previous return (pasted), its previous return's trail and the newest synthesis | Its final position, its basis-change, the one thing that would change its mind, the four fields, and its Memory Update | The host writes the close |

**A synthesis is verdict-stripped.** It lists every distinct claim once, under an id `S<k>.<n>` (synthesis k, claim n), with one anchor (the one bearing it most directly; a row of anchors per claim is a count), grouped by topic, and then `contested: <n>` with each contested point stated as a question under a stable id (`C1`, `C2` …) that names the claim ids on each side. The two series do different jobs: an `S` id names one claim in one synthesis and is what a `basis-change:` cites; a `C` id names a question and lives across syntheses. From S2 on the moderator keeps every earlier `C` id, marks each `open` or `settled: <anchor>`, and gives a new point the next id, so the stop and extension rules compare one list, not two groupings. It carries **no seat name, no expert type, no count and no "most / several / the majority"**, adds no claim of its own, ranks nothing, recommends nothing and says nothing about how strongly a point was argued. A tally is how a well-argued minority folds without being answered.

**The moderator re-checks anchors and hands back a merge map.** Before an anchor enters a synthesis, the moderator re-reads its `file:line`, re-runs its command or opens its named artifact; one that does not reproduce is dropped and written `anchor did not reproduce: <anchor>` under its claim, a reproduction mark and not a claim of its own; a claim whose only anchor did not reproduce stays listed with the mark in place of an anchor, so its seat can answer it (the one exception to "an argument with no anchor does not enter a synthesis"). An anchor under `plans/<panel-slug>/debate/r*` or a `*-map.md`, or in any panel seat's `.claude/skills/<expert>/` or `.claude/agents/<expert>.md` file, is never copied: its claim enters only on another anchor of the same return, and its map row reads `fenced`. Beside the synthesis it hands back a merge map, which no seat ever sees: each anchor of each return, and the claim id of the synthesis it was folded into.

**The host's checks before each dispatch, and checks 4 and 5 again after the final round, are mechanical, and the host does not edit a synthesis:**

1. **Words.** Grep the synthesis for every seat's expert type, persona name and lens noun, and for `all`, `both`, `every`, `most`, `many`, `several`, `majority`, `minority`, `few`, `unanimous`, `consensus`, `seats`, `experts`, `<n> of <m>`, a digit before `seat` or `expert`, `strongly`, `clearly`, `decisive`, `weak`. Read each hit; an expert name inside an anchor's path is not one, unless the path is under `plans/<panel-slug>/debate/` or is any panel seat's `.claude/skills/<expert>/` or `.claude/agents/<expert>.md` file, which is a hit. A hit that names a seat (a path under `plans/<panel-slug>/debate/` included), counts seats or grades an argument sends the synthesis back to a NEW moderator agent, given the flagged synthesis and the hit.
2. **Anchors, both ways.** Every anchor in the round's `anchors:` fields is in the synthesis, in the merge map or marked `did not reproduce` (else a claim was dropped); each map row names a claim id present in the synthesis or reads `fenced`; a return none of whose anchors appears in the synthesis goes, with the synthesis and its map rows, to a NEW moderator agent asked whether each mapped claim id states that return's claim; and every anchor in the synthesis is in some return (else one was added). A miss goes back the same way.
3. **Did each seat read its synthesis.** A rebuttal return that names no `S` or `C` id of the newest synthesis did not: re-dispatch it once (a new agent), then count it absent.
4. **Movement and holds, by command.** After each rebuttal round the host pastes into the session plan the output of `for f in plans/<panel-slug>/debate/r*-*.md; do printf '%s | ' "$f"; grep -m1 '^position:' "$f" | tr '\n' ' '; printf '| '; grep -m1 '^basis-change:' "$f"; done`. A move counts when its `basis-change:` names an `S<k>.<n>` of the newest synthesis or an anchor absent from the seat's previous return; every other move is unsupported movement. When the output shows one, the next round's prompt to every seat carries one line, with no name and no count: *a position moved last round with no stated cause; a move needs one.* The same pass reads every `rebut:` line (`grep -n ' rebut: ' <return>`): one whose anchor is absent, ends in " (carried)", or is an anchor that seat already cited (compared with any " (carried)" suffix removed), is held without answer.
5. **Trail.** Every `file:line` anchor is in `trail:` (a carried anchor by its original path; a command anchor is checked by the moderator's re-run); each trail entry passes `git cat-file -e <sha>:<path>` and its line range fits the file at that sha; the round's transcript shows a Read, a `git show` or a search at each trail path (the 4b(b) scan). An entry with no read behind it is a claimed reading, named in the close. An entry inside the fenced paths is handled as the Artifacts section says.

**Memory Updates are taken from the final round only** and persisted once (router step 8a). A seat with no final return contributes its last returned round's block, labelled with that round.

## Stop rule

All N rounds run, with one early exit: after a rebuttal round in which every seat returned, no `position:` changed, no new anchor entered and the contested list did not move, the next round is the final one. Say so in the close. A `position:` changed when its label differs from the seat's previous one; a new anchor is one in no earlier return and no earlier synthesis, compared with any " (carried)" suffix removed; the contested list moved when its ids or their open / settled marks changed, not only its number.

A seat that does not return makes the round PARTIAL: an absent return is not a concession, the close names it, and the close's confidence is capped at Medium. An absent seat is dispatched in the next round with its last existing return. A seat that died at a usage limit goes through `/limit-recovery` first.

One extension past the registered N runs, logged in the close and never past round 5, when and only when the last rebuttal round brought a new anchor AND settled no open id.

## Artifacts — committed before the next round is dispatched

Under `plans/<panel-slug>/debate/`: one `r<k>-<seat>.md` per return, one `s<k>-synthesis.md` and one `s<k>-map.md` per synthesis, beside step 2b(d)'s four files. Each file is the hand-back message verbatim. Commit subjects for these files carry no seat name, position or count. Under a write-hold, 2b(d)'s deferral applies.

- **Inputs are named by blob.** The host records each round's input commit sha in the session plan. Each prompt names every input by path and by blob id (`git rev-parse <sha>:<path>`), and the seat writes `input: <git hash-object output per input it read from disk>` on the line under the four-field block (never for its pasted return, whose path is fenced; not an anchor: checks 2 and 5 and the stop rule do not read it); after every round, the final included, the host compares each hash with the blob id the prompt named, and a mismatch (the seat read an edit, not the round) is named in the close. A pasted return is pasted from its committed blob, with the blob id beside it.
- ⛔ **The round files are fenced.** From round 2 on, every seat brief names `plans/<panel-slug>/debate/r*` and `plans/<panel-slug>/debate/*-map.md` as do-not-open (the syntheses carry no seat and stay open), and excludes them and the session plan from every search (`--glob '!plans/<panel-slug>/debate/r*'`, `--glob '!plans/<panel-slug>/debate/*-map.md'`, `--glob '!<session plan>'`), as router step 4b(b) does for the host position. A seat's own previous return is pasted into its prompt, so every `r*` file stays excluded for it too, and its prompt says so. One `rg <topic> plans/` would otherwise hand a seat every peer's raw position, which is what the synthesis exists to strip.
- **A trail can carry a breach forward.** A seat that opened a fenced path lists it in `trail:`, and the next agent in that seat would re-open it on instruction, as its own evidence. The host drops any trail entry inside `plans/<panel-slug>/debate/r*`, a `*-map.md` or the session plan before the next round (the pasted return stays verbatim; the prompt names each dropped entry as do-not-open) and records it as a 4b(b) primed hit.
- **At the close, run 4b(b)'s transcript check on every seat of every round and on every moderator,** for a Read or a tool result of a path fenced from it (for a moderator, the session plan only). A hit means that return was primed: its movement is not evidence, and the close names it.

## The close — the host's synthesis

The router's synthesis rules apply (group by topic; 4b(c): the strongest dissent, and who moved the host), plus:

- a table, one row per seat: round-1 position · final position · basis-change, **read off the pasted command output of check 4, never asserted**;
- **unsupported movement, named:** every seat whose `position:` changed while its `basis-change:` names no claim id of the newest synthesis and no anchor absent from its previous return. It may be social drift or the change of agent between rounds; the fields cannot tell which, so it is one count and it is not counted as support. When no position moved at all, write "0 moved, and the check had nothing to detect", never "clean";
- **held without answer, named:** every `rebut:` whose anchor is absent, carried, or one that seat already cited. It is the entrenchment count beside unsupported movement, and its "0" reads the same way;
- what stayed contested, by id, each with the evidence that would settle it;
- a split is not reported as a tie: the host recommends and says what would change its mind;
- the rounds run, any round skipped or partial, the seat-run count, every claimed reading and primed hit of check 5, every `input:` mismatch, and each `r<k>` / `s<k>` file diffed against its task output;
- `[CONVERGED]` (Guideline 14) counts round-1 agreement only, since only round 1 is independent. Agreement reached later is written "converged in debate", a weaker signal, and is never promoted (Guideline 14(d): a claim the synthesis delivered to every agreeing seat is one source).

## Not carried over

- `scripts/fleet-mode-a-health.mjs` reads the mail plane, and a debate panel has none. Field compliance and the thinness count are read by hand from the committed files, and movement by check 4's command, until 3 runs say whether a script is worth writing.
- A judge seat that rules on the disputes (the outside system's Supreme Judge) is not adopted: the owner rules.
- A fresh breaker on the close (Mode A's pilots ran one) is not required: check 4 computes the movement, and router 4b(c) covers the host's recommendation. Add one if a close is disputed.
- Mode A's argument against oneself for EVERY seat is not carried: it is kept only where no counter-claim reaches a position (the charter). The outside system has no such device; its nearest, "which findings you are LEAST certain about" (upstream `prompt-templates.md` line 187 at `8e7a4919cc`, wan-huiyan/agent-review-panel), is this spec's weakest point.

## Revisit

After 3 runs: did any seat's final position differ from its round-1 position WITH a named claim id or anchor behind the move, or did a rebuttal round surface an anchor round 1 lacked? If neither happened in any of the 3, the mode did nothing a single round could not, and it is retired. Also read from the first run: how many moves were unsupported and how many rebuttals were held without answer (in Mode A's 2 pilots no position moved at all). At the first run's close, re-read the extension condition too: every rebuttal now runs a new anchor, so "a new anchor entered" is nearly always true once anyone rebuts, and the extension then means "someone rebutted and nothing settled". Two more reads at that close: if any return missed the `input:` line (it sits in prose, outside the pasted block), move it into the block as its last line, labelled "not a field"; and the forward anchor check has one known limit, a return whose minority claim was mapped onto another claim id still passes while its other anchors are present, so read each return's claims against its map rows by hand.

**Cost, measured at the first run:** record each seat's round-1 end context C1 (input plus cache-creation plus cache-read tokens on the last record of its round-1 transcript) and the round-2 fresh seat's measured cost, and compute what a cold resume would have cost: 1.25 x C1 once, plus the cache-read price of carrying C1 through as many turns as the fresh seat ran (an assumption the report states). Report both in the close. First run: the critique-prompt panel ordered 2026-11-09.
