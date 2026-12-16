#!/usr/bin/env bash
# PreToolUse (all tools) — deny every MAIN-SESSION tool call on a keep-warm ping turn (2026-10-06), but for
# the one call a recovery, renewal or deletion ping may make (below).
#
# WHY: a keep-alive turn exists only to read the cached prefix. Keep-warm needs a hard stop
# on tools: a ping that runs tools spends real usage
# and can act on directives injected that turn while the owner is away.
#
# HOW: keep-warm-gate.py writes .claude/state/keep-warm-turn-<sid8> when it PASSES a ping and removes it
# on the next prompt of any kind. While the marker exists (and is under 30 minutes old) every tool call
# from the main session is denied, except the one call a recovery, renewal or deletion ping earns
# (below). A SUB-AGENT's call carries "agent_id" in its payload and is never denied: a background agent
# of this session must keep working through a ping.
#
# COST: this runs on every tool call fleet-wide, so the common path is one file test and exit — no jq,
# no python. Fail-open everywhere: no marker, no session id, a stale marker -> allow.
set -u
[[ "${SKIP_KEEP_WARM:-0}" == "1" ]] && exit 0
ROOT="${CLAUDE_PROJECT_DIR:-$(git rev-parse --show-toplevel 2>/dev/null || pwd)}"
state_dir="${FF_STATE_DIR:-$ROOT/.claude/state}"
# Cheapest exit first: no turn marker for ANY session -> nothing to decide.
compgen -G "$state_dir/keep-warm-turn-*" >/dev/null 2>&1 || exit 0

INPUT="$(cat 2>/dev/null || true)"
# Top-level keys only: the harness writes session_id and agent_id BEFORE tool_input (2.1.292 `Ad`), so a key
# of the same name inside a tool's arguments must not decide (an "agent_id" there used to lift the block).
TOP="${INPUT%%\"tool_input\"*}"
field() { printf '%s' "$TOP" | grep -oE "\"$1\"[[:space:]]*:[[:space:]]*\"[^\"]*\"" | head -1 | sed 's/.*"\([^"]*\)"$/\1/'; }
[ -n "$(field agent_id)" ] && exit 0
SID=$(field session_id)
[[ "$SID" =~ ^[a-zA-Z0-9_-]+$ ]] || exit 0
SID8=$(printf '%s' "$SID" | tr '[:upper:]' '[:lower:]' | cut -c1-8)
marker="$state_dir/keep-warm-turn-$SID8"
[ -f "$marker" ] || exit 0
since=$(head -c 32 "$marker" 2>/dev/null | tr -dc '0-9')
# Only an epoch the gate wrote can deny. Empty, non-numeric, zero-led ("0800" is a bash octal error) or overflowing
# content used to skip the TTL and deny with no end; it reads as stale now, as the header promises.
[[ "$since" =~ ^[1-9][0-9]{8,10}$ ]] || exit 0
now=$(date +%s)
# 30 minutes, not 10: since a ping may carry the session over the
# compact point, the compaction runs inside the ping turn, and one in 2,759 measured compactions ran over 10 minutes
# (max 13.6); a marker aged out mid-compaction would let that turn act on the recovery directives with the owner away.
[ $(( now - since )) -gt 1800 ] && exit 0
# A stamp in the future (clock stepped back, a leaked KEEP_WARM_NOW) would deny with no end: read it as stale.
[ $(( since - now )) -gt 120 ] && exit 0
# admit EPOCH MARKER DEST PREDICATE ARG: the one admission the three exception markers below share. True only when EPOCH
# (the body of the marker) is the epoch of this ping turn, the call passes the python PREDICATE (given ARG), and MARKER
# is spent by a rename to DEST, so two racing calls cannot both pass. The tie to the turn epoch is the whole age check:
# the turn marker passed the 30-minute and future-stamp tests just above, so a marker equal to it passes them too.
# No python3, or any parse doubt, is false.
admit() {
  local epoch="$1"
  local marker="$2"
  local dest="$3"
  local predicate="$4"
  local arg="$5"
  [[ "$epoch" =~ ^[1-9][0-9]{8,10}$ ]] && [ "$epoch" = "$since" ] || return 1
  printf '%s' "$INPUT" | python3 -I -c "$predicate" "$arg" 2>/dev/null && mv -f "$marker" "$dest" 2>/dev/null
}
# Recovery ping (2026-11-06): keep-warm-gate.py writes
# keep-warm-recovery-<sid8> on the one ping that must re-arm a mail listener left dead after a safety refusal.
# That ping may make one Monitor call running the mail listener from THIS project root, nothing else, and the
# call spends the marker. The marker must carry the same epoch as the turn marker, so it never outlives the ping
# that earned it; the spend is a rename, so two racing calls cannot both pass. No python3, or any parse doubt,
# means deny.
rmarker="$state_dir/keep-warm-recovery-$SID8"
if [ -f "$rmarker" ]; then
  rs=$(head -c 32 "$rmarker" 2>/dev/null | tr -dc '0-9')
  if admit "$rs" "$rmarker" "$rmarker.spent.$$" 'import json, re, sys
d = json.load(sys.stdin)
i = d.get("tool_input") if isinstance(d.get("tool_input"), dict) else {}
c = i.get("command")
ok = (d.get("tool_name") == "Monitor" and "ws" not in i and isinstance(c, str)
      and re.fullmatch(r"(cd " + re.escape(sys.argv[1]) + r" && )?python3 scripts/session-manifest\.py mail-listen --poll [0-9]+( --rebroadcast-hours [0-9]+)?", c))
sys.exit(0 if ok else 1)' "$ROOT"; then
    rm -f "$rmarker.spent.$$"
    exit 0
  fi
fi
# Renewal ping (2026-11-28): keep-warm-gate.py writes keep-warm-renew-<sid8> on the one ping
# that must replace a timer at least 6 days old, before Claude Code's 7-day expiry deletes it. That ping may make one
# CronCreate call whose cron is the gate's TIMER_CRON and whose prompt is the timer prompt the gate's timer_prompt()
# reads from the keep-warm SKILL.md (both imported from the gate itself, so the two hooks hold one copy), recurring and
# session-only, no other argument; leading and trailing ASCII whitespace of the prompt aside (space, tab, CR, LF: the set
# keep-warm-armed-marker.sh strips too, so an admitted timer always re-stamps the armed marker), character for character. The
# same admit() as the recovery marker above; no python3, a missing gate, or any parse doubt, means deny.
nmarker="$state_dir/keep-warm-renew-$SID8"
if [ -f "$nmarker" ]; then
  ns=$(head -c 32 "$nmarker" 2>/dev/null | tr -dc '0-9')
  # the spent marker stays as keep-warm-renewed-<sid8>: keep-warm-armed-marker.sh reads it as the proof that the
  # CronCreate it sees is this admitted renewal, and removes it
  if admit "$ns" "$nmarker" "$state_dir/keep-warm-renewed-$SID8" 'import importlib.util, json, sys
spec = importlib.util.spec_from_file_location("kw_gate_for_deny", sys.argv[1])
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)
want = g.timer_prompt()
d = json.load(sys.stdin)
i = d.get("tool_input") if isinstance(d.get("tool_input"), dict) else {}
p = i.get("prompt")
ok = (d.get("tool_name") == "CronCreate" and isinstance(want, str) and set(i) <= {"cron", "prompt", "recurring", "durable"}
      and i.get("cron") == g.TIMER_CRON and isinstance(p, str) and p.strip(" \t\r\n") == want
      and i.get("recurring", True) is True and i.get("durable", False) is False)
sys.exit(0 if ok else 1)' "$(dirname "${BASH_SOURCE[0]}")/keep-warm-gate.py"; then
    exit 0
  fi
fi
# Deletion ping (2026-11-28):
# keep-warm-gate.py writes keep-warm-delete-<sid8>, body "<turn epoch> <job id>", on the one ping after a renewal that
# must delete the timer it replaced. That ping may make one CronDelete whose only argument is that id, nothing else. The
# same admit() as the two markers above; a spent marker also removes keep-warm-old-timer-<sid8>, the
# record the gate read the id from, so no later ping names the same deletion again. No python3, or any parse doubt,
# means deny.
dmarker="$state_dir/keep-warm-delete-$SID8"
if [ -f "$dmarker" ]; then
  dline=$(head -c 64 "$dmarker" 2>/dev/null | head -n 1)
  ds='' did='' drest=''
  read -r ds did drest <<< "$dline"
  if [[ "$did" =~ ^[0-9a-f]{8}$ ]] && [ -z "$drest" ] && admit "$ds" "$dmarker" "$dmarker.spent.$$" 'import json, sys
d = json.load(sys.stdin)
i = d.get("tool_input") if isinstance(d.get("tool_input"), dict) else {}
ok = d.get("tool_name") == "CronDelete" and set(i) == {"id"} and i.get("id") == sys.argv[1]
sys.exit(0 if ok else 1)' "$did"; then
    rm -f "$dmarker.spent.$$" "$state_dir/keep-warm-old-timer-$SID8"
    exit 0
  fi
fi
printf '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"%s"}}\n' \
  "keep-warm ping turn: no tool calls. Reply with exactly [keep-warm] and end the turn. If this turn is NOT a [keep-warm] ping (an owner request, an agent result), the turn marker is stale: say that in one line instead; the next owner message clears it, or remove .claude/state/keep-warm-turn-$SID8."
exit 0
