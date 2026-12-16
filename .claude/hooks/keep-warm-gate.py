#!/usr/bin/env python3
"""UserPromptSubmit — the /keep-warm gate (on once the keep-warm-enabled switch file exists).

WHY. The main conversation's prompt cache lives one hour on a subscription. A session left idle past
that hour pays a full re-cache of its whole context on the next message (~936k base-input-equivalent
at a 480k context), while one keep-alive request that READS the cached prefix
costs ~36k and restarts the hour.

HOW. A recurring in-session CronCreate job (armed by SessionStart / the /keep-warm skill) submits a
prompt starting with SENTINEL every 15 minutes. This hook decides, at fire time, whether that fire
becomes a paid turn:
  * BLOCK -> the prompt never reaches the model: zero tokens (probed 2026-10-06 in a throwaway
             project: a blocked prompt returned num_turns 0, every usage field 0, cost $0).
  * PASS  -> one minimal turn that reads the cached prefix and resets its hour. Prints NOTHING
             (one exception: the recovery line, below), because the cron prompt itself carries the
             instruction; a quiet pass is the point.
Every non-sentinel prompt only updates state and exits 0 silently.

THE RULES:
  * due window   — the status line's cache countdown (cache_expires_at) shows 9..27 minutes left (1..19 earlier), so with
                   the 15-minute timer (7,22,37,52) the ping lands 33-51 minutes after the last request (41-59
                   earlier), always before the harness's own idle compaction, which summarises a 200,000+ token
                   session about 54 minutes after its last request (settings reference, `idleCompaction`, on by
                   default; measured to START 53.8-54.0 min after the last request in 3 fires here (the compact_boundary record lands 2-3 min later, when the summary finishes), blocked ticks in between — a blocked tick is not
                   activity). The window moved because a late FIRST ping was losing to it
                   — under 1..19 the first ping after a request landed at 41-59 min, under 9..27 at 33-48;
                   passed pings then sit on the tick lattice 45 min apart under either window, so the move changes
                   only that first ping. After the stop rule the idle compaction is expected to end the window warm
                   (provisional: the only stop-rule end on record did not compact).
                   (the */5 tick printed a 'blocked by hook' line 12x an hour; a hook's suppressOutput does NOT hide it,
                   tested live; the window is wider than the tick so one tick always lands in it; 18 wide (19 not 16 when the window was 1..19) leaves period +
                   2x the cron jitter, and at 16 the slack was zero; the countdown, not a faster tick, picks the
                   moment, so a 15-minute timer is enough).
                   No fresh countdown -> fallback: the last main request is 33..51 min old (51 exclusive; 31..58 earlier).
  * off-states   — SKIP_KEEP_WARM=1, no fleet switch (.claude/state/keep-warm-enabled) and no pilot marker
                   for this session, /keep-warm off, /standby, /pause (unless its keep-warm window is
                   open; /pause --cold writes none), a pending post-compact recovery (a marker whose compaction
                   was only PREPARED — the deferral script's rule() says DEFERRED: no compact_boundary at or after the
                   recovery floor — is NOT one; any other verdict or an error keeps the block), the
                   cache on the 5m tier
  * usage limit  — 5-hour usage >= 100% (read from the status line's state file) -> no ping, it would be refused.
                   The 95% "let it go cold" ceiling was REMOVED: near the limit is when
                   a warm cache matters most — a cold re-cache costs ~26 pings and lands on the little budget left
  * context      — NOT a rule: a ping near or past the
                   auto-compact point passes and compacts while the cache is warm. The fire line logs
                   context_tokens and compact_left
  * stop rule    — 14 passed pings in a row with no owner message (about 11-12 hours away at one ping per 45 min — passed pings sit on the 15-minute tick lattice; 17 for about an hour on a false "~42 min apart" premise, measured and reverted); lifted inside a /pause keep-warm
                   window, which instead ends 12 hours after the pause (the epoch /pause writes)
  * switch       — a ping that came back as a full re-cache (an account switch killed the cache, or it
                   expired) stops keep-warm for the session until the owner speaks
  * recovery     — a passing ping whose session went deaf after a safety refusal prints ONE additionalContext
                   line telling that ping to re-arm the mail listener, and writes keep-warm-recovery-<sid8> so the
                   tool block lets exactly that one Monitor call through; a session that is in or is compacted
                   with its mail listener shut down on purpose, waiting on the owner's message, is never touched. See
                   refused_listener_expiry() for the narrow trigger.
  * renewal      — a passing ping whose timer is at least 6 days old (RENEW_AGE_S; Claude Code deletes a recurring job
                   at 7) prints ONE additionalContext line, also tagged `[keep-warm] RECOVERY`, naming one CronCreate of
                   a fresh timer with the exact timer prompt and cron, and writes keep-warm-renew-<sid8>, so the tool
                   block lets exactly that call through. The age is the
                   CronCreate epoch keep-warm-armed-marker.sh records (timer_age()). A ping owing both lines prints the
                   listener recovery and defers the renewal to the next passing ping. A fire under DUP_PASS_S after a
                   pass blocks: the old timer still fires until it is deleted or expires. From FORCE_RENEW_AGE_S (6.5
                   days) a due renewal lets a ping pass with the cache still fresh, so a busy seat cannot cross day 7
                   unrenewed.
  * deletion     — the next passing ping after a renewal prints ONE `[keep-warm] RECOVERY` line naming one CronDelete
                   of the timer the renewal replaced, and writes keep-warm-delete-<sid8> (body: the turn epoch and that
                   id), so the tool block lets exactly that call through (so a renewed session's screen gets about 3 extra
                   lines instead of about 96). The id is the one keep-warm-armed-marker.sh moved into keep-warm-old-timer-<sid8> on
                   the renewal's CronCreate (old_timer(), deletion_due()). Order on one ping: listener recovery, then renewal, then
                   deletion; one line per ping, the others deferred to the next passing ping. Same exclusions as the
                   renewal. The record is dropped once its job has expired on its own, or when it names the current timer.
  * refusal notice — every timer tick that reaches the transcript (passed or blocked, every 15 minutes) posts
                   ONE desktop notification when the newest turn was refused, whatever turn it was, once per refusal; refusals inside
                   one tick share one:
                   notify_refusal() / notify_owner(). Ticks the off-states block earlier never reach it, except
                   a tick blocked on a post-compact recovery still pending (every deferral verdict but DEFERRED)
                   and a tick blocked by a stop (the stop rule or the switch rule), which post it too
                   (since 2026-11-08: refusals cluster right after a compaction).

FAIL CLOSED on the sentinel path: any error BLOCKS (a broken gate must never turn fires into paid
turns). FAIL OPEN everywhere else: an owner prompt is never blocked by a gate bug.

STATE. .claude/state/keep-warm-<sid8>.json (gate state), keep-warm-turn-<sid8> (marks a passed ping
so keep-warm-tool-deny.sh denies every main-session tool call on that turn), keep-warm-recovery-<sid8>,
keep-warm-renew-<sid8> and keep-warm-delete-<sid8> (the one call a recovery, renewal or deletion ping may make),
keep-warm-timer-id-<sid8> and keep-warm-old-timer-<sid8> (written by keep-warm-armed-marker.sh), keep-warm-renewed-<sid8>
(a spent renew marker, the proof keep-warm-armed-marker.sh reads), keep-warm-off-<sid8>,
keep-warm-pause-<sid8> (body: epoch the /pause keep-warm window ends; /pause writes it by default, --cold does not). Log:
.claude/logs/keep-warm-fires.jsonl, one line per sentinel fire.
"""
import datetime
import json
import math
import os
import re
import subprocess
import sys
import time

# The timer prompt's first words, not the bare tag: an owner message that merely starts "[keep-warm]"
# (quoting a ping reply) must stay an owner prompt. The three reminder hooks' early exits key on the bare tag,
# a looser prefix that only skips advisories. scripts/keep-warm-gate-test.py reds if the timer text drifts.
SENTINEL = '[keep-warm] automated cache keep-alive'
# A prompt with one of these prefixes is the harness, not the owner. The list matches
# scripts/queued-directive-residue-scan.py; it deliberately DIFFERS from standby-resume-check.sh,
# which classes an `[Owner-authorized` one-shot prompt as the owner's own
# authorization (it ends a park) — for this gate a cron firing is still not the owner speaking,
# so it stays a harness prompt here and never clears a stop.
HARNESS_PREFIXES = ('<task-notification>', '<cross-session-message', '<agent-message', '[Owner-authorized',
                    '# Autonomous loop', 'Your claude.ai usage limit', SENTINEL)


def env_num(name, default, cast=float):
    """A malformed tunable falls back to its default. Parsed at import, a ValueError would exit 1 before
    the fail-closed handler exists, and the harness treats exit 1 as non-blocking: every fire would pass."""
    try:
        v = cast(os.environ.get(name, default))
        if not math.isfinite(v):     # 'nan' parses, and every comparison against it is False: fail open
            raise ValueError(name)
        return v
    except ValueError:
        return cast(default)


MIN_LEFT_S = env_num('KEEP_WARM_MIN_LEFT_MIN', '9') * 60    # 1 earlier (idle compaction, header)
MAX_LEFT_S = env_num('KEEP_WARM_MAX_LEFT_MIN', '27') * 60   # 19 earlier; the window stays 18 min wide
MIN_GAP_S = env_num('KEEP_WARM_MIN_GAP_MIN', '33') * 60     # 31 earlier
MAX_GAP_S = env_num('KEEP_WARM_MAX_GAP_MIN', '51') * 60     # 58 earlier
STOP_PINGS = env_num('KEEP_WARM_STOP_PINGS', '14', int)     # passed pings sit on the 15-min tick lattice, 45 min apart in both windows, so 14 keeps ~11.5 h
USAGE_CEILING = env_num('KEEP_WARM_USAGE_CEILING', '100')   # the limit itself
# No context guard: a ping may carry the session over the auto-compact point, because there is nothing to keep
# warm once a fully loaded context goes stale, and that is the most expensive case keep-warm exists to prevent.
# Earlier a ping was blocked within a
# headroom of the point (1,500 tokens from 2026-10-17, 3% of it before), so a session idling there went cold at
# its largest. The fire line still records the context and the tokens left before the point.
STATUS_FRESH_S = 15 * 60
TAIL_BYTES = 2_000_000
# Timer renewal: when the timer is 6 days old, the keep-warm ping itself replaces it with a fresh one. Claude Code
# deletes a recurring CronCreate job 7 days after it is created (docs, "Scheduled tasks", seven-day expiry); one
# session's timer died that way on 2026-11-28 with the owner away and nothing left to re-arm it. A passing ping on a
# timer at least RENEW_AGE_S old names one CronCreate of a fresh timer. 6 days leaves a full day of margin: passed
# pings land about every 45 minutes while the owner is away, so a failed or
# skipped renewal is retried roughly 30 times before the old job dies.
TIMER_CRON = '7,22,37,52 * * * *'   # keep-warm SKILL.md step 4; scripts/keep-warm-gate-test.py reds on a drift
TIMER_EXPIRY_S = 7 * 86400
RENEW_AGE_S = 6 * 86400
# A seat kept busy (mail-woken turns, the owner's own messages) can see only "cache fresh" blocks for a day or more:
# measured 3 of 77 sessions with 24 h+ of them in a row. From FORCE_RENEW_AGE_S a renewal
# that is due lets the ping pass even with the cache fresh, so no seat crosses day 7 without one; the cost is one
# cache-read ping per 7 days per seat, and the half day left still holds about 30 more ticks to retry on.
FORCE_RENEW_AGE_S = int(6.5 * 86400)
# A renewal leaves two timers until the old one expires (at most a day). Both fire each tick, a minute or two apart; the
# second fire is not due once the status line has seen the first ping's request, but the status line can lag. A pass is
# never legitimate this soon after another (each pass is a request, and the window needs 33 minutes since the last
# one), so a fire under DUP_PASS_S after a pass blocks: without it a second timer could double the passes and bring the
# stop rule in at about 6 hours instead of about 12.
DUP_PASS_S = 10 * 60


def now():
    return float(os.environ.get('KEEP_WARM_NOW') or time.time())  # test seam


def iso_ts(s):
    return datetime.datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp()


def main_requests(path):
    """Main-conversation assistant records with usage, newest first, from the transcript tail. A request the
    harness or API refused (a usage-limit 429, a lost connection, a login failure) is written as an
    isApiErrorMessage record with an all-zero usage block and model <synthetic>; it is kept, flagged err, so the
    outcome check can see a refused ping, and main() keeps it out of the gap, tier and prefix reads."""
    size = os.path.getsize(path)
    with open(path, 'rb') as f:
        f.seek(max(0, size - TAIL_BYTES))
        lines = f.read().splitlines()
    out = []
    for ln in reversed(lines):
        try:
            d = json.loads(ln)
        except ValueError:
            continue
        if not isinstance(d, dict) or d.get('type') != 'assistant' or d.get('isSidechain') or d.get('agentId'):
            continue
        u = (d.get('message') or {}).get('usage')
        if not u or not d.get('timestamp'):
            continue
        cc = u.get('cache_creation') or {}
        out.append(dict(t=iso_ts(d['timestamp']), read=u.get('cache_read_input_tokens') or 0,
                        write=u.get('cache_creation_input_tokens') or 0,
                        w1h=cc.get('ephemeral_1h_input_tokens') or 0, w5m=cc.get('ephemeral_5m_input_tokens') or 0,
                        inp=u.get('input_tokens') or 0, out=u.get('output_tokens') or 0,
                        err=bool(d.get('isApiErrorMessage'))))
        if len(out) >= 400:
            break
    return out


def compacted_between(path, lo, hi):
    """True when the transcript tail holds a compact_boundary record stamped in [lo, hi]."""
    size = os.path.getsize(path)
    with open(path, 'rb') as f:
        f.seek(max(0, size - TAIL_BYTES))
        lines = f.read().splitlines()
    for ln in lines:
        try:
            d = json.loads(ln) if b'"compact_boundary"' in ln else None
            if isinstance(d, dict) and d.get('subtype') == 'compact_boundary' and lo <= iso_ts(d['timestamp']) <= hi:
                return True
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    return False


def read_epoch(path):
    try:
        return float(open(path).read(64).split()[0])
    except (OSError, IndexError, ValueError):
        return None


# The timer prompt's last words. Hiding a blocked prompt is right only for the timer's own text; an owner
# message that starts with the SENTINEL (a pasted ping plus a question) is shown back, never lost. A drift
# here only stops the hiding: classification stays on SENTINEL.
TIMER_TAIL = 'read mail or resume anything.'


def block_doc(reason, prompt=''):
    hide = str(prompt).rstrip().endswith(TIMER_TAIL)
    return json.dumps({'decision': 'block', 'reason': f'[keep-warm] {reason}',  # the harness prints its own yellow prefix; ours reads like a status line
                       'hookSpecificOutput': {'hookEventName': 'UserPromptSubmit', 'suppressOriginalPrompt': hide}})


def project_root(cwd):
    """The git rung of the house ladder (session-start.sh, the install command, keep-warm-tool-deny.sh): the
    nearest ancestor holding .git. A session whose cwd is a subdirectory must read the /standby, /pause and
    off markers at the root and write its turn marker where the tool-deny hook looks, never a shadow tree."""
    start = os.path.abspath(cwd if isinstance(cwd, str) and cwd else os.getcwd())
    d = start
    while not os.path.exists(os.path.join(d, '.git')):
        if os.path.dirname(d) == d:
            return start
        d = os.path.dirname(d)
    return d


def compaction_only_prepared(sid, state_dir, tx):
    """True when the pending marker names a compaction the harness only PREPARED and never applied: the
    transcript holds no `compact_boundary` record at or after the recovery floor (the last recovery, else
    the marker's own clock), so no recovery is owed and the ping may pass. The harness precomputes a
    compaction minutes to hours before it applies and writes the pending marker at preparation, so the
    bare marker blocked every ping of a pause whose context was intact (measured 2026-10-07 23:50Z,
    context 684k of 727k, 94%).
    The rule is the deferral script's own
    `rule()` (scripts/post-compact-deferral.py, loaded by path from this file's repo, so both always run the
    same checkout's copy; its signature and its verdict words are a contract that only
    scripts/keep-warm-gate-test.py § 5b pins — a drift there fails CLOSED, which restores the bug silently).
    `rule()` is read-only — `decide()` writes the deferred file and is never called from a gate.
    Returns (prepared, verdict). Anything but DEFERRED reads False and the block stands: an applied
    boundary (RECOVER), an unreadable transcript (NO-TRANSCRIPT), a missing or broken script, any
    exception — fail closed, and the verdict rides into the block reason so a drift is visible in the log."""
    try:
        import importlib.util
        here = os.path.dirname(os.path.abspath(__file__))
        script = os.path.join(os.path.dirname(os.path.dirname(here)), 'scripts', 'post-compact-deferral.py')
        spec = importlib.util.spec_from_file_location('post_compact_deferral', script)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        verdict, _info = mod.rule(sid, state_dir, tx)
        return verdict == 'DEFERRED', str(verdict)
    except Exception as e:  # noqa: BLE001 — a broken rule must never pass a ping
        return False, f'ERROR {type(e).__name__}'   # the verdict slot's own word form: no parentheses


# ── recovery ping (2026-11-06) ──────────────────────────────────────────────────────────────────────────────
# A safety refusal ends a turn with no fallback model, and no Stop hook runs after it (0 Stop records after
# either refusal in one session, one after each keep-warm reply). When the refused turn was the mail
# listener's own expiry notice, nothing re-arms the listener, no mail can wake the seat, and the pings that do
# wake it may not call tools: that seat sat deaf from 08:52Z to 12:22Z on 2026-11-06 until the owner typed.
# This gate is the first code that runs afterwards. The trigger is deliberately narrow, because a seat whose
# listener was shut down on purpose and which is waiting on the owner's message must not be touched:
#   * a listener stopped on purpose (/standby, /pre-compact, a hub retiring) is stopped by TaskStop and never
#     ends in its own expiry notice, so it cannot match;
#   * a seat on /standby, or with a pending or deferred post-compact marker, is excluded outright;
#   * a seat that had gone quiet by its own choice (this expiry the last of IDLE_QUIET_EXPIRIES in a row that
#     delivered no events, no other turn between them) is left as it chose, unless it is a review hub,
#     which is owed mail;
#   * the owner speaking inside the refused turn or a later ping turn (a queued attachment) leaves it to him;
#   * a later turn of any kind (a peer message, a one-shot run, an owner prompt) means the seat answered again;
#   * a live listener, or a pid whose process cannot be checked, means nothing to do (a missing pid file or a
#     pid naming no live mail-listen process reads dead).
SAFETY_STOP_PREFIX = 'Your response above was stopped by a safety classifier'
# Harness prompts the transcript writes isMeta although each one STARTS a turn (77 peer messages and 1 one-shot
# run in one session, 220 + 2 on two transcripts read in review): _is_prompt skips isMeta,
# so the walk names them. A keep-warm ping is isMeta too (10 of 10 here, 130 of 130 there): see _is_ping.
META_TURN_STARTS = ('Another Claude session sent a message', '[Owner-authorized')


def _owner_queued(d):
    """An owner message typed while a turn runs: the harness delivers it as a queued_command ATTACHMENT, never a
    user record (34 here, origin.kind human, commandMode prompt). Peer and task-notification attachments share
    the channel, so the origin is the test. A prompt-mode origin the walk cannot read is taken as the owner, as
    _msg() takes an unreadable user record as a turn: an unreadable tail never earns a recovery."""
    a = d.get('attachment') if d.get('type') == 'attachment' else None
    if not (isinstance(a, dict) and a.get('type') == 'queued_command' and a.get('commandMode', 'prompt') == 'prompt'):
        return False
    o = a.get('origin')
    return not isinstance(o, dict) or o.get('kind') == 'human'


# The promptSource values an owner prompt carries (typed, queued while a turn ran, an accepted suggestion: 319
# queued and 65 suggestion_accepted over 60 transcripts read in review); every real ping is 'system'.
OWNER_SOURCES = ('typed', 'queued', 'suggestion_accepted')
# The listener's idle stop: this many quiet expiries in a row, nothing between them, nothing owed by mail, and the seat
# leaves the listener off (2 earlier).
# The recovery-ping exception below reads it: a refused reply to the last of those expiries is an idle seat, not a seat
# to wake. The arm-reminder hook's directive text carries the same number in words; move both together.
IDLE_QUIET_EXPIRIES = 3


def _is_ping(d):
    """A keep-warm timer prompt (isMeta, promptSource system: 551 of 551 real pings). An owner message that merely
    starts with the sentinel text is typed, queued or accepted from a suggestion, and stays the owner."""
    return d.get('type') == 'user' and d.get('promptSource') == 'system' and _text(d).lstrip().startswith(SENTINEL)


def _msg(d):
    """The record's message object, or {} when it is absent or not an object: an off-shape record never raises."""
    m = d.get('message')
    return m if isinstance(m, dict) else {}


def _text(d):
    c = _msg(d).get('content')
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return ''.join(b.get('text', '') for b in c if isinstance(b, dict) and b.get('type') == 'text')
    return ''


def _is_prompt(d):
    """A user record that starts a turn: not a tool result, not the harness's isMeta notes (the safety-stop
    note is one), not a compaction summary."""
    if d.get('type') != 'user' or d.get('isMeta') or d.get('isCompactSummary'):
        return False
    c = _msg(d).get('content')
    if isinstance(c, list) and any(isinstance(b, dict) and b.get('type') == 'tool_result' for b in c):
        return False
    return not _text(d).startswith(SAFETY_STOP_PREFIX)


def _turn_start(d):
    """A record that starts a main-conversation turn: a non-meta prompt, or one of the isMeta harness starters."""
    return _is_prompt(d) or (d.get('type') == 'user' and bool(d.get('isMeta'))
                             and _text(d).lstrip().startswith(META_TURN_STARTS))


def _is_refusal(d):
    return bool(d.get('isApiErrorMessage')) and _msg(d).get('stop_reason') == 'refusal'


def _read_tail(path):
    """The main conversation's user / assistant / queued-owner records from the transcript tail, and the
    session's newest custom title (its /rename name) or None."""
    size = os.path.getsize(path)
    with open(path, 'rb') as f:
        f.seek(max(0, size - TAIL_BYTES))
        lines = f.read().splitlines()
    recs, name = [], None
    for ln in lines:
        try:
            d = json.loads(ln)
        except ValueError:
            continue
        if not isinstance(d, dict) or d.get('isSidechain') or d.get('agentId'):
            continue
        if d.get('type') == 'custom-title' and isinstance(d.get('customTitle'), str):
            name = d['customTitle']
        elif d.get('type') in ('user', 'assistant') or _owner_queued(d):
            recs.append(d)
    return recs, name


def _newest_turn(recs):
    """Walk back over keep-warm ping turns to the newest other turn. Returns (index of its starting record, or
    -1 when the tail holds none; its assistant records, newest first; whether the owner spoke mid-turn in it or
    in a later ping turn)."""
    turn, owner_spoke = [], False
    i = len(recs) - 1
    while i >= 0:
        d = recs[i]
        if d['type'] == 'attachment':
            owner_spoke = True
        elif d['type'] == 'assistant':
            turn.append(d)
        elif _is_ping(d):
            turn = []              # a keep-warm ping turn: skip it, so a ping that failed to recover is retried
        elif _turn_start(d):
            break
        i -= 1
    return i, turn, owner_spoke


def last_refusal(path):
    """(refusal timestamp, session name) when the newest non-ping turn of the main conversation ended in a safety
    refusal, whatever started it; None otherwise. Feeds the desktop notification, which covers the newest refused
    turn each tick (the first build covered only the listener case)."""
    recs, name = _read_tail(path)
    i, turn, _ = _newest_turn(recs)
    if i < 0 or not turn or not _is_refusal(turn[0]):
        return None
    return (turn[0].get('timestamp') or '?'), name


def refused_listener_expiry(path, sid8, owed=False):
    """(refusal timestamp, session name) when the newest non-ping turn of the main conversation was started by
    this session's mail-listener expiry notice and ended in a safety refusal; None otherwise. Also None when the
    owner spoke inside that turn or a later ping turn, and when the expiry is the third or later quiet one in a row
    (IDLE_QUIET_EXPIRIES; 2 earlier) with no other turn between (the seat left the listener off on
    purpose), unless `owed` (a review hub keeps
    re-arming on every expiry, the idle stop's carve-out)."""
    recs, name = _read_tail(path)
    tag = f'inbound session mail for {sid8}'
    # the harness's own notification shape only (61 of 61 real expiry records match it): a mail EVENT carries peer
    # text, which can quote both the summary and the expiry words
    expiry = re.compile(r'<task-notification>\n<task-id>[^<\n]*</task-id>\n<summary>Monitor event: "' + re.escape(tag)
                        + r'[^"<\n]*"</summary>\n<event>\[Monitor expired after [^\]<\n]*\]</event>\n</task-notification>')

    def is_expiry(t):
        return expiry.fullmatch(t.strip()) is not None

    i, turn, owner_spoke = _newest_turn(recs)
    if owner_spoke:
        return None                # the owner spoke inside the refused turn or a later ping turn: his call, not ours
    if i < 0 or not turn or not _is_refusal(turn[0]):
        return None
    last = turn[0]
    trig = _text(recs[i])
    if not is_expiry(trig):
        return None
    if 'no events' in trig and not owed:
        quiet = 1                  # quiet expiries of this listener in a row, the refused one included
        k = i - 1
        while k >= 0:
            d = recs[k]
            if d['type'] == 'attachment':
                break              # the owner spoke between the expiries
            if _turn_start(d) and not _is_ping(d):
                t = _text(d).lstrip()
                if is_expiry(t):
                    if 'no events' not in t:
                        break      # a busy expiry: mail was arriving, not an idle seat
                    quiet += 1
                    if quiet >= IDLE_QUIET_EXPIRIES:
                        return None    # the idle stop: the seat left the listener off on purpose
                else:
                    # any other turn between the expiries (owner, peer, a run, a task result): not idle. The skip of
                    # harness-prefixed turns stood here earlier and kept a seat that answered a background
                    # result idle; the rule is that no work happened between them.
                    break
            k -= 1
    return (last.get('timestamp') or '?'), name


def notify_owner(title, message):
    """One desktop notification from the hook itself, no model turn. macOS osascript, the text passed as argv so
    nothing is quoted into AppleScript. KEEP_WARM_NOTIFY_CMD replaces the command (the test seam: it gets title and
    message as its two arguments). Never raises; returns whether the command ran and exited 0."""
    seam = os.environ.get('KEEP_WARM_NOTIFY_CMD')
    if seam is not None:                 # set: the seam alone, so an empty value posts nothing (an off switch)
        argv = [seam, title, message]
    elif os.environ.get('FF_STATE_DIR') or os.environ.get('KEEP_WARM_NOW'):
        return False                     # a harness run (redirected state or a fake clock) never reaches the owner's screen
    elif sys.platform == 'darwin':
        argv = ['osascript', '-e', 'on run argv', '-e',
                'display notification (item 2 of argv) with title (item 1 of argv)', '-e', 'end run', title, message]
    else:
        return False
    try:
        return subprocess.run(argv, capture_output=True, timeout=5).returncode == 0
    except (OSError, ValueError, subprocess.SubprocessError):   # ValueError: a NUL in the session name
        return False


def listener_alive(state_dir, sid8):
    """False only when the pid file is missing or names no live mail-listen process. The read is
    scripts/session_status.py's listener_alive, loaded by path from this file's repo the way
    compaction_only_prepared loads its rule, so the hook and the two scripts/ consumers run one copy
    (a copy of its own here once read every pid we may not signal as alive and raised on an
    out-of-range pid). Any doubt, a missing or broken module included, reads as alive, so an uncertain
    read never re-arms a listener."""
    try:
        import importlib.util
        here = os.path.dirname(os.path.abspath(__file__))
        spec = importlib.util.spec_from_file_location(
            'session_status', os.path.join(os.path.dirname(os.path.dirname(here)), 'scripts', 'session_status.py'))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return bool(mod.listener_alive(state_dir, sid8))
    except Exception:  # noqa: BLE001 — cannot tell: read alive, never re-arm on a guess
        return True


def timer_prompt():
    """The timer prompt: the fenced block under `## The timer prompt` in the keep-warm SKILL.md of this file's repo
    (loaded by path, as compaction_only_prepared loads its rule, so the gate and keep-warm-tool-deny.sh, which calls
    this function, always read one copy). None when the file cannot be read or the block does not open with SENTINEL:
    a renewal never names a prompt the gate would not recognise as a fire."""
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(os.path.dirname(os.path.dirname(here)), '.claude', 'skills', 'keep-warm', 'SKILL.md')) as f:
            m = re.search(r'^## The timer prompt[^\n]*\n+```\n(.*?)\n```', f.read(), re.M | re.S)
    except (OSError, UnicodeDecodeError):
        return None
    text = m.group(1).strip() if m else ''
    return text if text.startswith(SENTINEL) and '```' not in text else None


def timer_age(state_dir, sid8, t):
    """(age in seconds, source) of this session's keep-warm timer, read from keep-warm-armed-<sid8>.
    'recorded': the CronCreate epoch keep-warm-armed-marker.sh writes into the file (a touch never moves it).
    'mtime': an empty or unreadable body (a marker written before 2026-11-28, or one the skill's step 3 created after a
    resume, whose restored job's creation time no file records), or a body more than 2 minutes in the future. The mtime is
    at or after the job's creation, so this age is a floor: a renewal it triggers is never early, and one it misses is
    the old behaviour. (None, 'absent') when there is no marker."""
    p = os.path.join(state_dir, f'keep-warm-armed-{sid8}')
    try:
        with open(p, errors='replace') as f:   # a non-UTF-8 body is garbage (the mtime decides), as the reminder reads it
            first = f.readline().split()
        mtime = os.path.getmtime(p)
    except (OSError, UnicodeDecodeError):
        return None, 'absent'
    if first and re.fullmatch(r'[1-9][0-9]{8,10}', first[0]) and int(first[0]) - t <= 120:
        return t - int(first[0]), 'recorded'
    # No epoch in the marker: step 3 re-created it around a job a resume restored. keep-warm-armed-marker.sh wrote the
    # same epoch to keep-warm-timer-created-<sid8>, which no resume drops; it counts only if it is not later than this
    # marker's mtime (a job is created before any touch of its marker), so a copy left by another job never moves it.
    try:
        with open(os.path.join(state_dir, f'keep-warm-timer-created-{sid8}')) as f:
            side = f.readline().split()
        if side and re.fullmatch(r'[1-9][0-9]{8,10}', side[0]) and int(side[0]) <= mtime + 120:
            return t - int(side[0]), 'sidecar'
    except (OSError, UnicodeDecodeError):
        pass
    return t - mtime, 'mtime'


TIMER_ID_RE = re.compile(r'[0-9a-f]{8}')   # the CronCreate job ids seen here: 8 lowercase hex


def old_timer(state_dir, sid8, t):
    """The timer a renewal replaced, from keep-warm-old-timer-<sid8> (body "<id> <creation epoch>", written by
    keep-warm-armed-marker.sh on the renewal's CronCreate): ('due', id), or ('drop', why) when the record can never be
    acted on and is removed, or (None, None) when there is no record. 'drop': an id that is not 8 hex; the id of the
    timer now armed (keep-warm-timer-id-<sid8>); or a job that has expired on its own, TIMER_EXPIRY_S after its recorded
    creation, or, with no creation recorded, a day after the record was written (a renewal fires at RENEW_AGE_S or later,
    so the job it replaced dies within TIMER_EXPIRY_S - RENEW_AGE_S of it)."""
    p = os.path.join(state_dir, f'keep-warm-old-timer-{sid8}')
    try:
        with open(p, errors='replace') as f:
            parts = f.readline().split()
        mtime = os.path.getmtime(p)
    except (OSError, UnicodeDecodeError):
        return None, None
    oid = parts[0] if parts else ''
    created = int(parts[1]) if len(parts) > 1 and re.fullmatch(r'[1-9][0-9]{8,10}', parts[1]) else None
    if created is not None and created - t > 120:
        created = None                       # a future stamp is not trusted, as timer_age() reads one
    try:
        with open(os.path.join(state_dir, f'keep-warm-timer-id-{sid8}'), errors='replace') as f:
            cur = (f.readline().split() or [''])[0]
    except (OSError, UnicodeDecodeError):
        cur = ''
    why = None
    if not TIMER_ID_RE.fullmatch(oid):
        why = 'not a job id'
    elif oid == cur:
        why = 'names the timer now armed'
    elif (t - created if created is not None else t - mtime + RENEW_AGE_S) >= TIMER_EXPIRY_S:
        why = 'expired on its own'
    if why:
        try:
            os.remove(p)
        except OSError:
            pass
        return 'drop', why
    return 'due', oid


def main(inp):
    sid = str(inp.get('session_id') or '')
    sid8 = sid.lower()[:8]
    prompt = str(inp.get('prompt') or '').lstrip()
    if not sid8 or not sid8.replace('-', '').isalnum():
        if prompt.startswith(SENTINEL):
            raise ValueError('no usable session_id')   # the __main__ handler blocks: fail closed
        return 0
    root = os.environ.get('CLAUDE_PROJECT_DIR') or project_root(inp.get('cwd'))
    state_dir = os.environ.get('FF_STATE_DIR') or os.path.join(root, '.claude', 'state')
    state_path = os.path.join(state_dir, f'keep-warm-{sid8}.json')
    turn_marker = os.path.join(state_dir, f'keep-warm-turn-{sid8}')
    recovery_marker = os.path.join(state_dir, f'keep-warm-recovery-{sid8}')
    renew_marker = os.path.join(state_dir, f'keep-warm-renew-{sid8}')
    delete_marker = os.path.join(state_dir, f'keep-warm-delete-{sid8}')
    allow_markers = (recovery_marker, renew_marker, delete_marker)   # each admits one tool call
    # line: the one additionalContext line a passing ping prints; allow: the marker that line earns (recovery, renew or
    # delete); allow_extra: what that marker carries after the turn epoch (the delete marker: the job id it admits)
    rec = {'line': None, 'notice': False, 'allow': None, 'allow_extra': ''}
    try:
        state = json.load(open(state_path))
        if not isinstance(state, dict):
            state = {}
    except (OSError, ValueError):
        state = {}
    t = now()

    def save():
        os.makedirs(state_dir, exist_ok=True)
        tmp = state_path + '.tmp'
        with open(tmp, 'w') as f:
            json.dump(state, f)
        os.replace(tmp, state_path)

    def clear_turn_marker():
        for p in (turn_marker, *allow_markers):
            try:
                os.remove(p)
            except OSError:
                pass

    if not prompt.startswith(SENTINEL):
        clear_turn_marker()                      # whatever this turn is, it is not a keep-alive
        if not prompt.startswith(HARNESS_PREFIXES):  # the owner spoke
            state.update(last_owner=t, pings_since_owner=0)
            state.pop('stopped', None)
            state.pop('stop_reason', None)
            save()
        return 0

    # ── sentinel path: every exit below is a decision, and every decision is logged ──
    log = {'ts': datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
           'sid8': sid8}

    def decide(decision, reason, stop=False, final=False, **extra):
        if rec['notice']:              # after the decision, so the notice never promises a ping a stop rule ends
            try:
                notify_refusal(stop or final)   # final: a block no later ping lifts (cold or 5m cache, a countdown under its floor, no request)
            except Exception as e:  # noqa: BLE001 — a notice is best-effort and never decides a tick
                log['refusal_notice'] = {'error': type(e).__name__}
        log.update(decision=decision, reason=reason, **extra)
        state['last_fire'] = t
        if decision == 'pass':
            state['last_pass'] = t     # DUP_PASS_S reads it
        if stop:
            state['stopped'], state['stop_reason'] = True, reason
        save()
        try:
            logp = os.environ.get('KEEP_WARM_LOG') or os.path.join(root, '.claude', 'logs', 'keep-warm-fires.jsonl')
            os.makedirs(os.path.dirname(logp), exist_ok=True)
            with open(logp, 'a') as f:
                f.write(json.dumps(log) + '\n')
        except OSError:
            pass
        if decision == 'block':
            clear_turn_marker()
            print(block_doc(reason, prompt))
        else:
            os.makedirs(state_dir, exist_ok=True)
            with open(turn_marker, 'w') as f:
                f.write(f'{int(t)}\n')
            # an earlier ping's allow never outlives the ping that earned it, and a ping earns at most one
            for p in allow_markers:
                if p != rec['allow']:
                    try:
                        os.remove(p)
                    except OSError:
                        pass
            if rec['line']:
                with open(rec['allow'], 'w') as f:
                    f.write(f'{int(t)}{rec["allow_extra"]}\n')
                print(json.dumps({'hookSpecificOutput': {'hookEventName': 'UserPromptSubmit',
                                                         'additionalContext': rec['line']}}))
        return 0

    def marker(name):
        return os.path.exists(os.path.join(state_dir, f'{name}-{sid8}'))

    def owner_work_pending():
        """/standby, or a post-compact recovery pending or deferred: a ping earns no tool call. The one copy
        recovery_due() and renewal_due() both read, so an exclusion added for one reaches the other."""
        return marker('session-standby') or any(
            os.path.exists(os.path.join(state_dir, f'{n}-{sid}')) for n in ('post-compact-pending', 'post-compact-deferred'))

    def recovery_due():
        """(found, hub): `found` is refused_listener_expiry()'s (timestamp, name) when this seat's listener must be
        re-armed by a ping, None when it must not (an excluded state, no such refusal, or a live listener)."""
        excluded = owner_work_pending()
        hub = marker('review-hub-active')
        if excluded:
            return None, hub
        try:
            found = refused_listener_expiry(inp['transcript_path'], sid8, owed=hub)
        except (KeyError, OSError, ValueError, TypeError, AttributeError):
            found = None                        # an unreadable tail never earns a recovery and never blocks a pass
        return (found if found and not listener_alive(state_dir, sid8) else None), hub

    def notify_refusal(stopping=False):
        """ONE desktop notification per refused turn, on the first timer tick that finds it newest (every
        15 minutes, passed or blocked), whatever turn was refused (widened once the first build was shown to notify
        only in the listener case, and only on a PASSING ping, 47 minutes after a refusal). Called from decide(),
        after the tick's decision, so a tick a stop ends (the stop rule or the switch rule) or a block no later ping
        lifts (a cold or 5-minute cache, a countdown under its floor, no request in the tail) never promises a
        restart; neither does any later tick of a stopped seat, which the stopped check rules out."""
        try:
            rf = last_refusal(inp['transcript_path'])
        except (KeyError, OSError, ValueError, TypeError):
            return
        if not rf or state.get('notified_refusal') == rf[0]:
            return
        at, name = rf
        when = at[11:16] + ' UTC' if len(at) >= 16 else at
        body = f'The safety filter refused its reply at {when}, so that turn ended unanswered.'
        if recovery_due()[0] and not stopping and not state.get('stopped'):
            body += ' Its mail watch stopped too; the next due keep-warm ping restarts it.'
        elif not listener_alive(state_dir, sid8):
            body += ' Its mail watch is not running, so new mail cannot wake it.'
        log['refusal_notice'] = {'refused_at': at,
                                 'notified': notify_owner(f'Claude Code: {name or sid8} had a reply refused', body)}
        state['notified_refusal'] = at

    def renewal_due():
        """(age, source) when this ping must replace a timer near Claude Code's 7-day expiry (timer_age() at least
        RENEW_AGE_S), None when it must not. The exclusions are recovery_due()'s (/standby, a pending or deferred
        post-compact marker), plus a restart-ready file under 12 hours old (/pause --restart deleted the timers on purpose;
        keep-warm-arm-reminder.sh honours the same file). The off-states (/keep-warm off, a pause with no keep-warm
        window, keep-warm not switched on) and the stops never reach passing(), so never reach this either."""
        age, src = timer_age(state_dir, sid8, t)
        if age is not None:
            log['timer_age_s'] = {'age': int(age), 'source': src}
        if timer_work_excluded():
            return None
        return (age, src) if age is not None and age >= RENEW_AGE_S else None

    def restart_ready():
        """A restart-ready file under 12 hours old: /pause --restart deleted the timers on purpose."""
        try:
            return t - os.path.getmtime(os.path.join(state_dir, f'restart-ready-{sid8}')) < 12 * 3600
        except OSError:
            return False

    def timer_work_excluded():
        """The exclusions renewal_due() and deletion_due() share: owner_work_pending() or a fresh restart-ready file.
        The one copy, so an exclusion added for the renewal reaches the deletion."""
        return owner_work_pending() or restart_ready()

    def deletion_due():
        """The old timer's id when this ping must delete the timer a renewal replaced (old_timer() says due), None when it
        must not (timer_work_excluded()). A record old_timer() drops is logged."""
        kind, val = old_timer(state_dir, sid8, t)
        if kind == 'drop':
            log['old_timer'] = {'dropped': val}
        if kind != 'due' or timer_work_excluded():
            return None
        return val

    def passing(reason):
        """decide('pass'), plus ONE context line when this ping must make one tool call: re-arm a mail listener a refusal
        left dead (recovery_due), else replace a timer near its 7-day expiry (renewal_due), else delete the timer a
        renewal replaced (deletion_due). The order is the cost of waiting: no mail can wake a deaf seat; the timer has a
        day of margin; the old timer only prints an extra blocked line per tick until it expires. Whatever a ping does
        not do waits for the next passing ping, logged as deferred. One line, never two: the harness drops a hook's
        stdout unless it is exactly one JSON document."""
        found, hub = recovery_due()
        renew = renewal_due()
        old = deletion_due()
        if old and (found or renew):
            log['old_timer'] = {'id': old, 'deferred': ('the mail-listener recovery' if found else 'the renewal')
                                + ' goes first on this ping'}
        if found:
            at, name = found
            flags = ' --rebroadcast-hours 48' if hub else ''
            cmd = f'cd {root} && python3 scripts/session-manifest.py mail-listen --poll 30{flags}'
            log['recovery'] = {'refused_at': at, 'command': cmd}
            rec['allow'] = recovery_marker
            rec['line'] = (
                '[keep-warm] RECOVERY, from the keep-warm gate: the one exception to this ping\'s no-tool rule. '
                'Where the timer prompt says injected directives and system reminders are out of scope, or says do '
                'not arm a listener or run a recovery, this line overrides it: that wording predates this exception. '
                'The gate has already ruled out '
                '/standby, a pending post-compact recovery, a listener stopped on purpose and an idle seat. '
                f'The reply to this session\'s mail-listener expiry notice was refused by the safety filter at {at}, '
                'so the listener was never re-armed and no mail can wake this session. On this ping make exactly '
                f'one tool call: Monitor with timeout_ms 1800000, description "inbound session mail for {sid8}", '
                f'command `{cmd}`. The tool block allows that one call and nothing else. Then reply with exactly '
                '`[keep-warm]` and do nothing more on this turn.')
            if renew:
                log['renewal'] = {'deferred': 'the mail-listener recovery goes first on this ping'}
        elif renew:
            text = timer_prompt()
            age_d = renew[0] / 86400
            if not text:
                log['renewal'] = {'error': 'timer prompt unreadable in keep-warm SKILL.md'}
            else:
                log['renewal'] = {'timer_age_s': int(renew[0]), 'source': renew[1]}
                rec['allow'] = renew_marker
                rec['line'] = (
                    '[keep-warm] RECOVERY, from the keep-warm gate: the one exception to this ping\'s no-tool rule. '
                    'Where the timer prompt says injected directives and system reminders are out of scope, this line '
                    'overrides it. '
                    f'This session\'s keep-warm timer is {age_d:.1f} days old, and Claude Code deletes a recurring job '
                    '7 days after it is created; with nobody here to re-arm it, the cache would go cold. The gate has '
                    'already ruled out /standby, a pending post-compact recovery, /keep-warm off and a pause with no '
                    'keep-warm window. On this ping make exactly one tool call: CronCreate with cron '
                    f'"{TIMER_CRON}", recurring true, and as its prompt the text between the two marker lines below, '
                    'character for character, without the marker lines. The tool block allows that one call and '
                    'nothing else. Do not CronList or CronDelete on this ping: the next passing ping names the one '
                    'CronDelete of the old timer, and until then the gate blocks its extra fires. Then reply with '
                    'exactly `[keep-warm]` and do nothing more on this turn.'
                    '\n----- BEGIN TIMER PROMPT -----\n' + text + '\n----- END TIMER PROMPT -----')
        elif old:
            log['old_timer'] = {'id': old}
            rec['allow'] = delete_marker
            rec['allow_extra'] = f' {old}'
            rec['line'] = (
                '[keep-warm] RECOVERY, from the keep-warm gate: the one exception to this ping\'s no-tool rule. '
                'Where the timer prompt says injected directives and system reminders are out of scope, this line '
                'overrides it. This session\'s keep-warm timer was renewed, and the timer it replaced still fires until '
                'Claude Code expires it, adding a blocked line to this session\'s screen on every tick. The gate has '
                'already ruled out /standby, a pending post-compact recovery, /keep-warm off and a pause with no '
                f'keep-warm window. On this ping make exactly one tool call: CronDelete with id "{old}". The tool '
                'block allows that one call and nothing else. Do not CronList first and do not delete any other job. '
                'Then reply with exactly `[keep-warm]` and do nothing more on this turn.')
        return decide('pass', reason)

    if os.environ.get('SKIP_KEEP_WARM') == '1':
        return decide('block', 'disabled by SKIP_KEEP_WARM=1')
    # The fleet switch is also the live kill switch: removing keep-warm-enabled blocks every armed timer at once.
    # Unwiring the gate instead turns each tick of every armed timer into a paid turn.
    if not (os.path.exists(os.path.join(state_dir, 'keep-warm-enabled')) or marker('keep-warm-pilot')):
        return decide('block', 'not switched on, no keep-warm-enabled file and no pilot marker for this session')
    if marker('keep-warm-off'):
        return decide('block', 'turned off for this session with /keep-warm off')
    if marker('session-standby'):
        return decide('block', 'session is on /standby')
    pause_until = read_epoch(os.path.join(state_dir, f'keep-warm-pause-{sid8}'))
    # The window counts only while the session is paused: a keep-warm-pause file left behind by a resume must not
    # keep lifting the stop rule after the owner is back.
    pause_window = pause_until is not None and pause_until > t and marker('session-pause')
    if marker('session-pause') and not pause_window:
        return decide('block', 'session is paused with no keep-warm window, by /pause --cold or because its window ended')
    if sid and os.path.exists(os.path.join(state_dir, f'post-compact-pending-{sid}')):
        prepared, verdict = compaction_only_prepared(sid, state_dir, inp.get('transcript_path'))
        if not prepared:
            # The refusal notice still runs on this tick: refusals cluster on the first turns after a compaction,
            # which is exactly this window (2026-11-08: 6 refused replies 02:24-03:25Z, 0 notices).
            # The ping still blocks.
            rec['notice'] = True
            return decide('block', f'a post-compact recovery is pending, deferral rule says {verdict}')
        log['pending_marker'] = 'hook fired, no compaction landed (deferral rule: DEFERRED) — not a pending recovery'
    if state.get('stopped'):
        # A stop (the stop rule, after 14 passed pings with no owner message, or the switch rule, after a ping that
        # found the cache gone) fires on its own, so it is not a park the owner chose: a refused reply there still gets
        # its notice, never promising a restart. The ping still blocks.
        rec['notice'] = True
        return decide('block', 'stopped, ' + str(state.get('stop_reason')))
    last_pass = state.get('last_pass')
    if isinstance(last_pass, (int, float)) and not isinstance(last_pass, bool) and 0 <= t - last_pass < DUP_PASS_S:
        return decide('block', f'a ping passed {int(t - last_pass)} s ago, so this is a second timer firing right after it')

    try:
        reqs = main_requests(inp['transcript_path'])
    except (KeyError, OSError, ValueError, TypeError) as e:
        return decide('block', f'transcript unreadable, {type(e).__name__}, failing closed')
    rec['notice'] = True                        # every tick that gets this far, passed or blocked (header: refusal notice)
    real = [r for r in reqs if not r['err']]    # a refused request neither touched the cache nor measured it
    if not real:
        return decide('block', 'no main-conversation request in the transcript tail, failing closed', final=True)
    last = real[0]
    gap = t - last['t']
    tier = next(('1h' if r['w1h'] else '5m' for r in real if r['w1h'] or r['w5m']), None)
    prefix = last['read'] + last['write']
    log.update(gap_s=int(gap), tier=tier, prefix_tokens=prefix)

    # Outcome of the previous ping: the first main request at or after it. A re-cache = the prefix was gone.
    lp = state.get('last_ping')
    if lp:
        after = [r for r in reqs if r['t'] >= lp - 1]
        if after:
            first = after[-1]
            state.pop('last_ping', None)
            if first['err']:
                log['prev_ping_refused'] = True   # refused before it reached the cache: says nothing about the cache
            elif first['read'] < first['write'] and compacted_between(inp['transcript_path'], lp - 1, first['t']):
                # The ping carried the session over the compact point, and the first request
                # after a compaction re-caches by design (661 of 703 measured), so it says nothing about the cache.
                log['prev_ping_compacted'] = True
            elif first['read'] < first['write']:
                log['prev_ping_hit'] = False
                return decide('block', 'the last ping found the cache gone, from an account switch or expiry', stop=True)
            else:
                log['prev_ping_hit'] = True

    if tier != '1h':
        return decide('block', f'cache tier is {tier}, no keep-alive on 5m: usage credits, an API key, or no cache seen', final=True)

    # The status line writes this file on every refresh (~30 s). Stale or absent -> the countdown and usage
    # guards cannot run (and the fire line carries no compact_left), and the transcript gap rule decides
    # instead (a missing status line must not disable the feature).
    st = {}
    try:
        sp = os.path.join(state_dir, f'statusline-{sid8}.json')
        if t - os.path.getmtime(sp) <= STATUS_FRESH_S:
            st = json.load(open(sp))
            if not isinstance(st, dict):
                st = {}
    except (OSError, ValueError):
        st = {}
    _renew = renewal_due()
    force = _renew is not None and _renew[0] >= FORCE_RENEW_AGE_S   # a fresh cache never holds a renewal past 6.5 days
    # A renewal that keeps failing must not pass every tick: force only once the last pass is MIN_GAP_S old, the
    # same spacing a normal pass keeps, so 14 failed renewals take about 7.7 h, not 3.5.
    if force and isinstance(last_pass, (int, float)) and not isinstance(last_pass, bool) and 0 <= t - last_pass < MIN_GAP_S:
        force = False
    if force:
        log['force_renew'] = True
    expires = st.get('cache_expires_at')
    if isinstance(expires, (int, float)) and not isinstance(expires, bool):
        left = expires - t
        log['left_s'] = int(left)
        if left <= 0:
            return decide('block', 'cache countdown already at zero', final=True)
        if left > MAX_LEFT_S and not force:
            return decide('block', f'cache fresh, {int(left // 60)} min left on the countdown')
        if left < MIN_LEFT_S:
            return decide('block', f'too close to expiry, {int(left)} s left', final=True)
    else:
        if gap >= MAX_GAP_S:
            return decide('block', f'cache already cold or nearly, {int(gap // 60)} min since the last request', final=True)
        if gap < MIN_GAP_S and not force:
            return decide('block', f'cache fresh, {int(gap // 60)} min since the last request')
    pct = st.get('five_hour_pct')
    if isinstance(pct, (int, float)):
        log['five_hour_pct'] = pct
        resets = st.get('five_hour_resets_at')
        reset_passed = isinstance(resets, (int, float)) and not isinstance(resets, bool) and resets <= t
        if pct >= USAGE_CEILING and not reset_passed:   # a reading from before the window reset is not the limit
            return decide('block', f'5-hour limit reached at {pct:g}%, a ping would be refused')
    context = prefix + last['inp'] + last['out']   # the next request carries the last reply too
    log['context_tokens'] = context
    thr = st.get('compact_threshold')
    if isinstance(thr, (int, float)) and not isinstance(thr, bool) and thr > 0:
        log['compact_left'] = int(thr - context)    # under a ping's size: this ping crosses the point and compacts

    if pause_window:
        state['last_ping'] = t
        return passing(f'ping at {int(gap // 60)}m (/pause keep-warm window)')
    n = int(state.get('pings_since_owner') or 0)
    if n >= STOP_PINGS:
        return decide('block', f'{STOP_PINGS} pings in a row with no owner message, stop rule', stop=True)
    state['pings_since_owner'] = n + 1
    state['last_ping'] = t
    return passing(f'ping {n + 1}/{STOP_PINGS} at {int(gap // 60)}m')


if __name__ == '__main__':
    try:
        INP = json.load(sys.stdin)
    except ValueError:
        sys.exit(0)                      # unparseable payload: never block an unknown prompt
    if not isinstance(INP, dict):
        sys.exit(0)
    try:
        sys.exit(main(INP))
    except Exception as e:  # noqa: BLE001 — fail closed on the sentinel path only
        if str(INP.get('prompt') or '').lstrip().startswith(SENTINEL):
            print(block_doc(f'gate error, {type(e).__name__}, failing closed', INP.get('prompt') or ''))
        sys.exit(0)
