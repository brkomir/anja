---
name: anja
anja: never
disable-model-invocation: true
description: Use when the owner types /anja to ask which of the system's commands might fit this moment. Offers at most 2 under a "Maybe try" heading, each with the sentence it rests on, or says none seems to fit; also shows what needs attention and what is not set up. Runs nothing it names.
---

# /anja — which command might fit this moment

**Version 1 ships with its suggestions, all under a hedged "Maybe try" heading, here and in the public copy.** The
test of its suggestions was stopped and only the fixed parts shipped; it suggests a command either way, hedged as
"maybe try" when it is not confident, and the public copy suggests too.

So the test stays stopped and its bar was not met: after four check rounds about 1 in 4 suggestions were wrong
(pooled 12 of 44), and the newcomer arm never ran. The answer says so in its own heading.

**Invocation:** `/anja` · `/anja <words>` (the words are passed on as what he typed). **Marker:** `[anja]`.
**Writes:** one input file and its `.json` state file under `.claude/state/`, and one record line in
`.claude/logs/anja-answers.jsonl` (all git-ignored). It runs none of the commands it names, edits nothing,
mails nothing.

## Process — exactly these steps, nothing added

1. Build the input:

   ```bash
   python3 scripts/anja.py input --typed '<the words after /anja, or leave --typed off when there are none>'
   ```

   Only for an `/anja` he typed: the model never invokes this command itself (a self-invoked call leaves your
   own preamble as the window's last reply; `read_window` in the script). It prints
   `ANJA-INPUT: <path>`, then `HELPER: yes` with a `DISPATCH:` sentence, or `HELPER: no (<why>)`. Pass his
   words in single quotes; if they hold a single quote, write them to a scratch file and pass
   `--typed "$(cat <file>)"`.

2. `HELPER: no` ⇒ skip to step 4 with `--no-helper`.

3. `HELPER: yes` ⇒ dispatch ONE helper: the built-in read-only `Explore` agent, `model: "opus"`,
   whose whole prompt is the `DISPATCH:` sentence, copied character for character and nothing else: no context, no hint about what you think fits,
   no summary of the session. Wait for it. Save its final message, unchanged, to a file in your scratchpad
   directory.
   - The helper answers from the input file alone. You never add an offer, remove one, or re-word one.
   - No answer, or an answer that is not a JSON object: save what came back as it is; the script says
     "Could not read the helper's answer".

4. Render and record:

   ```bash
   python3 scripts/anja.py render --input <the ANJA-INPUT path> --answer-file <the saved answer>
   # or, with no helper:
   python3 scripts/anja.py render --input <the ANJA-INPUT path> --no-helper
   ```

5. **Pass the script's output on word for word**, after the `[anja]` marker: no summary, no re-ordering, no
   opinion of your own beside an offer, no "I would also", and never a firmer word than the script's own
   "Maybe try". Then stop. You do not run an offered command; he types it if he wants it.

## What it is not

- It does not judge whether his approach is right or his work correct (the answer's last line says so).
- It is not `/help` (the index of commands) and not `/summary` (where the session stands).
- It never offers `/push`, `/promote`, `/migration`, `/anja-copy` or `/fleet-swarm` (the script's list leaves
  them out), and it offers only commands whose file carries an `anja:` cost word.

## Known limits (shipped untested)

- A slash command typed bare just before `/anja` (for example `/summary`, then `/anja`): until 2026-11-15 the
  window dropped the reply before that command; it now keeps both, the reply as its own item ahead of the
  command's output. The same holds when the command follows an earlier
  /anja answer. A slash command he did not type (a scheduled one, or a peer's) still replaces the reply before it with
  its own output, as any turn he did not start does. No draw ever measured any of these shapes.
- The "about 1 in 4" in the answer's heading comes from bare `/anja` at moments sampled from the author's own
  sessions, graded by blind AI graders, on the prompt as it stood before a later commit reworded three of its lines.
  `/anja <words>` was never drawn, and the newcomer arm never ran.

## In use

- Every answer is recorded by the script. When he says a suggestion was wrong or a moment should have had one,
  write his words, verbatim and dated, into the session's working plan under a line that names `/anja`; a
  later review collects them.
- Revisit triggers the panel named, each read from the logs (`.claude/logs/skill-invocations.jsonl` rows with
  `skill` "anja" and `source` "user-prompt", a floor since some lines do not parse; and `anja-answers.jsonl`):
  (1) 5 such rows with non-empty `args` → a helper for typed questions, with its own test; (2) such rows on 5 or
  more distinct UTC dates → re-open the model layer; (3) 20 offers in `kept` summed over `anja-answers.jsonl`
  → count how many offered commands he typed later in the same session, beside how often he types each of those
  commands in sessions where /anja offered nothing, and put his recorded "wrong" lines over those 20 beside the
  heading's 1 in 4.
