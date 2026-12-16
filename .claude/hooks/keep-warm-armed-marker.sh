#!/usr/bin/env bash
# PostToolUse(CronCreate) — record that THIS session armed its keep-warm timer.
#
# Pairs with keep-warm-arm-reminder.sh (UserPromptSubmit): that hook re-surfaces the
# `/keep-warm on` directive every turn UNTIL armed; this hook writes the per-session
# marker that SELF-SILENCES it the moment the agent's CronCreate for the timer lands.
# The mirror of mail-listen-armed-marker.sh, built because keep-warm shipped
# (2026-10-06) with only the one-line SessionStart directive, the exact shape the
# mail-listen pair exists to back up: one session (2026-10-18) armed the mail
# listener and the working plan on turn 1 — both have every-turn reminders — and
# never armed keep-warm, so its cache went cold over a multi-hour gap.
#
# Prevents: the missed-arm gap (possession != application), keep-warm leg.
# WARN-tier infra: writes a marker, never blocks. Always exit 0.
# Stdin JSON shape: { session_id, agent_id (sub-agents only), tool_name, tool_input: { cron, prompt, ... },
#   tool_response: { id, humanSchedule, recurring, durable, nextFireAt }, ... } (a FAILED call never reaches this hook: Claude Code
#   2.1.332 runs only the PostToolUseFailure chain from the tool-call catch block, whose payload carries `error`, no tool_response)
# Marker key = session_id.lower()[:8] — the project-wide convention.
set -u
INPUT="$(cat 2>/dev/null || true)"

if command -v jq >/dev/null 2>&1; then
  SID=$(printf '%s' "$INPUT" | jq -r '.session_id // empty' 2>/dev/null)
  PROMPT=$(printf '%s' "$INPUT" | jq -r '.tool_input.prompt // empty' 2>/dev/null)
  RECURRING=$(printf '%s' "$INPUT" | jq -r '.tool_input.recurring' 2>/dev/null)   # not `// empty`: jq's // swallows false
  AGENT=$(printf '%s' "$INPUT" | jq -r '.agent_id // empty' 2>/dev/null)
  # The new job's id. PostToolUse hands the hook the tool's structured output (hooks reference, "PostToolUse input"),
  # which for CronCreate is {id, humanSchedule, recurring, durable, nextFireAt}: the transcript's toolUseResult on every
  # CronCreate of one long session, and the object CronCreateTool's result text is built from in Claude Code 2.1.332
  # ("Scheduled recurring job ${e.id} ..."). A failed call fires PostToolUseFailure, not this hook; a string response
  # carrying the success text is still read for the id, defensively, and any other string reads as no id.
  RESP=$(printf '%s' "$INPUT" | jq -r '.tool_response | if type == "object" then (.id // empty | tostring) elif type == "string" then . else empty end' 2>/dev/null | head -c 4096)
else
  SID=$(printf '%s' "$INPUT" | grep -oE '"session_id"[[:space:]]*:[[:space:]]*"[^"]*"' | head -1 | sed 's/.*"\([^"]*\)"$/\1/')
  PROMPT=$(printf '%s' "$INPUT" | grep -oE '"prompt"[[:space:]]*:[[:space:]]*"[^"]*' | head -1 | sed 's/^"prompt"[[:space:]]*:[[:space:]]*"//')
  RECURRING=$(printf '%s' "$INPUT" | grep -qE '"recurring"[[:space:]]*:[[:space:]]*false' && echo false)
  # Without jq no job id is read, so nothing is recorded or moved and no deletion is ever named: one parser decides
  # which id keep-warm may delete (a grep twin here read a 9-hex id and an error string that quoted the success text).
  AGENT='' RESP=''
fi
# A one-shot fires once and deletes itself: it is not a timer, so it must not silence the reminder.
[ "$RECURRING" = "false" ] && exit 0
# The gate lstrips the prompt before matching its SENTINEL; match the same way, or a timer the gate
# recognises writes no marker and the reminder re-fires on every prompt.
PROMPT="${PROMPT#"${PROMPT%%[![:space:]]*}"}"

# Only the keep-warm timer counts: its prompt opens with the gate's SENTINEL
# (keep-warm-gate.py), the same words the skill tells the agent to use verbatim.
case "$PROMPT" in
  "[keep-warm] automated cache keep-alive"*) ;;
  *) exit 0 ;;
esac

[ -z "$SID" ] && exit 0
SID8=$(printf '%s' "$SID" | tr '[:upper:]' '[:lower:]' | cut -c1-8)

DIR="${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel 2>/dev/null || pwd)}"
STATE="${FF_STATE_DIR:-$DIR/.claude/state}"
mkdir -p "$STATE" 2>/dev/null || true
_kw_now=$(date +%s)
# The job's id, in keep-warm-timer-id-<sid8>, and the id of the timer a renewal replaced, in keep-warm-old-timer-<sid8>
# (when keep-warm renews itself, the next ping also deletes the old timer). keep-warm-gate.py names one CronDelete of that old id on the next passing ping, and keep-warm-tool-deny.sh
# admits exactly that call. Its own files rather than a second line in the armed marker: session-start.sh drops the
# armed marker on every resume and the skill's step 3 re-creates it empty, while the id must outlive a resume (the job
# does), as keep-warm-timer-created-<sid8> does; and the readers of the armed marker's first line stay as they are.
# A renewal is told apart by the tool block's own admission: spending the renew marker leaves keep-warm-renewed-<sid8>
# stamped with the ping's turn epoch, so a main-session timer CronCreate that finds it, tied to the live turn marker, IS
# the renewal, and the job it replaces is still alive until its 7-day expiry. Outside a ping the skill arms a timer only once it has found no keep-warm job, or
# has deleted the stale one (/keep-warm on steps 3-4, /keep-warm status), so any old-timer record is spent and removed.
# A call that returned no readable id (an output shape this hook cannot read) records none and moves nothing:
# keep-warm never deletes a job by a guess. The old-timer body is "<id> <its creation epoch>", the epoch read from
# keep-warm-timer-created-<sid8> before this call rewrites it below, so the gate can drop the record once that job
# has expired on its own.
NEWID=''
if [[ "$RESP" =~ ^[0-9a-f]{8}$ ]]; then
  NEWID="$RESP"
elif [[ "$RESP" =~ ^Scheduled\ recurring\ job\ ([0-9a-f]{8})[^0-9a-f] ]]; then
  NEWID="${BASH_REMATCH[1]}"
fi
_kw_idf="$STATE/keep-warm-timer-id-${SID8}"
_kw_oldf="$STATE/keep-warm-old-timer-${SID8}"
if [ -n "$AGENT" ]; then
  :   # a sub-agent's job is not this session's timer: the recorded id, any old-timer record and the renewal proof stay as they are
elif [ -z "$NEWID" ]; then
  rm -f "$_kw_idf" 2>/dev/null
else
  # The renewal is the CronCreate keep-warm-tool-deny.sh admitted on this ping: its spend renames the renew marker to
  # keep-warm-renewed-<sid8>, body the turn epoch. Read that proof, not a copy of the tool block's turn-marker window.
  # Only a main-session call reaches here (the sub-agent branch above), so only a main-session call consumes it.
  _kw_renewal=0
  _kw_tm=$(head -c 32 "$STATE/keep-warm-turn-${SID8}" 2>/dev/null | tr -dc '0-9')
  _kw_rn=$(head -c 32 "$STATE/keep-warm-renewed-${SID8}" 2>/dev/null | tr -dc '0-9')
  rm -f "$STATE/keep-warm-renewed-${SID8}" 2>/dev/null
  [[ "$_kw_rn" =~ ^[1-9][0-9]{8,10}$ ]] && [ "$_kw_rn" = "$_kw_tm" ] && _kw_renewal=1
  if [ "$_kw_renewal" = 1 ]; then
    _kw_prev=$(head -n 1 "$_kw_idf" 2>/dev/null | awk '{print $1}')
    _kw_pc=$(head -n 1 "$STATE/keep-warm-timer-created-${SID8}" 2>/dev/null | awk '{print $1}')
    [[ "$_kw_pc" =~ ^[1-9][0-9]{8,10}$ ]] || _kw_pc=''
    if [[ "$_kw_prev" =~ ^[0-9a-f]{8}$ ]] && [ "$_kw_prev" != "$NEWID" ]; then
      _kw_tmp="$STATE/.keep-warm-old-timer-${SID8}.$$"
      printf '%s %s\n' "$_kw_prev" "$_kw_pc" > "$_kw_tmp" 2>/dev/null && mv -f "$_kw_tmp" "$_kw_oldf" 2>/dev/null \
        || rm -f "$_kw_tmp" 2>/dev/null
    fi
  else
    rm -f "$_kw_oldf" 2>/dev/null
  fi
  _kw_tmp="$STATE/.keep-warm-timer-id-${SID8}.$$"
  printf '%s\n' "$NEWID" > "$_kw_tmp" 2>/dev/null && mv -f "$_kw_tmp" "$_kw_idf" 2>/dev/null || rm -f "$_kw_tmp" 2>/dev/null
fi
# The body is the job's creation time, epoch seconds. A recurring job dies 7 days
# after it is created, and every other writer of this file only touches it (keep-warm SKILL.md step 3 after a compaction,
# a CronList that finds the job), which moves the mtime and never the body. So the age that keep-warm-arm-reminder.sh
# and keep-warm-gate.py read is the timer's own, not the last touch: on one session the touch 12 h after creation
# kept the reminder silent for 12 h past the job's death. Written through a temp file and a rename, so a reader never
# sees a half-written body.
_kw_tmp="$STATE/.keep-warm-armed-${SID8}.$$"
printf '%s\n' "$_kw_now" > "$_kw_tmp" 2>/dev/null && mv -f "$_kw_tmp" "$STATE/keep-warm-armed-${SID8}" 2>/dev/null \
  || { rm -f "$_kw_tmp" 2>/dev/null; touch "$STATE/keep-warm-armed-${SID8}" 2>/dev/null; }
# The same epoch again in keep-warm-timer-created-<sid8>, which only the next timer CronCreate rewrites. session-start.sh
# drops the armed marker on every resume (and session-end.sh on an exit); the skill's step 3 then re-creates it EMPTY
# around the job the resume restored, so without this copy each resume hands the age back to the mtime, and a resume
# more than a day into the job's life means the 6-day renewal can never fire before the 7-day expiry
# (resumes landed a median 2.4-2.9 days apart on four long seats, 2026-10-31..11-27).
_kw_tmp="$STATE/.keep-warm-timer-created-${SID8}.$$"
printf '%s\n' "$_kw_now" > "$_kw_tmp" 2>/dev/null && mv -f "$_kw_tmp" "$STATE/keep-warm-timer-created-${SID8}" 2>/dev/null \
  || rm -f "$_kw_tmp" 2>/dev/null
exit 0
