#!/usr/bin/env python3
"""Behavioural arms for .claude/hooks/this-turn-claim-warn.py, run against the REAL hook file in a subprocess
(never an inline copy of its logic) with a throwaway state dir, a throwaway ledger and synthetic transcripts.

Run: python3 scripts/this-turn-claim-warn-test.py   (exit 0 = all pass; prints FAIL lines otherwise).
Wired into scripts/smoke-test-hooks.sh beside the auto-precompact trigger's runner.

Arms (each a separate transcript):
  1. /eli5 turn, a this-turn claim, 0 tool calls      -> FIRES: stderr line, 1 ledger row, marker written
  2. same claim, 1 tool_use before the reply           -> silent (the claim is backed)
  3. a NEGATED claim ("I have not checked this turn")   -> silent
  4. the claim in a turn that is NOT /eli5 or /explain -> silent (out of scope by construction)
  5. UserPromptSubmit with the marker from arm 1        -> ONE JSON doc quoting the sentence; marker removed;
     a second UserPromptSubmit                          -> silent (surfaced once)
  6. arm 1's transcript with agent_id set              -> silent (never for a sub-agent)
  7. /explain turn, "just now" + "re-derived"           -> FIRES (the second time-phrase and a hyphenated verb)
  8. the claim sits in an EARLIER text block, then a tool runs, then the reply -> silent (tools counted over the turn)
  9. THIS_TURN_CLAIM_MODE=block: a JSON block decision at exit 0, no marker; a continuation is never blocked
 10. the 2 founding texts verbatim (negation in ANOTHER clause of the sentence) -> both fire
 11. a sidechain user record after the command does not move the turn start
 12. 6 honest disclosures ("No check ran this turn", "Nothing was checked this turn", ...) and 2 quoted phrases -> silent
 14. ABSENCE arm, any main-session turn: the founding incident fires; quoted / 1 tool call / no object word /
     sub-agent / tools before a <task-notification> stay silent; an honest "I don't know what that 777777 refers to"
     FIRES (accepted false alarm); block, warn and both-arms-one-document paths.
     14o-14t: the reviewer's idiom and quoted-line false fires stay silent; 14u: "can't find it" still fires.
     Mutations: put "a" back in the object list -> 14o red; drop the blockquote blanking -> 14s red.
     14m: a notification wake later in the same typed turn does not re-fire on the handled claim; 14n: a claim made
     after a notification, 0 tools in the whole turn, fires. Mutation: drop `and k > w` -> 14m red.
     Mutations (2026-12-03): blank ABSENCE_RE -> 14a, 14d, 14g, 14h, 14j, 14k red; drop the tools>0 return -> 14c and
     14f red; let a <task-notification> start a turn -> 14f red.
The hook's env is built fresh per arm: THIS_TURN_CLAIM_MODE from the live settings is popped and set only by `mode=`
(2026-10-25: with block mode in the settings env the arms inherited it and read 16/4).
Mutation to run by hand when the predicate changes: blank VERB_RE's alternatives -> arms 1, 5, 7, 9, 10 and 11 go red
(12 of 31 checks); drop no/nothing/none/zero from NEG_RE -> arms 12a-12f; stop blanking quoted spans -> 12g and 12h.
"""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOK = os.path.join(ROOT, '.claude', 'hooks', 'this-turn-claim-warn.py')
SID = 'ttctest1-0000-0000-0000-000000000000'
SID8 = SID[:8]
FAILS = []
PASSES = 0


def check(label, cond, got=None):
    global PASSES
    if cond:
        PASSES += 1
    else:
        FAILS.append('FAIL: %s%s' % (label, '' if got is None else ' (got %r)' % (got,)))


def user(content, uuid='u1'):
    return {'type': 'user', 'uuid': uuid, 'timestamp': '2026-10-25T23:00:00.000Z',
            'message': {'role': 'user', 'content': content}}


def assistant(blocks, uuid='a1'):
    return {'type': 'assistant', 'uuid': uuid, 'timestamp': '2026-10-25T23:00:05.000Z',
            'message': {'role': 'assistant', 'content': blocks}}


def text(t):
    return {'type': 'text', 'text': t}


def tool(name='Bash'):
    return {'type': 'tool_use', 'id': 'toolu_x', 'name': name, 'input': {'command': 'true'}}


def tool_result():
    return user([{'type': 'tool_result', 'tool_use_id': 'toolu_x', 'content': 'ok'}], uuid='tr')


CMD_ELI5 = '<command-message>eli5</command-message>\n<command-name>/eli5</command-name>\n<command-args>x</command-args>'
CMD_EXPLAIN = '<command-message>explain</command-message>\n<command-name>/explain</command-name>'
CLAIM = '[eli5] Where we stand. I re-checked the federation wording myself this turn and it still says the same thing.'


def run(records, event, state, log, agent_id=None, mode=None, extra=None):
    with tempfile.NamedTemporaryFile('w', suffix='.jsonl', delete=False) as f:
        for r in records:
            f.write(json.dumps(r) + '\n')
        tpath = f.name
    payload = {'session_id': SID, 'transcript_path': tpath, 'hook_event_name': event, 'cwd': ROOT}
    if agent_id:
        payload['agent_id'] = agent_id
    payload.update(extra or {})
    env = dict(os.environ, FF_STATE_DIR=state, THIS_TURN_CLAIM_LOG=log, CLAUDE_PROJECT_DIR=ROOT)
    env.pop('SKIP_THIS_TURN_CLAIM_WARN', None)
    env.pop('THIS_TURN_CLAIM_MODE', None)  # the live settings env must not decide which mode an arm tests
    if mode:
        env['THIS_TURN_CLAIM_MODE'] = mode
    p = subprocess.run([sys.executable, HOOK], input=json.dumps(payload), capture_output=True, text=True, env=env)
    os.unlink(tpath)
    return p


def ledger_rows(log):
    if not os.path.isfile(log):
        return []
    with open(log) as f:
        return [json.loads(l) for l in f if l.strip()]


def fresh():
    d = tempfile.mkdtemp(prefix='ttc-')
    return d, os.path.join(d, 'fires.jsonl'), os.path.join(d, 'this-turn-claim-' + SID8)


def main():
    # 1 — fires
    state, log, marker = fresh()
    p = run([user('earlier prompt', 'u0'), assistant([text('old reply')], 'a0'), user(CMD_ELI5),
             user([text('expanded skill body')], 'ux'), assistant([text(CLAIM)])], 'Stop', state, log)
    check('arm 1: exit 0', p.returncode == 0, p.returncode)
    check('arm 1: stdout empty on Stop (no JSON doc)', p.stdout.strip() == '', p.stdout)
    check('arm 1: stderr names the claim', 'this-turn-claim-warn' in p.stderr and 'federation' in p.stderr, p.stderr)
    rows = ledger_rows(log)
    check('arm 1: one ledger row', len(rows) == 1, len(rows))
    check('arm 1: row carries command, 0 tools, the sentence',
          rows and rows[0].get('command') == 'eli5' and rows[0].get('tool_calls') == 0
          and 'this turn' in rows[0]['claims'][0]['sentence'], rows)
    check('arm 1: marker written', os.path.isfile(marker))
    marker_state = state

    # 2 — backed by a tool call
    state, log, marker = fresh()
    p = run([user(CMD_ELI5), assistant([tool()], 'a1'), tool_result(), assistant([text(CLAIM)], 'a2')], 'Stop', state, log)
    check('arm 2: silent when a tool ran', p.stderr == '' and not ledger_rows(log) and not os.path.isfile(marker), p.stderr)

    # 3 — negated
    state, log, marker = fresh()
    p = run([user(CMD_ELI5), assistant([text('[eli5] I have not checked the federation wording this turn; this is from memory.')])],
            'Stop', state, log)
    check('arm 3: silent on a negated claim', p.stderr == '' and not ledger_rows(log), p.stderr)

    # 4 — out of scope
    state, log, marker = fresh()
    p = run([user('tell me where we stand'), assistant([text(CLAIM)])], 'Stop', state, log)
    check('arm 4: silent outside /eli5 and /explain', p.stderr == '' and not ledger_rows(log), p.stderr)

    # 5 — surfaced once on the next prompt
    state = marker_state
    log = os.path.join(state, 'fires.jsonl')
    p = run([user('next prompt')], 'UserPromptSubmit', state, log)
    doc = None
    try:
        doc = json.loads(p.stdout)
    except Exception:
        pass
    ctx = (doc or {}).get('hookSpecificOutput', {}).get('additionalContext', '') if doc else ''
    check('arm 5: one JSON document on the next prompt', doc is not None and p.stdout.count('hookSpecificOutput') == 1, p.stdout)
    check('arm 5: it quotes the claim sentence and names 0 tool calls', 'federation' in ctx and '0 tool calls' in ctx, ctx)
    check('arm 5: marker removed', not os.path.isfile(os.path.join(state, 'this-turn-claim-' + SID8)))
    p2 = run([user('another prompt')], 'UserPromptSubmit', state, log)
    check('arm 5: silent the second time', p2.stdout.strip() == '', p2.stdout)

    # 6 — sub-agent
    state, log, marker = fresh()
    p = run([user(CMD_ELI5), assistant([text(CLAIM)])], 'Stop', state, log, agent_id='agent-123')
    check('arm 6: silent for a sub-agent', p.stderr == '' and not ledger_rows(log), p.stderr)

    # 7 — /explain, "just now", hyphenated verb
    state, log, marker = fresh()
    p = run([user(CMD_EXPLAIN), assistant([text('[explain] The row is current: I re-derived the count just now.')])], 'Stop', state, log)
    rows = ledger_rows(log)
    check('arm 7: fires on /explain with "just now" + "re-derived"', len(rows) == 1 and rows[0].get('command') == 'explain', rows)

    # 8 — claim in an earlier block, a tool later in the turn: tools counted over the whole turn
    state, log, marker = fresh()
    p = run([user(CMD_ELI5), assistant([text(CLAIM)], 'a1'), assistant([tool()], 'a2'), tool_result(),
             assistant([text('[eli5] done.')], 'a3')], 'Stop', state, log)
    check('arm 8: silent when any tool ran in the turn', not ledger_rows(log), ledger_rows(log))

    # 9 — block mode: a JSON block decision at exit 0, marker removed; a continuation (stop_hook_active) is never blocked
    state, log, marker = fresh()
    p = run([user(CMD_ELI5), assistant([text(CLAIM)])], 'Stop', state, log, mode='block')
    doc = None
    try:
        doc = json.loads(p.stdout)
    except Exception:
        pass
    check('arm 9: block mode exits 0 with a JSON block decision quoting the claim',
          p.returncode == 0 and doc is not None and doc.get('decision') == 'block' and 'federation' in doc.get('reason', ''),
          (p.returncode, p.stdout))
    check('arm 9: block mode leaves no next-prompt marker', not os.path.isfile(marker))
    p = run([user(CMD_ELI5), assistant([text(CLAIM)])], 'Stop', state, log, mode='block',
            extra={'stop_hook_active': True})
    check('arm 9: a continuation (stop_hook_active) is never blocked, never re-logged, leaves no marker', p.returncode == 0 and p.stdout.strip() == '' and len(ledger_rows(log)) == 1 and not os.path.isfile(marker), (p.returncode, p.stdout, len(ledger_rows(log)), os.path.isfile(marker)))

    # 10 — the two founding texts verbatim: the negation sits in ANOTHER clause of the same sentence, so these are
    # the only arms that go red if the negation test widens to the sentence or CLAUSE_SPLIT stops splitting
    for n, t in [('10a', '[eli5] I re-checked the federation wording myself this turn; the society I did not.'),
                 ('10b', "**Updating the copy isn't a text edit; it's a whole procedure.** I read it this turn:")]:
        state, log, marker = fresh()
        run([user(CMD_ELI5), assistant([text(t)])], 'Stop', state, log)
        check('arm %s: fires on the founding text (negation in another clause)' % n, len(ledger_rows(log)) == 1, ledger_rows(log))

    # 11 — a sidechain user record with string content after the command does not move the turn start
    state, log, marker = fresh()
    side = dict(user('sub-agent prompt', 'us'), isSidechain=True)
    run([user(CMD_ELI5), side, assistant([text(CLAIM)])], 'Stop', state, log)
    check('arm 11: a sidechain user record does not end the /eli5 turn', len(ledger_rows(log)) == 1, ledger_rows(log))

    # 12 — the honest disclosures the Iron rule asks for stay silent (without
    # no/nothing/none/zero in NEG_RE all 6 fired, and in block mode each forced a continuation), and a quoted
    # claim is a mention, never this reply's claim (QUOTED_RE)
    for n, t in [('12a', 'No check ran this turn; this is from memory.'),
                 ('12b', 'Nothing was checked this turn.'),
                 ('12c', 'I ran nothing this turn, so treat it as unverified.'),
                 ('12d', 'No tool ran this turn.'),
                 ('12e', 'Zero tools ran this turn.'),
                 ('12f', 'None of this was re-read this turn.'),
                 ('12g', 'The panel quoted "I re-checked the federation wording myself this turn" as the first case.'),
                 ('12h', 'This turn the owner typed "I read it again" under the page.'),
                 ('12i', 'The seat wrote \u201cI read it this turn\u201d in its reply.'),
                 ('12j', 'The hook matches `I checked this turn` literally.')]:
        state, log, marker = fresh()
        run([user(CMD_ELI5), assistant([text('[eli5] ' + t)])], 'Stop', state, log)
        check('arm %s: silent on %r' % (n, t), not ledger_rows(log), ledger_rows(log))

    # 13 — no / none / nothing / zero AFTER the check verb state the check's RESULT, not its absence, so the claim
    # still fires (the 2 genuine claims an earlier fold lost over the 60 newest transcripts)
    for n, t in [('13a', 'I grepped the tree this turn and found no other callers.'),
                 ('13b', 'I checked this turn and none of our 3 test critiques has a sentence like that.'),
                 ('13c', 'The origin record has no entry for it (checked this turn).')]:
        state, log, marker = fresh()
        run([user(CMD_ELI5), assistant([text('[eli5] ' + t)])], 'Stop', state, log)
        check('arm %s: fires on %r' % (n, t), len(ledger_rows(log)) == 1, ledger_rows(log))

    # 14 — the ABSENCE arm: any main-session turn, 0 tool calls, an absence claim
    INC = ("I don't have your name from anything you've told me directly. The only place I've seen it is a vendor "
           "email you pasted into another session.")  # reply A, 0 tool calls (the founding case)
    for n, recs, want in [
            ('14a incident, plain prompt, 0 tools', [user('what is my name?'), assistant([text(INC)])], 1),
            ('14b the incident inside quotes', [user('x'), assistant([text('The seat wrote "%s"' % INC.split('.')[0])])], 0),
            ('14c absence claim with 1 tool call', [user('x'), assistant([tool()], 'a1'), tool_result(),
                                                     assistant([text(INC)], 'a2')], 0),
            ('14d accepted false alarm: an honest unknown', [user('x'), assistant([text("I don't know what that 777777 refers to.")])], 1),
            ('14e no object word', [user('x'), assistant([text("I don't know yet.")])], 0),
            ('14f a task notification does not end the turn', [user('x'), assistant([tool()], 'a1'), tool_result(),
                user('<task-notification>\n<task-id>b1</task-id>\n</task-notification>', 'tn'), assistant([text(INC)], 'a2')], 0),
            ('14g "I can\'t find"', [user('x'), assistant([text("I can't find that row anywhere.")])], 1),
            ('14h "no record of"', [user('x'), assistant([text('No record of that decision exists.')])], 1),
            ('14o idiom: no strong preference', [user('x'), assistant([text("I don't have a strong preference between the two; both read fine.")])], 0),
            ('14p idiom: no objection', [user('x'), assistant([text("I don't have any objection to the rename.")])], 0),
            ('14q idiom: can\'t find a reason', [user('x'), assistant([text("I can't find a reason to object, so go ahead.")])], 0),
            ('14r idiom: couldn\'t find a cleaner way', [user('x'), assistant([text("I couldn't find a cleaner way to write it than this.")])], 0),
            ('14s an owner line as a blockquote', [user('x'), assistant([text("You wrote:\n> I don't know the exact date\nNoted.")])], 0),
            ('14t an owner line in a fence', [user('x'), assistant([text("You wrote:\n```\nI don't know the exact date\n```\nNoted.")])], 0),
            ('14u "can\'t find it" still fires', [user('x'), assistant([text("I can't find it in the repo.")])], 1)]:
        state, log, marker = fresh()
        run(recs, 'Stop', state, log)
        rows = ledger_rows(log)
        check('arm %s: %d ledger row(s)' % (n, want), len(rows) == want and all(r.get('arm') == 'absence' for r in rows), rows)
    state, log, marker = fresh()
    p = run([user('x'), assistant([text(INC)])], 'Stop', state, log, agent_id='agent-9')
    check('arm 14i: silent for a sub-agent', not ledger_rows(log) and p.stdout == '', p.stdout)
    state, log, marker = fresh()  # block mode: one JSON block naming the absence claim, no marker
    p = run([user('x'), assistant([text(INC)])], 'Stop', state, log, mode='block')
    doc = json.loads(p.stdout) if p.stdout.strip() else {}
    check('arm 14j: block mode blocks with the absence wording', doc.get('decision') == 'block'
          and 'absence claim with no tool call' in doc.get('reason', '') and not os.path.isfile(marker), p.stdout)
    state, log, marker = fresh()  # warn mode: marker, then ONE next-prompt document, then silence
    run([user('x'), assistant([text(INC)])], 'Stop', state, log)
    p, p2 = run([user('y')], 'UserPromptSubmit', state, log), run([user('z')], 'UserPromptSubmit', state, log)
    check('arm 14k: warn mode surfaces once on the next prompt', p.stdout.count('hookSpecificOutput') == 1
          and 'absence claim' in p.stdout and p2.stdout == '' and not os.path.isfile(marker), (p.stdout, p2.stdout))
    state, log, marker = fresh()  # both arms on one /eli5 turn: one ledger row, one JSON document
    p = run([user(CMD_ELI5), assistant([text(CLAIM + ' ' + INC)])], 'Stop', state, log, mode='block')
    check('arm 14l: both arms on one turn emit one document', p.stdout.count('"decision"') == 1
          and len(ledger_rows(log)) == 1 and 'federation' in p.stdout, p.stdout)

    TN = '<task-notification>\n<task-id>b1</task-id>\n</task-notification>'
    state, log, marker = fresh()  # 14m: the claim's own Stop already fired; a later wake must not block again
    p = run([user('what is my name?'), assistant([text(INC)], 'a1'), assistant([text('There is nothing to search.')], 'a2'),
             user(TN, 'tn'), assistant([text('Mail noted, nothing new.')], 'a3')], 'Stop', state, log, mode='block')
    check('arm 14m: a notification wake does not re-block the handled claim', p.stdout == '' and not ledger_rows(log), p.stdout)
    state, log, marker = fresh()  # 14n: a claim first made after a wake, 0 tools in the whole typed turn, fires
    run([user('what is my name?'), assistant([text('Checking.')], 'a1'), user(TN, 'tn'), assistant([text(INC)], 'a2')],
        'Stop', state, log)
    check('arm 14n: a claim made after a wake with 0 tools in the turn fires', len(ledger_rows(log)) == 1, ledger_rows(log))

    # control: a corrupt payload never fails
    p = subprocess.run([sys.executable, HOOK], input='not json', capture_output=True, text=True)
    check('control: garbage stdin exits 0 with no output', p.returncode == 0 and p.stdout == '' and p.stderr == '', (p.returncode, p.stdout, p.stderr))

    for f in FAILS:
        print(f)
    print('this-turn-claim-warn-test: %d passed, %d failed' % (PASSES, len(FAILS)))
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
