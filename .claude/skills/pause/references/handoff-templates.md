# Handoff templates — `/pause --handoff`

Read by `/pause --handoff` (§ Handoff form in `../SKILL.md`) at the moment it sends a stop order, and again at the resume. Three texts, each copied whole with its `<…>` slots filled; never paraphrased. Built 2026-11-15 from the 2 hand-runs on record (2026-11-13 and 2026-11-15) and the readings each recorded.

`<dir>` is the helper's durable folder, `.claude/state/handoff-<sid8>/<helper-name>/` (git-ignored, survives a restart; the Mac's temp folder does not, which both hand-runs had to fix by hand).

## 1. The stop order

Sent with `SendMessage` to a helper that is RUNNING, so it rides the helper's next tool round. Never after a `TaskStop`: a send to a stopped helper is a resume, a 1.25x cache rewrite once it has been idle past 5 minutes (the 2026-11-15 run's 382,170 tokens were the whole handoff turn, sent within the cache window, so they are not the stop's price). Leave out `RESUME-OK`: the cold-resume guard asks for it only past 4 minutes idle, and a helper idle that long gets no order (§ Handoff form step 2). If the guard refuses the send anyway, the helper is no longer running: route it by step 2's IDLE arms.

```
STOP ORDER from the owner's pause (/pause --handoff). Stop the task now. Do NOT start, restart or continue any build, server, test run, mutation or edit. Your one remaining job is a handoff for a FRESH <agent type> agent that will take this task over later with none of your context.

1. If you applied a mutant or any temporary edit, restore it first, and say in the handoff that you did.
2. Stop every process or container you started, by pid (read each one's working folder first; never pkill -f). Leave the working copy and every file in place.
3. Write <dir>/HANDOFF.md, self-contained, with exactly the sections listed below, in that order, each a markdown heading of its number and name (`## 1 State per item`). Under every section heading write RESULT (you ran it and saw it) or READING (you read code or docs and believe it), or both, split by line. Mark every statement you did not check as unverified in its own sentence.
   1 State per item: each item of your brief, DONE / PARTIAL / NOT STARTED, one line each.
   2 Files: every file you created or changed, by full path, complete or half-written; for each source AND test file, its md5 (md5 -q <file>) as it stands now.
   3 Results: every measurement you made (a test count, a mutant result, a render), with the UTC time you ran it, the last-write time of the test file it ran on (date -u -r <file>), and for a failure its kind (assertion, thrown error, timeout), not only the count. Say which results predate a later edit of yours.
   4 Not yet measured: any table, header, text or code you edited and did not measure after the edit.
   5 Inconsistent: anything that disagrees with something else, by file and line.
   6 Next steps: numbered, as commands the next agent can run, with the pitfalls you hit or foresaw.
   7 What in the brief turned out wrong or unclear: one line each, with what you found instead.
   8 Leftovers: every process or container you started, what you found still alive and what you stopped, by pid; any pristine copy you kept and where.
   9 Owed to the owner: any list, answer or question your brief said to bring back, as far as you have it.
4. Hand back with one line: the HANDOFF.md path and its line count. Nothing else.
```

## 2. The checks at hand-back (the seat's own, not sent)

Run in this order and write each reading into the pause block, one line per helper:

1. `<dir>/HANDOFF.md` exists, `wc -l` > 0, and carries a heading for each of the 9 numbers (`for n in 1 2 3 4 5 6 7 8 9; do grep -qE "^#+ *${n}[. ]" <dir>/HANDOFF.md || echo "missing $n"; done` prints nothing; a count is not the check, since a numbered sub-heading inside one section makes up for a missing one; a missing one ⇒ say which, never re-ask the helper).
2. `git status --short` in the helper's working copy lists exactly the files its section 2 names (a worktree: run it there; the shared tree: compare against section 2 only, since peers' files are in it too).
3. No mutant left: `git diff` on each section-2 file shows only the work the handoff describes.
4. No leftover process: `ps -axo pid,command | grep -F -- '<the helper working copy path>'` prints nothing but the grep itself.
5. Copy out of the temp folder: every section-2 file whose path starts `/private/tmp/`, `/tmp/` or `$TMPDIR` is copied with `cp -p` into `<dir>/files/`, keeping its path below the temp root; for a worktree, the files `git status --short` lists, never the whole worktree.

## 3. The resume brief (for the FRESH agent)

Dispatched at the resume as the same agent type, on the model the original dispatch named (the builders file records both), with `run_in_background: true`. `<dir>/BRIEF.md` is the original brief, word for word.

```
You take over a task another <agent type> agent started. The owner paused it, and it wrote a handoff before it stopped. You have none of its context and do not need it.

1. Read <dir>/BRIEF.md. It is the original brief and it binds you in full, except where section 7 of the handoff says a part of it turned out wrong or unclear: there, follow what section 7 found, and say so in your hand-back. Every file it names was copied, as it stood at the stop, to <dir>/brief-files/ under the same path (an absolute path without its leading slash), except each one <dir>/brief-files-not-copied.txt lists and any path with a space or starting ~/: read a file there whenever the original is gone, and say in your hand-back which originals had changed or gone.
2. Read <dir>/HANDOFF.md. It is a claim, not a result. Before you rely on any line, check it against the working copy at <working copy path> (HEAD now: <sha>). Lines under READING are hypotheses: confirm each one you use. A RESULT whose test file's md5 or last-write time no longer matches section 2 or 3 is stale: re-run it. A RESULT whose files still carry section 2's md5s and section 3's last-write times stands: do not re-run it, and do not redo an item section 1 marks DONE on such RESULTs. Re-run only what is stale, or what your own edits touch. The checks run when this handoff landed read: <the § 2 readings for this helper, one line each>.
3. Files the helper left under the temp folder are copied to <dir>/files/ if the originals are gone.
4. Continue from section 6, Next steps, and finish the original brief.
5. Hand back as the original brief asks, plus one section headed "Where the handoff was wrong or thin": one line each, what it said and what you found. Write "none found" if none.
```
