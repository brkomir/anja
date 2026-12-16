#!/usr/bin/env bash
# UserPromptSubmit — inject a working-plan reminder INTO THE AGENT'S OWN CONTEXT. Four arms, at
# most ONE fires per turn (each exits after printing its one document):
#   1. CREATION: no <repo-root>/plans/session-<sid8>-*.md -> the plan directive, until that file exists.
#   2. NO NOW ROW: the plan exists but no table row's 2nd cell starts with the word NOW -> the NO NOW ROW
#      reminder, until one does. It states the limit of arm 3,
#      read from the module the same way, so a row written on this reminder is written to fit.
#   3. NOW ROW TOO LONG: the NOW row exists but its shown "item · status" text is longer than
#      scripts/statusline.py NOW_MAX_CHARS, so the status line cuts it and it ends in "…" -> the NOW ROW
#      TOO LONG reminder, until it fits (the limit is the one recorded beside NOW_MAX_CHARS). The number
#      is never written in this
#      file: the hook reads it from the module, and a smoke arm reds if the value appears here.
#   4. NOW ROW REMINDER: the NOW row exists and fits, and the prompt is one the owner typed -> one line
#      quoting the row text exactly as plan_file_now_item returns it, how long that text has been
#      unchanged, and: if this message changes what the session is working on, move the NOW mark in this
#      turn; if not, leave it. Why: sessions kept forgetting to update the now line. Why every typed
#      message, not only after the plan goes stale: a typed message is the moment the work changes. Cost:
#      about one sentence of extra context per typed message, in every session. Keep-warm pings and mail
#      notifications do not trigger it.
#      WHO TYPED IT: keep-warm-gate.py HARNESS_PREFIXES, imported (the same test that gate uses for "the
#      owner spoke"; its SENTINEL is a member). It classes an /autorun one-shot ("[Owner-authorized") as
#      NOT his words, unlike standby-resume-check.sh, which lets one end a park. An unknown harness shape
#      counts as the owner, so a miss costs one extra line, never a lost one.
#      UNCHANGED FOR: .claude/state/now-row-<sid8>.json (FF_STATE_DIR overrides the directory) holds the
#      text and the epoch this hook first saw it, rewritten (temp file + rename) when the text differs. It
#      is updated on every prompt that reaches arm 4, the non-owner ones included, so a row moved during a
#      notification turn is dated from there; the bare-[keep-warm] early exit never reaches it. With no
#      history (a new text, a new session, a lost state file, every running session the day this lands)
#      the clock starts at the plan file's mtime, the same lower bound the status line's "plan N old" tail
#      reads: the row has been unchanged at least since the file's last edit. Only when that is under a
#      minute does the line say "first seen just now". The duration is statusline.py duration().
#      "Auto resume" and the "Another Claude session sent a message" frame are not his words either.
#      WHAT IT CANNOT DO: it shows the line; it cannot make the session move the mark, and it cannot tell
#      whether the message changed the work. Any error inside it stays silent (it prints NOW), so it can
#      never break arms 2 and 3.
# Arms 1-3 are not rate-limited or damped: each re-injects every turn and clears itself on the state it
# names. Arm 4 fires on every owner-typed prompt while a fitting NOW row exists, by design.
# Sibling of mail-listen-arm-reminder.sh; the creation arm's self-clear key is the plan file's own
# existence, so no PostToolUse marker hook is needed.
#
# WHY this exists: the working plan uses the same mechanism as the mail listener — it is created
# automatically on the session's first message. After the first-durable-write deviation failed
# its first live test, that became a codified rule: created automatically on the first message
# in the session. The SessionStart directive alone is ONE echo line in a ~46KB blob the terminal
# folds to "+N lines" (possession != application). The listener directive is reliable
# because of THIS shape — a per-turn additionalContext nag — and an earlier attempt copied the
# directive half of the listener mechanism without the nag half. The rule itself carries the
# placement, not data: the only post-directive datum is the one live
# miss that ordered this hook. Do NOT cite a coverage percentage here — the ~3% once quoted
# divided by transcripts that predate the directive and cannot support the decision.
#
# The mechanism is nag-until-the-AGENT-writes-it, never a hook-scaffolded stub: the plan needs
# the session's judgement about what to write, and an empty skeleton is content-free (the one
# part of the earlier attempt's reasoning that survives — its ~167-empty-files argument assumed a
# hook-written stub). TRADE, recorded on purpose: the self-clear key is a
# FILENAME, so a bare `touch` silences it, which contradicts the content-free rationale. Left
# as-is — it is the only in-session escape, and a content-aware key would strictly worsen the
# blast radius of a wrong nag.
#
# ESCAPE for a genuine one-shot / non-interactive run: SKIP_WORKING_PLAN_REMINDER=1 set in the
# LAUNCH environment (or settings.json's env block, applied at launch). A session-level export
# never reaches a harness-spawned hook, and UserPromptSubmit has no command line to prefix — so
# the model-facing text below deliberately does NOT tell the model to export it (the first cut
# of this hook did).
#
# PROJECT ROOT: session-start.sh:9's ladder. CLAUDE_PROJECT_DIR is UNSET in live sessions
# (measured), so the fallback rung IS the live path, and a bare $(pwd) there
# re-opens the shadow-tree trap: a seat whose cwd is a subdirectory searches the wrong plans/,
# nags forever, and a compliant agent then mints a shadow plans/ under that cwd — a silent
# success nobody reads. Both channels name the directory searched so that state is
# self-diagnosable in one turn.
#
# NON-BLOCKING (exit 0): injects context, never erases the user's prompt. Payload far under the
# 10,000-char additionalContext cap. Exactly ONE JSON document on stdout — the
# harness discards a multi-document stdout wholesale (bash-environment.md). The smoke arms
# assert the PARSE, never a substring.
# Stdin JSON shape: { prompt, session_id, ... }.  Key = session_id.lower()[:8].
set -u
# JSON string body (no quotes) of stdin, every control character escaped, not only backslash and quote: a TAB
# in the path broke the arm 1-3 documents (fixed 2026-11-24).
# Without python3 it falls back to the old two-character escape, so no path that parsed before breaks.
json_inner() { local s; s=$(cat); python3 -c 'import json,sys; sys.stdout.write(json.dumps(sys.argv[1], ensure_ascii=False)[1:-1])' "$s" 2>/dev/null || printf '%s' "$s" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g'; }

[[ "${SKIP_WORKING_PLAN_REMINDER:-0}" == "1" ]] && exit 0  # =1 only — a stray =0/=no must NOT bypass

INPUT="$(cat 2>/dev/null || true)"
# A keep-warm ping turn (prompt starts '[keep-warm]', .claude/hooks/keep-warm-gate.py) is a harness timer,
# not the owner: inject nothing, so the ping stays one cheap read.
printf '%s' "$INPUT" | grep -qE '"prompt"[[:space:]]*:[[:space:]]*"[[:space:]]*\[keep-warm\]' && exit 0

if command -v jq >/dev/null 2>&1; then
  SID=$(printf '%s' "$INPUT" | jq -r '.session_id // empty' 2>/dev/null)
else
  SID=$(printf '%s' "$INPUT" | grep -oE '"session_id"[[:space:]]*:[[:space:]]*"[^"]*"' | head -1 | sed 's/.*"\([^"]*\)"$/\1/')
fi

# No session id -> no file name to check; stay silent (avoid an un-clearable every-turn nag).
[ -z "$SID" ] && exit 0
SID8=$(printf '%s' "$SID" | tr '[:upper:]' '[:lower:]' | cut -c1-8)

DIR="${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel 2>/dev/null || pwd)}"

# Plan file exists for this session (any date suffix) -> the NOW-row check below, never the creation nag.
# Under bash an unmatched glob is passed literally, so ls fails and the nag fires.
if ls "$DIR"/plans/session-"${SID8}"-*.md >/dev/null 2>&1; then
  # NOW-ROW REMINDER (every session is reminded until it marks a row NOW): the status line's now row
  # (scripts/statusline.py now_line) shows the
  # plan row whose Status cell starts with the word NOW, and on 2026-11-11 0 of 30 session plans written
  # since 2026-11-04 carried one, so the row was blank in every seat but the one that marked it by hand.
  # ONE lookup and ONE predicate: this calls statusline.py's own session_plan_path + plan_file_now_item, so the
  # hook can never nag about a different file, or a different row shape, than the one the row reads.
  # Located from THIS file, not from $DIR, so a scratch project root (the smoke arms) still finds it.
  # Fails SILENT (exit 0, one stderr line): a broken helper must not become an every-turn nag; the smoke
  # FIRE arm is what proves the reminder is reachable. That stderr line reaches neither the model nor the
  # owner (exit 0), and arm 4 prints nothing at all on an error; both are accepted here on purpose: the
  # detector is the smoke FIRE arms, which pre-push runs on every change under .claude/hooks/.
  # LENGTH (arm 3): the measure is len() of exactly what plan_file_now_item returns, against NOW_MAX_CHARS
  # read from the module at run time, which is what now_line compares before it cuts (len(item) > room,
  # room never above NOW_MAX_CHARS). The "now" label and the stale-plan tail sit outside that cap, and a
  # terminal narrower than the cap cuts sooner; neither is measured here, because the cap is the setting the status line uses.
  # ARM 4 (NOW ROW REMINDER) runs inside the same python, only on the row that fits, and any error in it
  # prints NOW (silent), so it can never break arms 2 and 3. The payload reaches it on fd 3, never through
  # argv or the environment, where a large pasted prompt would hit the exec size limit. The prompt is
  # classified by keep-warm-gate.py HARNESS_PREFIXES, imported, never retyped (its SENTINEL is a member).
  SL="$(cd "$(dirname "$0")/../.." 2>/dev/null && pwd)/scripts/statusline.py"
  KWG="$(cd "$(dirname "$0")" 2>/dev/null && pwd)/keep-warm-gate.py"
  NOWSTATE=$(python3 - "$SL" "$DIR" "$SID8" "$KWG" <<'PY' 2>/dev/null 3<<<"$INPUT"
import importlib.util, json, os, sys, tempfile, time
def load(name, file):
    spec = importlib.util.spec_from_file_location(name, file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
m = load("statusline", sys.argv[1])
path = m.session_plan_path(sys.argv[2], sys.argv[3])
def remind(item):
    # The row text, when this hook first saw it, and the one line, on a prompt the owner typed.
    # sid8 here is 8 hex: session_plan_path matched it against PLAN_NAME, so it is safe in a file name.
    try:
        # Bounded: if the 3<<< redirect is ever lost, fd 3 is whatever the caller left open (/dev/urandom under
        # the smoke suite, measured), and an unbounded read() grows without end instead of failing.
        payload = json.loads(os.fdopen(3, encoding="utf-8", errors="replace").read(1 << 24))
        prompt = str(payload.get("prompt") or "").lstrip()
        gate = load("keep_warm_gate", sys.argv[4])
        # Two more shapes nobody types: the harness's bare resume line, and the peer-message frame the transcript
        # writes (keep-warm-gate.py META_TURN_STARTS); neither is in HARNESS_PREFIXES.
        owner = not (prompt.startswith(gate.HARNESS_PREFIXES) or prompt.rstrip().lower() == "auto resume"
                     or prompt.startswith("Another Claude session sent a message"))
        state_dir = os.environ.get("FF_STATE_DIR") or os.path.join(sys.argv[2], ".claude", "state")
        state_path = os.path.join(state_dir, "now-row-%s.json" % sys.argv[3])
        now = int(time.time())
        try:
            with open(state_path, encoding="utf-8") as fh:
                seen = json.load(fh)
            since = int(seen["since"]) if seen.get("text") == item else None
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            since = None
        fresh = since is None
        if fresh:  # first sighting, or the text changed: the row is at least as old as the plan's last edit
            since = min(now, int(os.path.getmtime(path)))
            tmp = None
            try:  # best effort: a state dir that cannot be written costs the age next turn, never the line
                os.makedirs(state_dir, exist_ok=True)
                fd, tmp = tempfile.mkstemp(dir=state_dir, prefix=".now-row-")
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    json.dump({"text": item, "since": since}, fh, ensure_ascii=False)
                os.replace(tmp, state_path)
            except (OSError, ValueError):
                if tmp:  # a write that failed after mkstemp leaves no .now-row-* temp behind
                    try:
                        os.unlink(tmp)
                    except OSError:
                        pass
        if not owner:
            return "NOW"
        age = "first seen just now" if fresh and now - since < 60 else "unchanged for " + m.duration(now - since)
        rel = os.path.relpath(path, sys.argv[2])
        ctx = ("\U0001F4CC NOW ROW — the now row of the status line reads: \u201c%s\u201d (%s). If this message"
               " changes what this session is working on, move the NOW mark in this turn (edit the row in %s);"
               " if it does not, leave it.") % (item, age, rel)
        doc = {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": ctx}}
        return "REMIND " + json.dumps(doc, ensure_ascii=False)
    except Exception:
        return "NOW"
if path is None:
    print("NOPLAN")
else:
    item = m.plan_file_now_item(path)
    if not item:
        print("NONE %d %s" % (m.NOW_MAX_CHARS, path))
    elif len(item) > m.NOW_MAX_CHARS:
        print("LONG %d %d %s" % (len(item), m.NOW_MAX_CHARS, path))
    else:
        print(remind(item))
PY
)
  NOWLEN=""; NOWMAX=""
  case "$NOWSTATE" in
    "NONE "*)
      REST="${NOWSTATE#NONE }"; NOWMAX="${REST%% *}"; PLAN="${REST#* }"
      case "$NOWMAX" in ''|*[!0-9]*) NOWMAX="" ;; esac
      if [ -z "$NOWMAX" ] || [ -z "$PLAN" ]; then
        echo "📍 working-plan-reminder: the NOW-row check could not run (helper ${SL}); staying silent." >&2; exit 0
      fi ;;
    "LONG "*)
      REST="${NOWSTATE#LONG }"; NOWLEN="${REST%% *}"; REST="${REST#* }"; NOWMAX="${REST%% *}"; PLAN="${REST#* }"
      case "$NOWLEN" in ''|*[!0-9]*) NOWLEN="" ;; esac
      case "$NOWMAX" in ''|*[!0-9]*) NOWMAX="" ;; esac
      if [ -z "$NOWLEN" ] || [ -z "$NOWMAX" ] || [ -z "$PLAN" ]; then
        echo "📍 working-plan-reminder: the NOW-row length check could not run (helper ${SL}); staying silent." >&2; exit 0
      fi ;;
    "REMIND {"*)
      # Arm 4: python built the whole document with json.dumps, so the row text needs no escaping here.
      printf '%s\n' "${NOWSTATE#REMIND }"; exit 0 ;;
    NOW|NOPLAN) exit 0 ;;
    *) echo "📍 working-plan-reminder: the NOW-row check could not run (helper ${SL}); staying silent." >&2; exit 0 ;;
  esac
  PLAN_JSON=$(printf '%s' "$PLAN" | json_inner)
  if [ -n "$NOWLEN" ]; then
    echo "📏 NOW ROW TOO LONG — the NOW row of ${PLAN} shows ${NOWLEN} characters and the status line cuts at ${NOWMAX}; injecting the reminder (self-clears the instant it fits)." >&2
    LONG_PAYLOAD=$(cat <<'JSON'
{
  "hookSpecificOutput": {
    "hookEventName": "UserPromptSubmit",
    "additionalContext": "📏 NOW ROW TOO LONG — the NOW row in the working plan of this session (__PLAN__) shows on the owner status line as item · status text that is __LEN__ characters long. The status line cuts that text at __MAX__ characters, so the owner sees it end in … and never reads the rest. In this turn, rewrite the row so item · status fits in __MAX__ characters: shorten the item (the first cell) and the status (the words after NOW in the second cell). Move what you cut into the third cell or a row below rather than deleting it: the third cell is not shown on the status line, so it is not counted. The row should say what is in progress NOW, in a few words: | <item> | NOW <what is happening> | ... |. This re-injects every turn until the row fits; it is silenced only for a genuine one-shot run, by SKIP_WORKING_PLAN_REMINDER=1 in the LAUNCH environment."
  }
}
JSON
)
    # The plan path goes in LAST: a path that itself contains __LEN__ or __MAX__ must keep that text.
    LONG_PAYLOAD=${LONG_PAYLOAD//__LEN__/"$NOWLEN"}
    LONG_PAYLOAD=${LONG_PAYLOAD//__MAX__/"$NOWMAX"}
    LONG_PAYLOAD=${LONG_PAYLOAD//__PLAN__/"$PLAN_JSON"}
    printf '%s\n' "$LONG_PAYLOAD"
    exit 0
  fi
  echo "📍 NO NOW ROW — ${PLAN} has no row whose Status cell starts with NOW, so the status line shows nothing for this session; injecting the reminder (self-clears the instant one exists)." >&2
  NOW_PAYLOAD=$(cat <<'JSON'
{
  "hookSpecificOutput": {
    "hookEventName": "UserPromptSubmit",
    "additionalContext": "📍 NO NOW ROW — this session has a working plan (__PLAN__) but no table row whose SECOND cell starts with the word NOW (the status line reads the second cell only, so a table led by a # column never counts), so the owner sees nothing for this session in the now row of his status line (every session is reminded until it marks one). In this turn, mark exactly ONE row as the thing this session is doing right now: | <item> | NOW <what is happening> | ... |. Keep item · status within __MAX__ characters, or the status line cuts it. Waiting counts: NOW waiting on the hub verdict, NOW waiting on the owner. Move the mark in the same edit that changes what you are doing; a mark left on finished work shows old work as current, which is worse than none. This re-injects every turn until a NOW row exists; it is silenced only for a genuine one-shot run, by SKIP_WORKING_PLAN_REMINDER=1 in the LAUNCH environment."
  }
}
JSON
)
  # The plan path goes in LAST, for the same reason as in the too-long reminder above.
  NOW_PAYLOAD=${NOW_PAYLOAD//__MAX__/"$NOWMAX"}
  NOW_PAYLOAD=${NOW_PAYLOAD//__PLAN__/"$PLAN_JSON"}
  printf '%s\n' "$NOW_PAYLOAD"
  exit 0
fi

TODAY=$(date +%Y-%m-%d)

# Human-visible nag (stderr; transcript only — NOT the load-bearing path). Names the directory
# searched, so a wrong-root state reads as "wrong root", never as "no plan".
echo "📋 WORKING PLAN NOT CREATED — no ${DIR}/plans/session-${SID8}-*.md; injecting the directive into the agent's context (self-clears the instant that file exists)." >&2

# Model-visible directive (stdout JSON additionalContext) — THE load-bearing path.
# QUOTED heredoc: the prose is LITERAL, so a dollar, backtick or apostrophe in it can neither
# expand nor substitute (measured on the unquoted form: a dollar-19 gave ZERO bytes at exit 0,
# silent total loss; a backtick silently deleted a filename with valid JSON). The three
# placeholders land via bash pattern substitution with a QUOTED replacement, which is literal on every
# bash (unquoted, bash 5.2+ reads its backslashes and ampersands) — no sed/awk delimiter hazard. A double quote in the prose STILL breaks the JSON: the smoke
# parse arm guards that, and __DIR__ is JSON-escaped before substitution.
PAYLOAD=$(cat <<'JSON'
{
  "hookSpecificOutput": {
    "hookEventName": "UserPromptSubmit",
    "additionalContext": "📋 WORKING PLAN NOT CREATED — standing directive, not yet done this session. Every interactive session opens its working-plan file on the FIRST message (same mechanism as mail-listen). Searched __DIR__/plans/ for session-__SID8__-*.md and found none — if that directory is not the repo root, the hook resolved the wrong root: say so, and do not create a plans/ tree there. ACT NOW, before continuing the user's task: write plans/session-__SID8__-__TODAY__.md at the repo root — the arc in a few lines, the live item table (Item / Status / one-liner), the REVIEW LEDGER (REVIEWED / PENDING / NOT SENT per work unit), a ## Backlog items section (empty until work on a BACKLOG entry starts), and the closability block, with exactly ONE live row whose Status cell starts with the word NOW (what this session is doing right now, in a few words; the owner status line shows it and cuts item · status at NOW_MAX_CHARS in scripts/statusline.py); no number an instrument can derive — write the command instead. Update it AT every state change, including events you did not author (a verdict arriving, a peer commit, an owner ruling); corrections REPLACE the text they correct. This directive re-injects every turn and self-clears the instant the file exists. It is silenced only for a genuine one-shot / non-interactive run, by SKIP_WORKING_PLAN_REMINDER=1 in the LAUNCH environment — if you are reading this it was not set, and nothing exported from inside the session can reach a harness-spawned hook."
  }
}
JSON
)
DIR_JSON=$(printf '%s' "$DIR" | json_inner)
# Every replacement below is QUOTED: bash 5.2+ (patsub_replacement, on by default) reads an unquoted
# replacement's backslashes as escapes and its & as the matched text, so a plan path holding \ or &
# broke the JSON on Linux CI while macOS bash 3.2 passed. Quoted, both agree.
PAYLOAD=${PAYLOAD//__SID8__/"$SID8"}
PAYLOAD=${PAYLOAD//__TODAY__/"$TODAY"}
PAYLOAD=${PAYLOAD//__DIR__/"$DIR_JSON"}
printf '%s\n' "$PAYLOAD"

exit 0
