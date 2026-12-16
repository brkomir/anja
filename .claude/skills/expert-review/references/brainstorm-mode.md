# `--brainstorm` mode — full spec

> **Why this mode exists.** A `--debate` panel tended to keep defending the status quo and to spend its tokens arguing who was right rather than finding new ways to solve the issue; so this mode was built beside it, and `--debate` is kept for true either-or questions.
>
> **Why the round jobs, not the name, are the change.** Measured 2026-12-13 over the 10 debate runs on record (2026-11-10 to 2026-12-11): seats conceded more than they rebutted (343 `concede:` lines against 164 `rebut:`), so they were not refusing to move; but every debate round asks only for a position, its anchors, rebuttals and its own weakest point, and `references/debate-mode.md` held the strings `propos`, `alternative` and `experiment` 0 times, so nothing in the round jobs asked for a new option (whether positions in fact stayed inside the brief's options was not measured; 42 of 54 multi-round seats changed their `position:` label). The rounds after the first, summed, wrote 0.9x to 5.1x round 1's text, which grows with the number of rounds; each later round alone wrote 0.91x to 1.91x round 1 (by bytes, not tokens; e.g. 215 KB then 645 KB over 2 rounds, 138 KB then 611 KB over 3). This mode asks every round for proposals and tests, and drops the debate's rebuttal apparatus.

## When to use it

- **Use it for** an open problem where the owner needs ways to solve it: a defect with no agreed fix, a design question, "how do we make X better". The answer is a ranked list of things to try, each with the test that would show it wrong.
- **Use `--debate` instead** for a true either-or fork between two builds, where the options are fixed (a "change X or keep today's setup" question stays here) and the owner needs the strongest case for each before he picks.
- **Do not use it for** a `--code` review or an audit, a question one measurement or one grep settles (run that first), or fewer than 3 seats.
- **Who selects it:** the owner (`--brainstorm`), or the host offering it at an open problem with its cost named and a recommendation, never as a default.

## Size and cost — say it before round 1

- **Seats: 3 to 6** (5 by default). **Rounds: 2 by default** (proposals, then build); `--rounds 3` adds one more build round. `--rounds` takes only 2 or 3; any other value is run as 2 and the close says so.
- **Count to state to the owner before dispatch:** seats x rounds seat runs, plus one list-writer run per round (the last round's list is what the close ranks), plus step 2b's writer and checker. 5 seats over 2 rounds is 10 seat runs and 2 list-writer runs.
- **Models and effort:** as § Invocation mechanism of the router says; each seat keeps its model and effort for every round.
- **A new agent of the same expert type for every round**, briefed from the committed files, never a `SendMessage` resume (`references/debate-mode.md` § Roles says why).

## Before round 1

Router steps 1, 1b, 2, 2b and 4b apply unchanged: the brief is written and checked, and the host commits its own proposals first and keeps them sealed until the close. **No contrarian seat** (router step 4 is skipped): every proposal carries its own kill test, which does that job. Router step 5's unprimed arm is unprimed in round 1 only: it never receives the brief; from round 2 it takes the list like every other seat and counts in seats x rounds.

The brief states the problem in the owner's words, describes today's setup (what it does, where it lives, what it costs) and **names no candidate fixes: the options are the seats' to find.** No seat proposes keeping today's setup; the host carries it as the close's baseline row (§ The close).

## The proposal block — every return is built from these

Each proposal in a return is one block, in this shape, placed where the router's `### Verdict` / `### Assessment` / `### Recommendation` sections would go (this block replaces those three in this mode; `### Confidence`, `### Scope`, `### Trade-offs` and `### Memory Update` stay):

```
### Proposal <seat-local letter, round 1: A, B; round 2: the list id it builds on, or NEW>
change: <what changes, concretely: the file, the prompt section, the step, the copy>
why: <why it would solve the problem, with an anchor: file:line · a command run this turn with its pasted output · a named artifact>
kill test: <the cheapest test that could show it wrong: what to run, on what (name the cases and n), what you expect if the proposal is right, and the result that kills it, as a bar written before the run; a test on model output runs today's setup on the same cases as the comparison arm and sets the bar above the spread of re-drawing today's setup; a kill result the test cannot produce is no kill test>
test cost: <money and time to run the kill test; $0 when it is a read or a replay>
build cost: <what it costs to build if it passes>
cannot show: <what a pass on the kill test still would not prove>
```

A proposal with no kill test is an idea, not a proposal, and the list writer files it under "untested ideas".

**Paste this block at the TOP of every round prompt, with this line:** *"In this panel your return has no `### Verdict`, `### Assessment` or `### Recommendation`: the proposal blocks replace them and override the Required Output Format in your definition. Grade no option, your own or anyone else's."* (debate-mode.md § The four fields measured why: given as prose, 3 of 3 seats missed the fields.)

**Synthesis Guideline 10's output gate reads `### Proposal` in this mode, not `### Verdict:`:** a return with no `### Proposal` block was truncated and is re-launched in the same turn, as Guideline 10 says; one that has a block but lacks `### Confidence`, `### Scope`, `### Trade-offs` or `### Memory Update` is flagged incomplete.

## The rounds

| Round | Each seat receives | Each seat writes |
|---|---|---|
| **1 — proposals (blind)** | The checked brief and its lens | Up to 2 proposals, in the block above. No position, no ranking of other options, no case against anything |
| **2 — build** | The numbered list and its own round-1 return (pasted); never another seat's return | Up to 3 blocks, each building on a list item (any seat's): combine two items, fix a flaw, make the kill test cheaper or sharper, or cut the build cost; plus at most 1 `NEW` proposal the list sparked. **At most 1 of the 3 blocks builds on an item that came from the seat's own pasted return** (the host checks this from the r1 files and the list's source table). **A flaw is written only together with its fix, or as a sharper kill test written into the item's `kill test:` field.** No `rebut:` or `concede:` lines, no defence of the seat's own round-1 proposals, no scoring of others |
| **3 — build again** (`--rounds 3` only) | The updated list and its own previous return | The same job as round 2, on the updated list |

**The list writer, after every round** (the last one included, so the host never merges a round's proposals itself). A fresh `general-purpose` agent on Opus, holding no proposal and told not to judge. It merges every proposal of the round into one numbered list (`P1`, `P2` …; ids are kept from round to round), folds duplicates and names each fold, keeps each item's change, anchor, kill test and costs, and writes no seat name, persona name, lens noun or count of how many seats backed an item. Items without a kill test go under "untested ideas" at the end. Its brief names the session plan (`plans/session-*.md`) as do-not-open and excluded from every search, as router 4b(b) does.

**Host checks after each list, before the next round is dispatched or the close is written (mechanical, 3 of them):**

1. **Every proposal made it.** The list ends with a source table, one row per `### Proposal` block of the round's returns (`<return file> · <block letter or id>` → the `P` id it landed in, or `untested`); a block landing in two items lists both. The host checks that the table's rows equal the number of `### Proposal` blocks (`grep -c '^### Proposal'` over the round's returns) and that every `P` id in the list appears in the table or was carried unchanged from the previous list. A miss goes back to a new list-writer agent with the missing block named.
2. **No names or counts.** Grep the list for every seat's expert type, persona name and lens noun, and for `all`, `both`, `most`, `several`, `majority`, `consensus`, `seats`, `experts`, `<n> of <m>`. A hit goes back to a new list-writer agent with the hit named.
3. **Each build-round return built on the list.** A round-2 or round-3 return naming no `P` id is re-dispatched once (a new agent), then counted absent.

## The close — a ranked list of tests, not a verdict

The host writes it from the last round's list (`p<last>-list.md`), after unsealing its own proposals:

- **The headline names the first test to run** and what it would change if it passes (router Synthesis Guideline 1b: lead with what to build, never with what was turned down).
- **A ranked table, one row per tested item:** what it changes · its kill test · test cost · build cost · what a pass shows and cannot show. Ranked in two bands: first the decisive tests (a kill result, if seen, would change which item the host recommends), then the rest; inside each band by money cost ascending, ties by run time. This table orders what to run, not which option is best; the recommendation below says which option. Items one test can settle together are grouped.
- **Today's setup is the baseline row, above the ranked table and never ranked in it**, with its cost (what the defect keeps costing). Its kill test is the problem the brief states, run on today's setup; if the problem shows there, the row reads "killed by: <the result>". Today's setup may lead the close only on a test run during this panel whose pasted output shows the problem absent; a test it "would pass" is argument and does not count, and "no change advised" is never written on argument alone.
- **Untested ideas**, listed after the table, each with what kind of test would be needed.
- **The host's recommendation and what would change it.** The owner rules; nothing here ships on its own.
- **Where the host's sealed proposals stood**, and which list items moved it (router 4b(c)).
- The rounds run, any absent seat, and the seat-run count.

The close replaces the router's synthesis format. Guidelines 4, 5, 7, 14 and 14b, and Guideline 16's convergence criterion, do not apply: this mode collects proposals, not verdicts, so agreement is never counted or tabled and no row names a seat. Guidelines 1b, 7c, 10, 15b (`close.md` is the verdict artifact) and 18 apply; Synthesis Confidence is rated on the evidence behind the first test, never on how many seats raised it. Memory Updates are taken from the final round only and persisted once (router step 8a).

## Artifacts — committed before the next round is dispatched

Under `plans/<panel-slug>/brainstorm/`: one `r<k>-<seat>.md` per return, one `p<k>-list.md` per list, and `close.md`, beside step 2b(d)'s files. Each file is the hand-back verbatim. From round 2 on, every seat brief names `plans/<panel-slug>/brainstorm/r*` as do-not-open and excludes it and the session plan from every search (`--glob '!plans/<panel-slug>/brainstorm/r*'`, `--glob '!<session plan>'`); the lists stay open. Commit subjects carry no seat name or count.

## Not carried over from `--debate`, on purpose

The four-field header, trails, anchor reproduction by the moderator, the merge map, movement and hold tables, the stop rule and its extension, and the blob-id input check. Those exist to catch a seat moving for social reasons; in this mode a seat is not asked to hold or move a position, so they guard against nothing here; the syntheses and merge maps alone were 24.7% of the 10 debates' written bytes (seat returns 75.3%; input tokens were not measured).

## Revisit

After 3 runs, read from the committed files: (1) did each close's first test get run, and what did it show? (2) did any final list hold an item the brief did not name or imply? (3) did each round after the first, alone, stay at or under round 1's text size per seat (the debate's per-round range was 0.91x to 1.91x)? If no run produced an item the brief did not name or imply, the round jobs are not doing their work: rework the round-1 prompt before running a fourth.
