<img src="docs/images/anja-logo.svg" alt="Anja" width="112">

# Anja

**One developer. An entire engineering team, on Claude Code.**

Anja is the way of working I built on top of Claude Code's sub-agents, skills, hooks and memory, so that one person can run many agent sessions on one codebase for months without losing work or repeating mistakes.

- **Corrections last.** A correction becomes a lesson, then a rule, then a guard, each step only when the one before it failed.
- **Work survives.** A plan on disk is built to carry each session through a compaction, and sessions share one branch, each committing only the files it names.
- **One session leads.** You talk to one Claude Code session, the lead session. It hands work to specialists, each bringing its field's depth and its own memory, then checks and commits what comes back.
- **You keep the decisions.** A push to production, a paid run or a migration that rewrites data waits for your word.

Anja grew alongside [FinalFrame](https://finalframe.photo), a photography critique application I built and shipped to production as a solo developer between March and October 2026. This is its engineering system, cleaned of private material: a working example to copy from, not a plugin. [A working day with Anja](docs/a-working-day.md) shows it running; [Start a new project](docs/start-a-new-project.md) is the first run.

## How a mistake stops repeating

![How a mistake stops repeating: a mistake happens and you correct it; the lesson is written down in memory, which survives the session; if the mistake comes back, the lesson becomes a rule, read by every session it applies to; if it still comes back, it becomes a guard, which refuses or warns at the moment of the act; then it is measured: did the mistake stop?](docs/images/a-mistake-stops-repeating.svg)

The name spells the loop: **Act, Note, Judge, Apply.** You correct the agent. At the end of the session, `/wrap` and `/meta learn` note the correction as a lesson in memory, which the next session starts with. When the same mistake comes back, the lesson is judged worth more, and a rule is written that every session it applies to reads. When the rule still fails, a guard is applied: a hook that warns or refuses at the moment of the act, tested like any other code.

Escalation is conditional and curated. Most corrections stay lessons. A lesson becomes a rule when it fails again, and a rule becomes a guard when a measurement shows the rule alone did not hold. I make those calls. The system does not promote on its own.

One example: a session once committed another session's half-finished lines under its own message, because a plain commit takes whatever is staged. The lesson became a rule in the lead session's commit rules, and the rule a tool: [`safe-commit.sh`](scripts/safe-commit.sh) refuses when anything besides the files you named is staged.

## What Anja adds

Claude Code supplies the parts; [Anja beside Claude Code's own features](docs/beside-native-features.md) says where a native feature now does part of the same job. What Anja adds, with what was measured:

| What Anja adds | What the evidence says |
|---|---|
| **Guards earn the right to refuse.** A new guard only warns, and logs each time it fires. It is promoted to refusing, pattern by pattern, only when that log shows it catches the real act and not text that mentions it ([the promotion rules](.claude/rules/session-cadence.md), [the fire log](.claude/hooks/lib/fires-log.sh)). | [The smoke suite](scripts/smoke-test-hooks.sh) gives every hook a case it must stop and one it must let through; [the mutation matrix](scripts/smoke-mutation-matrix.sh) breaks the hooks one at a time to see which tests notice. Several self-tests were found unable to fail, and the promotion discipline itself has no before/after ([the evidence table](docs/evidence.md#the-table)). |
| **Many sessions on one branch.** Sessions share one checkout, commit only the files they name, and mail each other. | 92.3% of direct mail reached a running session; reading was not measured. The commit tool narrows, and does not close, the window in which another session's lines ride into a commit ([the table](docs/evidence.md#the-table); [what each row found](docs/evidence.md#what-each-measured-row-found)). |
| **Recovery after a compaction.** The session writes its place into a plan on disk before a compaction, and rebuilds from the plan and its own record after it. | It ran in the source project; no recovery rate was measured. One finding shaped it: the native PostCompact hook's output reaches no transcript ([the evidence table](docs/evidence.md#the-table)). |
| **Published nulls.** Negative and null results sit beside the positive ones. | Cutting the exhortation prose from the rules showed no detectable effect; the lesson loop's gate analysis was too small to count; a byte budget kept having its ceiling raised ([where the evidence stops](docs/evidence.md#evidence-boundaries-and-open-measurements)). |

## How it works

### From request to done

`/orient` shows the branch, the last commits, uncommitted work and the other active sessions; then you say what you want. For a real design choice, `/expert-review` seats a panel (a few specialists, each reading the code in a fresh context) and you pick an option. `/agent-work` gives the files to one to five specialists in parallel, and the lead session integrates their parts, runs the tests and commits. A fresh panel that did not write the change reviews it, here or in a second session running `/review-hub`, checks each finding at its file and line, and sends back patches; you choose which land.

![A feature, from request to done: you ask for a feature; for a real design choice a panel weighs it first and you pick an option; agents build it in parallel and none commits; your session commits it once the tests pass; a fresh panel reads it, in a second session or in this one; if changes are requested, the fixes you accept land in one commit, and a review hub checks them again; only if you keep a tracker, the feature is marked complete after a final check; then it is done and the next piece starts.](docs/images/a-feature-from-request-to-done.svg)

### Many sessions, one branch

Sessions share one branch in one checkout. [The commit tool](scripts/safe-commit.sh) stages exactly the paths you name and refuses if anything else is staged; [`session-manifest.py check-overlap`](scripts/session-manifest.py) refuses a change to code another session is editing. Work that would leave files dirty for the others moves to its own worktree and merges back when done. A mail between sessions waits for one that is not running, can go to all of them, and stays on record. Claude Code's agent teams split one task under one lead; Anja is the structure around every session you run.

![Many sessions, one branch: several sessions commit in turn onto one shared branch in one shared checkout; when a piece of work would leave files dirty for the others, one session steps off onto its own branch in its own worktree while the others keep committing; when that work is done it is merged back onto the shared branch; production is a separate exit, a pull request merged only on your word.](docs/images/many-sessions-one-branch.svg)

### What survives a compaction

A compaction is Claude Code replacing a long session's context with a summary, to make room. The repository, the working plan and the memory files cross it whole; the conversation's detail does not, nor do rules loaded for certain files, until such a file is read again. `/pre-compact` writes what must carry over into the plan, and `/post-compact` rebuilds the session's place from it. `/summary` tells you at any point where the session stands.

![What survives a compaction: the repository, the working plan and the memory files cross the compaction; the conversation's detail and rules loaded for certain files do not. Before it, /pre-compact writes what must carry over into the plan; after it, /post-compact rebuilds the session's place from the plan.](docs/images/what-survives-a-compaction.svg)

### What reaches the model, and when

Your `CLAUDE.md` and the one rule file with no path scope reach the lead session and every specialist it dispatches. The rules only the lead session can act on reach it alone, through [a session-start hook](.claude/hooks/orchestrator-inject.sh) (a specialist gets them only if it compacts), and the commit rules arrive with its first commit command. Every other rule file loads when a session reads or edits a file it covers; a file the session creates gets at most a pointer. Guards are not context: they act on the tool call itself.

![What reaches the model, and when: your CLAUDE.md and the unscoped rule file are there from the start, for the lead session and for each specialist it dispatches; the lead-only rules reach the lead session at every start and a specialist only if it compacts; the commit rules arrive on the lead session's first commit command and never reach a specialist; a path-scoped rule arrives in either on a matching file; a command's instructions arrive when you run it, and a specialist reads its knowledge and memory first. A compaction re-sends CLAUDE.md, the unscoped rule file and the lead-only rules. Guards act on the tool call.](docs/images/what-reaches-the-model.svg)

## Who does what

![Who does what: you decide and the lead session reports to you; the lead session plans, builds and commits and leaves anything destructive to you; it runs commands, procedures that pick the specialists and decide how the work runs; commands bring in and brief the experts, specialists with their own knowledge and memory who never commit; meta turns your corrections into lessons and keeps the rules, guards, commands and memories current; rules and guards apply at every level.](docs/images/who-does-what.svg)

| Who | What they do |
|---|---|
| **You** | Decide. Anything destructive waits for your word. |
| **The lead session** | Plans, builds and commits. It is the session you talk to; the copy's own files call it the main session. |
| **55 commands, plus 3 older ones** | Run the work: the session rhythm (`/orient`, `/summary`, `/wrap`), review (`/expert-review`, `/review-hub`), hand-offs (`/mail`, `/spinoff`), recovery (`/post-compact`, `/circuit-break`) and the system's own upkeep (`/meta`). `/help` maps a task to its command, and `/anja` suggests at most two that might fit the moment. |
| **33 specialists, and 1 that models an outside system** | Bring the depth: security, accessibility, performance, QA, architecture, code design, UX, prompts, context and memory, pricing, SEO, launch, legal and more; the outside-system one is the worked example of an external expert. Each has its own knowledge file and builds a memory as you use it (the copy ships the knowledge; the memories are yours). They hand their work back; their primer tells them not to commit, and [a hook](.claude/hooks/block-subagent-memory-write.sh) refuses a specialist's direct edit of a memory file, so the lead session writes it. |

## Take one piece

Four parts work on their own, each worth taking even if you take nothing else. [The start page](docs/start-a-new-project.md#take-one-piece) lists the files each one needs.

| Piece | First step | Its limit |
|---|---|---|
| [A plan on disk that carries the work through every compaction](docs/start-a-new-project.md#a-plan-on-disk) | `/working-plan` brings the session's plan up to date and shows it | The recovery after a real compaction and the automatic save before one were run only in the source project |
| [Review by agents that did not write the change](docs/start-a-new-project.md#review-by-agents-that-did-not-write-the-change) | `/expert-review --code --last 1` | Reviewers are told not to edit, and nothing stops one from writing while it runs; a script lists afterwards what each wrote |
| [A commit that takes only what you name](docs/start-a-new-project.md#a-commit-that-takes-only-what-you-name) | `scripts/safe-commit.sh -m "<message>" -- <paths>` | It narrows, and does not close, the window in which another writer's lines ride in |
| [Guards that earn the right to refuse](docs/start-a-new-project.md#guards-that-earn-the-right-to-refuse) | Start your own guard in warn mode, wired through `run-advisory.sh` | A guard checks what a command looks like; promoting it is your call, made from its log |

Each list was tested by copying only the named files into an empty repository and running the piece's first step. The review panel itself ran on a fresh copy of Anja ([See it run](docs/see-it-run.md)). To take more than one piece, start with [Start smaller than the source project did](docs/start-a-new-project.md#start-smaller-than-the-source-project-did), and if you run one session at a time, [One session at a time](docs/start-a-new-project.md#one-session-at-a-time).

## Before you start

**Requirements.** Claude Code, git 2.31 or later, bash, Python 3, jq and Node.js. Built on macOS; the hook tests also ran on Linux; Windows has not been tried.

**Opening it runs its hooks.** Hooks are scripts, and they run with your full user permissions: in an interactive session once you trust the folder; under `claude -p` or the Agent SDK with no prompt at all; and in a repository you have already trusted, with no new prompt, once you copy them in. Read [`.claude/settings.json`](.claude/settings.json) first, or start with `claude --settings '{"disableAllHooks": true}'`.

**Guards are safety checks, not security boundaries.** A hook checks what a command looks like. A push to `main` is refused unless the command carries an approval prefix, and the agent is instructed to add that prefix only after you say yes; the hook cannot verify your consent, and an agent could construct the prefix. The guards catch mistakes and make an unwanted act deliberate. They are not a cryptographic or procedural guarantee, and your word stays the real gate.

**It costs context.** As shipped, the lead session receives about 97 KB of rules at every start, resume, clear and compaction. The one rule file every session and specialist loads, `bash-environment.md`, adds about 33 KB. A session's first commit command brings about 68 KB more, and so does the first one after a compaction or clear; that command is refused once, so the rules arrive before it runs. `SKIP_ORCHESTRATOR_INJECT=1` and `SKIP_COMMIT_DOCTRINE_INJECT=1` in the settings' `env` block turn off the 97 KB and the 68 KB. [Saving the cache](docs/saving-the-cache.md) is the practical guide to the prompt cache.

**What you supply.** A `CLAUDE.md` (start from [the starter](docs/starters/CLAUDE.starter.md)), a project memory directory that [`setup-project-memory.sh`](scripts/setup-project-memory.sh) links into place, the product context file the specialists read, and the trackers (`todo.txt`, `DECISIONS.md`, `BACKLOG.md`, `plans/`) once you use the commands that read them. Some scripts, domain specialists, test entry points and paths still describe the source project. [The start page](docs/start-a-new-project.md#what-you-supply) lists what to replace.

**Start small.** Begin with the hooks and `bash-environment.md`, the rule file of measured facts about the shell and the Bash tool. Add `migrations.md` only if your project applies SQL migrations to a Postgres database. Add a rule when a measurement earns it, and promote a guard to refusing only on its logged fires. If you run one session at a time, seven switches in the settings turn the multi-session plumbing off; [the start page](docs/start-a-new-project.md#one-session-at-a-time) lists them.

## What was measured

[The evidence page](docs/evidence.md) lists, part by part, what was measured, what the measurement found, and what was not measured. Four results carry the most weight:

- **Path scoping.** A rule file whose paths a sub-agent does not touch stays out of that sub-agent's starting context, measured at run time.
- **Lead-session-only rules.** A session-start hook's output reaches the lead session and not a dispatched sub-agent. Before the move, about 101 KB of each sub-agent's starting text was rules only the lead session could use.
- **Mail.** 15,472 of 16,754 direct mails (92.3%) were delivered to a running session between 16 August and 20 October 2026. That is delivery, not reading: whether each was read was not measured.
- **The memory read guard.** When it refuses an oversized read and says where to page, agents paged 68.1% of the time, against 12.7% after a plain size error. An observational comparison, not a randomized one.

The copy's own smoke suite, run in a fresh repository holding only this copy, passed 2,406 of its checks (the suite calls each one an arm) and failed 183. The red arms are expected on a fresh copy: 133 drive tooling the copy does not ship, and 50 drive what your project supplies: its own files, the git hooks setting, history, and size pins for its own rules files; [the start page](docs/start-a-new-project.md#first-run) says what each group needs and which passes hold only because something is missing.

## What is in the copy

<details>
<summary>The inventory, directory by directory</summary>

488 files:

- **[`.claude/agents/`](.claude/agents/)**: 34 agent definitions (33 specialists and 1 that models an outside system) and [the primer](.claude/agents/_agent-primer.md) each one reads first.
- **[`.claude/skills/`](.claude/skills/)**: 89 folders, holding the 55 commands and the knowledge files of the 34 agents.
- **[`.claude/commands/`](.claude/commands/)**: 4 older command files (`/status`, `/verify`, `/external-audit` and one alias).
- **[`.claude/hooks/`](.claude/hooks/)**: 67 hook scripts that refuse, warn, log or inject on the harness's events. [The settings file](.claude/settings.json) wires 59 of them, and 2 more run when another hook calls them. It has 113 hook entries for them: Claude Code caps what one hook entry adds to the context at 10,000 characters, so the two hooks that deliver the lead session's rules are listed once per part, with spare entries for the rules to grow into: `orchestrator-inject.sh` 25 times and `commit-doctrine-inject.sh` 17 times, one of them the entry that refuses the first commit command.
- **[`.claude/rules/`](.claude/rules/)**: 9 rule files, about 314 KB in all; 8 carry `paths:` and load only when a session reads or edits a matching file.
- **[`.claude/orchestrator/`](.claude/orchestrator/)**: 4 files of rules for the lead session alone. Two arrive at every start, one with the first commit command, and the fourth only through a hook the shipped settings switch off.
- **[`scripts/`](scripts/)**: the commit tool, sessions and mail, the smoke suite and mutation matrix, self-tests and drift checks.
- **[`.githooks/`](.githooks/)**: the pre-commit, prepare-commit-msg and pre-applypatch hooks and the notes on wiring git hooks; the pre-push hook is yours to write.
- **[`docs/starters/`](docs/starters/)**: a `CLAUDE.md` starter and four blank audit registers.

Of the 488, 34 files written for the copy: this readme, the licence, notice, trademark, contributing and code-owner files, the `.claude/.gitignore` that keeps run-time state out of git, the smoke suite's list of expected failures, the 9 pages under `docs/`, the 5 starters and the 12 images. [The repository map](docs/repository-map.md) says what each file holds. The counts describe the tree; they are not the point.

</details>

## Guides

| Guide | Covers |
|---|---|
| [A working day with Anja](docs/a-working-day.md) | a day of work step by step, with more diagrams |
| [See it run](docs/see-it-run.md) | one real session on a fresh copy, its replies quoted as written |
| [Start a new project](docs/start-a-new-project.md) | the first run, what you supply, and the files each piece needs |
| [Saving the cache](docs/saving-the-cache.md) | the prompt cache, and the habits that keep it |
| [Anja beside Claude Code's own features](docs/beside-native-features.md) | each mechanism beside the native feature for the same job |
| [What was measured](docs/evidence.md) | each measurement, and where the evidence stops |
| [The repository map](docs/repository-map.md) | what each shipped file holds |
| [Where the ideas came from](docs/where-the-ideas-came-from.md) | what was built here, and what was adopted, from whom and when |
| [GitHub settings](docs/github-settings.md) | the click-path for the branch protection the project expects |

## Where the ideas came from

Many of Anja's mechanisms have relatives in other projects, some adopted outright, some built here before the native feature or beside it; [the credits page](docs/where-the-ideas-came-from.md) records which, from whom, and when.

## Licence, notices, name

The code and text are under the Apache License, Version 2.0 (`LICENSE`). Text adapted from other projects is credited in `.claude/NOTICE` under its own licence, and the root `NOTICE` points there. Anja™ is a trademark of the maintainer, used as the name of this project; `TRADEMARK.md` says what that does and does not restrict. Contributions are welcome under `CONTRIBUTING.md`: commits signed off under the Developer Certificate of Origin, no contributor agreement, and review by someone who did not write the change.
