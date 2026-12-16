#!/usr/bin/env python3
"""wrap-memory-update-persist.py — /wrap Step 4a: find the `### Memory Update` blocks this session's helpers
handed back and report which ones no expert MEMORY carries; `--apply` appends each missing one to its expert's
current shard (MAX END-DATE, never mtime).

Usage:
  python3 scripts/wrap-memory-update-persist.py [--sid <full session id>] [--apply]

Reads each helper transcript under ~/.claude/projects/<repo key>/<sid>/subagents/, takes its SubagentHandback
inputs (the delivered report) or, when there are none, its last text block. Every `Memory Update` heading
counts (`#`-prefixed, numbered like `### 5. Memory Update`, or bold) unless it is the message's first line; the
block under it runs to the next non-dated `#`-`###` heading, a `---` line or a `Memory-load:` line, the first line
under the heading included, and is split into one entry per dated line (`## 2026-10-26 — …`), so a block carrying
two lessons yields two; text above the first dated line is dropped. An entry ends at the blank line after its
`Revisit:` paragraph (what follows is the hand-back's own Files changed / Scratch files / STATUS text) unless a
dated line sits below it. The expert is the agent's `agentType` from its meta.json; a type with no
`.claude/skills/<type>/` directory (general-purpose, Explore, or no meta.json) has no MEMORY and is reported,
never written. Each entry's title (after the date and dash, case and markup folded) is matched against the
`## <date> — <title>` headings in that expert's `MEMORY*.md`: CARRIED on a full-title match; PREFIX when only the
first 30 characters match (printed for a hand read, never appended — a reworded persist or a different lesson
with the same opening); else MISSING. The summary line counts the deep-pass slice agents skipped (they hand back
findings, not lessons) and the helpers that yielded no entry: no Memory Update heading, or only an empty block.
Known limits: a non-dated `#`-`###` sub-heading inside an entry still ends it, and a `####` heading does not; an
entry with no `Revisit:` line runs to its block's end.

The screen (opt-in): when the words file `memory-screen-words-<first 8 chars of the sid>` exists in the
repository's `.claude/state/` or in `$FF_STATE_DIR` when that is set (the same places Step 11's reconcile
reads; a file in either turns the screen on and their terms are unioned) (one term per line, read as utf-8
with or without a BOM; blank lines, a bare `#` line and lines starting `# ` are ignored, so a term like `#7`
stays a term), every entry that is not CARRIED (one that would read NO-MEMORY, NO-TITLE, PREFIX
or MISSING) is matched on its helper label, its title when it has one, and its whole body, and a PREFIX entry
also on every near-title. Terms and text are folded the same way first: NFKC (fullwidth letters become plain),
format characters (category Cf: zero-width characters, a soft hyphen) dropped, the Unicode dashes read as `-`,
case-folded, whitespace runs folded to one space. The text is matched as folded, again with `` ` `` `*` `~`
dropped, and again with `-` `/` `_` read as spaces (extra forms only add holds). A term of letters only matches
when no letter touches it, a plural `s`/`es` allowed (`cap` never hits `capture`; it hits `caps`, `cap2`,
`cap_x`); any other term (a space, a hyphen, a digit, a dot) matches as a substring, so a phrase split over a
line break still hits and `-x` hits inside `W-x07`. A words file that yields no term (empty, only comments, a
directory, a broken link, unreadable) is an instrument failure, rc 2; with no words file one line `screen: off
(no words file for <sid8>)` goes to stderr and stdout is unchanged; a words file in one place that yields no
term stops the run even when the other place's is usable. A hit reads `SCREEN-HOLD <type> sha256:<16
hex> <N> lines (<kind>)`, the kind being the one it would otherwise have read, and never carries its title, a
helper label, a term or a target path; it is never appended and never offered for a hand read. Its sha256 is
over the held text: for an entry with a parsed title, the exact text an append would write; for one with none
(NO-TITLE, or a NO-MEMORY entry with no dated first line), the entry body followed by one newline. It is
released back to its own kind (NO-MEMORY and NO-TITLE with their label, PREFIX with both titles, MISSING
appended under `--apply`) only when its full sha256 opens a `<sha256> KEEP` line in
`.claude/state/review-reports/memory-screen-passed-<sid8>.txt`, a file the reviewer writes and this script only
reads; the summary line then ends `· K screen-held · R released` (R: entries whose sha a KEEP line carried, for
the reviewer to check against the pass file). Under `--apply` each held entry not yet passed is copied, once per
sha, to `held-<type>-<sid8>.md` (`held-no-type-<sid8>.md` for an empty type) in `$FF_HELD_DIR` (else
`~/.local/state/ff-held`; directory 700, file 600). Before any line prints, the hold folder is resolved
(realpath) and refused with rc 2 when it or an ancestor is the repository, or the main work tree when this
copy is a linked worktree (the parent of `git rev-parse --git-common-dir`, asked without the inherited GIT_* location variables;
when this copy has a `.git` entry and git cannot answer, the run is refused), compared by device and inode, never by string prefix; under `--apply`, also when it cannot be
created or written, or when a held file of this session there is a link or not a plain file. The held file is opened with O_NOFOLLOW and must be a plain file
with one link, else rc 2 and nothing copied. With the words file present, a line that is not held (CARRIED, a
released entry) whose title, near-title or helper label hits a term prints `sha256:<16 hex> (title withheld)`
there instead (for a title or a helper label, the entry's held-text sha, the one a SCREEN-HOLD line and a KEEP
use; a near-title, of that heading's title). `--screen-texts <json file> --words <words file>` runs the matcher
alone (a JSON list of texts in, a JSON list of booleans out, rc 2 when it cannot answer) for Step 11's
`wrap-reconcile.mjs`; `memory-update-fleet-recheck.py` imports `load_terms`, `hits`, `norm`, `MU_HEAD` and `MU_STOP` from this file
instead. Both readers that list unpersisted blocks send the matcher a block's helper label, its text and the
near-titles of every dated title in it, so they withhold what this screen holds without a second matcher. No
words file: output and appends exactly as before. Screen limits: it is a tripwire, not a proof of absence: a fact written with none of the listed words passes; other punctuation
inside a phrase (`zebra, crossing`), an inflection other than `s`/`es`, or a look-alike letter from another
script defeats a match; a CARRIED entry is never held (a title hit prints with its title withheld, a body or
label hit changes nothing), because its title is already in tracked memory, no route persists a CARRIED body,
and the committed-blob screens cover what is tracked; an entry appended before the words file existed is never
re-screened; the hand-back transcripts themselves are not touched; two `--apply` runs at once are not locked.

Built from an ad-hoc scratch version a wrap ran on 2026-10-27, which found 20 unpersisted blocks;
the tiers, the entry split and the stops came from a tested review patch on an earlier commit.
"""
import glob, hashlib, json, os, re, stat, subprocess, sys, unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import session_status  # noqa: E402  (the harness's project key for this repository, derived; must follow the sys.path line above)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASS_LINE = re.compile(r'^([0-9a-fA-F]{64}) KEEP(?:\s|$)')
MU_HEAD = re.compile(r'\n(?:#+ ?(?:\d+\.\s*)?|\*\*)Memory Update[^\n]*\n', re.I)
MU_STOP = re.compile(r'\n(?:#{1,3} (?!20\d\d-)|-{3,}[ \t]*\n|Memory-load:)')
ENTRY = re.compile(r'^(?:## |\*\*)?20\d\d-\d\d-\d\d [—-] ', re.M)
# An entry ends at the blank line after its Revisit paragraph; what follows is the hand-back's own text
# (Files changed, Scratch files, STATUS), unless a dated line the entry split missed sits below it.
REVISIT_END = re.compile(r'^(?:\*\*)?Revisit\b.*?(?=\n[ \t]*\n|\Z)', re.M | re.S)

def norm(t):
    return ' '.join(re.sub(r'[`*]', '', t).casefold().split())

def blocks(sub_dir):
    for f in sorted(glob.glob(os.path.join(sub_dir, 'agent-*.jsonl'))):
        try:
            meta = json.load(open(f[:-6] + '.meta.json'))
        except Exception:
            meta = {}
        desc, typ = meta.get('description', ''), meta.get('agentType', '')
        if desc.startswith('Deep-pass slice'):
            yield typ, desc, None; continue
        hand, last = [], ''
        for line in open(f, errors='replace'):
            try:
                rec = json.loads(line)
            except Exception:
                continue
            content = (rec.get('message') or {}).get('content')
            if not isinstance(content, list):
                continue
            for b in content:
                if not isinstance(b, dict):
                    continue
                if b.get('type') == 'tool_use' and b.get('name') == 'SubagentHandback':
                    hand.append(b.get('input', {}).get('message', ''))
                if rec.get('type') == 'assistant' and b.get('type') == 'text' and b.get('text'):
                    last = b['text']
        found = False
        for text in (hand or [last]):
            for m in MU_HEAD.finditer(text):
                found = True
                # The leading newline lets MU_STOP test the first line under the heading too.
                body = '\n' + text[m.end():]
                stop = MU_STOP.search(body)
                block = (body[:stop.start()] if stop else body).strip()
                starts = [e.start() for e in ENTRY.finditer(block)] or [0]
                for a, b in zip(starts, starts[1:] + [len(block)]):
                    entry = block[a:b].strip()
                    rv = REVISIT_END.search(entry)
                    if rv and not re.search(r'^(?:#+ |\*\*)?20\d\d-\d\d-\d\d\b', entry[rv.end():], re.M):
                        entry = entry[:rv.end()].rstrip()
                    yield typ, desc, entry
        if not found:
            yield typ, desc, ''

# The Unicode dashes a writer (or a model) emits in place of `-`, as escapes so each codepoint can be read:
# hyphen, non-breaking hyphen, figure dash, en dash, em dash, horizontal bar, minus sign, small em dash,
# small hyphen-minus, fullwidth hyphen-minus.
DASHES = dict.fromkeys(map(ord, '\u2010\u2011\u2012\u2013\u2014\u2015\u2212\ufe58\ufe63\uff0d'), '-')

def fold(t):
    # NFKC (fullwidth and other compatibility forms), then drop every format character (category Cf: the
    # zero-width space and joiners, a soft hyphen, a BOM), then map the dashes, then case and whitespace.
    t = ''.join(c for c in unicodedata.normalize('NFKC', t) if unicodedata.category(c) != 'Cf').translate(DASHES)
    return ' '.join(t.casefold().split())

def load_terms(path):
    """The screen's terms, or None when the words file is absent (the screen is off). A path that exists
    but is not a readable file (a directory, a broken link) yields [], which main() refuses with rc 2."""
    if not os.path.lexists(path):
        return None
    if not os.path.isfile(path):
        return []
    try:
        lines = open(path, encoding='utf-8-sig', errors='replace').read().splitlines()
    except OSError:
        return []
    terms = []
    for line in lines:
        t = fold(line)
        # Only a bare `#` and a line starting `# ` are comments, so a term such as `#7` stays a term.
        if not t or t == '#' or t.startswith('# '):
            continue
        # Letters only: not inside a longer word, a digit, `_` or a plural `s`/`es` still a hit (`cap` misses
        # `capture`, hits `cap2`, `cap_x`, `caps`). Anything else (space, hyphen, digit, dot): a folded substring.
        terms.append(re.compile(r'(?<![^\W\d_])' + re.escape(t) + r'(?:e?s)?(?![^\W\d_])') if t.isalpha() else t)
    return terms

def words_paths(sid8):
    """Every place the session's words file can sit, the set wrap-reconcile.mjs reads too: the repository's
    `.claude/state/`, and `$FF_STATE_DIR` when it is set."""
    dirs = [os.path.join(ROOT, '.claude', 'state')] + ([os.environ['FF_STATE_DIR']] if os.environ.get('FF_STATE_DIR') else [])
    return list(dict.fromkeys(os.path.join(d, f'memory-screen-words-{sid8}') for d in dirs))

def hits(terms, *texts):
    for text in texts:
        # Fold first, so a Unicode dash is already `-` when the third form reads `-` as a space.
        f = fold(text)
        forms = {f, ' '.join(re.sub(r'[`*~]', '', f).split()), ' '.join(re.sub(r'[`*~]*[-/_][`*~]*', ' ', f).split())}
        for f in forms:
            for t in terms:
                if (t in f) if isinstance(t, str) else t.search(f):
                    return True
    return False

def load_passed(path):
    if not os.path.isfile(path):
        return set()
    return {m.group(1).lower() for m in (PASS_LINE.match(l) for l in open(path, encoding='utf-8', errors='replace')) if m}

def sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()

def withheld(text):
    return f'sha256:{sha(text)[:16]} (title withheld)'

def hold_copy(hold_dir, typ, sid8, h, text):
    if not os.path.isdir(hold_dir):
        os.makedirs(hold_dir, mode=0o700, exist_ok=True)
        os.chmod(hold_dir, 0o700)
    path = os.path.join(hold_dir, f'held-{typ.replace(os.sep, "_")}-{sid8}.md')
    # Never follow a link at the held path (a symlink is refused by O_NOFOLLOW, a hard link by the link
    # count), and read the current text through the same descriptor, so nothing reaches another file.
    try:
        fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600)
    except OSError:
        fd = None
    st = os.fstat(fd) if fd is not None else None
    if st is None or not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
        if fd is not None:
            os.close(fd)
        print('INSTRUMENT FAILURE: a held file is a link or not a plain file; nothing was copied'); sys.exit(2)
    os.fchmod(fd, 0o600)
    with os.fdopen(fd, 'r+', encoding='utf-8', errors='replace') as fh:
        cur = fh.read()
        mark = f'<!-- sha256:{h} -->'
        if mark in cur:
            return
        sep = '' if not cur or cur.endswith('\n\n') else ('\n' if cur.endswith('\n') else '\n\n')
        fh.write(sep + mark + '\n' + text)

def inside(path, root):
    """True when `path` or any ancestor of it is `root`, compared by device and inode (never by string
    prefix, which a case alias or a firmlink defeats). A component that does not exist yet is skipped."""
    r = os.stat(root)
    while True:
        try:
            s = os.stat(path)
            if (s.st_dev, s.st_ino) == (r.st_dev, r.st_ino):
                return True
        except OSError:
            pass
        up = os.path.dirname(path)
        if up == path:
            return False
        path = up

def main_tree():
    """The main work tree when ROOT is a linked worktree copy (the parent of git's common dir), else ROOT's own
    tree or None (not a git repository, or git cannot answer). An inherited GIT_DIR or GIT_COMMON_DIR would answer for
    another repository, so git runs without them."""
    env = {k: v for k, v in os.environ.items() if k not in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_COMMON_DIR', 'GIT_INDEX_FILE')}
    try:
        r = subprocess.run(['git', '-C', ROOT, 'rev-parse', '--path-format=absolute', '--git-common-dir'],
                           capture_output=True, text=True, timeout=30, env=env)
    except (OSError, subprocess.SubprocessError):
        return None
    common = r.stdout.strip() if r.returncode == 0 else ''
    return os.path.dirname(common) if common else None

def hold_dir_problem(hold_dir, sid8, apply):
    """Why the hold folder cannot take a held copy, or None. Checked before any line prints: inside the
    repository (this copy, or the main work tree when this copy is a linked worktree); under --apply, a folder
    that cannot be created or written, or a held file of this session already there that is a link or not a
    plain file; or this copy has a .git entry and git cannot say which work tree is the main one."""
    tree = main_tree()
    # ROOT is a git work tree (it has a .git entry) but git cannot say which tree is the main one: fail closed.
    if tree is None and os.path.lexists(os.path.join(ROOT, '.git')):
        return 'git cannot say whether the hold folder is inside the main work tree; fix git and rerun'
    if inside(hold_dir, ROOT) or (tree and os.path.isdir(tree) and inside(hold_dir, tree)):
        return 'the hold folder resolves inside the repository; set FF_HELD_DIR to a folder outside it'
    if not apply:
        return None
    if os.path.lexists(hold_dir):
        if not os.path.isdir(hold_dir) or not os.access(hold_dir, os.W_OK | os.X_OK):
            return 'the hold folder is not a writable folder'
        for name in os.listdir(hold_dir):
            if name.startswith('held-') and name.endswith(f'-{sid8}.md'):
                st = os.lstat(os.path.join(hold_dir, name))
                if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
                    return 'a held file in the hold folder is a link or not a plain file'
        return None
    up = os.path.dirname(hold_dir)
    while not os.path.lexists(up):
        up = os.path.dirname(up)
    if not os.path.isdir(up) or not os.access(up, os.W_OK | os.X_OK):
        return 'the hold folder cannot be created'
    return None

def current_shard(d):
    dated = [p for p in glob.glob(os.path.join(d, 'MEMORY-ARCHIVE-20*.md')) if re.search(r'-\d{4}-\d\d-\d\d\.md$', p)]
    return max(dated, key=lambda p: (p[-13:-3], p[-24:-14])) if dated else os.path.join(d, 'MEMORY.md')

def screen_texts(argv):
    """`--screen-texts <json file> --words <words file>`: the screen's matcher alone, for a reader that must
    not print what the screen held (Step 11's wrap-reconcile.mjs; memory-update-fleet-recheck.py imports
    load_terms, hits and norm instead). Reads a
    JSON list of texts and prints a JSON list of booleans, one per text, from the same load_terms, fold and
    hits as the screen. Anything it cannot answer (no --words, a words file absent or yielding no term,
    input that is not a JSON list of strings) is rc 2 with no list printed, so a caller fails closed."""
    try:
        src = argv[argv.index('--screen-texts') + 1]
        words = argv[argv.index('--words') + 1]
    except (ValueError, IndexError):
        print('INSTRUMENT FAILURE: --screen-texts needs a texts file and --words <words file>'); return 2
    terms = load_terms(words)
    if not terms:
        print('INSTRUMENT FAILURE: the words file is absent or yields no term'); return 2
    try:
        texts = json.load(open(src, encoding='utf-8'))
    except (OSError, ValueError):
        texts = None
    if not isinstance(texts, list) or not all(isinstance(t, str) for t in texts):
        print('INSTRUMENT FAILURE: the texts file is not a JSON list of strings'); return 2
    print(json.dumps([hits(terms, t) for t in texts]))
    return 0

def main(argv):
    if '--screen-texts' in argv:
        return screen_texts(argv)
    sid = argv[argv.index('--sid') + 1] if '--sid' in argv else os.environ.get('CLAUDE_CODE_SESSION_ID', '')
    if not sid:
        print('INSTRUMENT FAILURE: no session id (pass --sid or set CLAUDE_CODE_SESSION_ID)'); return 2
    sub = os.path.join(session_status.project_key_dir(), sid, 'subagents')
    if not os.path.isdir(sub):
        print(f'INSTRUMENT FAILURE: no subagents directory at {sub}'); return 2
    apply, n, missing, skipped, bare = '--apply' in argv, 0, 0, 0, 0
    sid8 = sid[:8]
    # The same places Step 11's reconcile reads, as a union: a words file in either turns the screen on, and one
    # that exists but yields no term fails the run (rc 2) even when the other is usable.
    loaded = [t for t in (load_terms(p) for p in words_paths(sid8)) if t is not None]
    screen = bool(loaded)
    terms = [x for t in loaded for x in t] if all(loaded) else []
    if not screen:
        # stderr only, so stdout stays byte for byte what it was before the screen existed.
        print(f'screen: off (no words file for {sid8})', file=sys.stderr)
    if screen and not terms:
        print('INSTRUMENT FAILURE: the screen words file exists but yields no term (empty, only `#` lines, or not a file)'); return 2
    passed = load_passed(os.path.join(ROOT, f'.claude/state/review-reports/memory-screen-passed-{sid8}.txt')) if screen else set()
    hold_dir = os.environ.get('FF_HELD_DIR') or os.path.expanduser('~/.local/state/ff-held')
    if screen:
        hold_dir = os.path.realpath(hold_dir)
        problem = hold_dir_problem(hold_dir, sid8, apply)
        if problem:
            print(f'INSTRUMENT FAILURE: {problem}; nothing was held, copied or appended'); return 2
    held = released = 0
    for typ, desc, body in blocks(sub):
        if body is None:
            skipped += 1; continue
        if body == '':
            bare += 1; continue
        n += 1
        first = body.split('\n', 1)[0]
        m = re.match(r'^(?:## |\*\*)?(20\d\d-\d\d-\d\d [—-] .+?)\**$', first)
        d = os.path.join(ROOT, '.claude/skills', typ)
        title = m.group(1) if m else None
        rest = body.split('\n', 1)[1] if '\n' in body else ''
        # The held text: the append text for a titled entry, the entry body plus one newline for an untitled one.
        # Its sha is the entry's one id: SCREEN-HOLD, KEEP and every withheld title or label of this entry use it.
        text = '## ' + title + '\n' + rest.rstrip() + '\n' if m else body + '\n'
        label = withheld(text) if screen and hits(terms, desc, desc[:50]) else desc[:50]
        # Held: any kind but CARRIED, when its helper label, title or body hits and its sha opens no KEEP line
        # (a label that hits says the entry is about the sealed matter, whatever its body says).
        h = sha(text) if screen else None
        released += 1 if screen and h in passed else 0
        hold = screen and h not in passed and hits(terms, desc, title + '\n' + body if m else body)

        def held_line(kind):
            print(f'SCREEN-HOLD  {typ:<24} sha256:{h[:16]} {text.count(chr(10))} lines ({kind})')
            if apply:
                hold_copy(hold_dir, typ or 'no-type', sid8, h, text)
            return 1
        if not typ or not os.path.isdir(d):
            if hold:
                held += held_line('NO-MEMORY'); continue
            print(f'NO-MEMORY  {typ:<24} {label}'); continue
        if not m:
            if hold:
                held += held_line('NO-TITLE'); continue
            print(f'NO-TITLE   {typ:<24} {label} (read it by hand)'); continue
        key = norm(re.sub(r'^[0-9-]+ [—-] ', '', title))
        corpus = ''.join(open(p, encoding='utf-8', errors='replace').read() for p in glob.glob(d + '/MEMORY*.md'))
        have = [t for t in re.findall(r'^## 20\d\d-\d\d-\d\d [—-] (.+?)\s*$', corpus, re.M)]
        shown = withheld(text) if screen and hits(terms, title, title[:70]) else title[:70]
        if key in {norm(t) for t in have}:
            print(f'CARRIED    {typ:<24} {shown}'); continue
        near = [t for t in have if norm(t)[:30] == key[:30]]
        # A PREFIX entry is also held on a hit in a near-title alone: PREFIX sends the seat to read both by hand.
        # Every near-title, not near[0] only: which heading comes first is file order, never a property of the entry.
        if near and (hold or (screen and h not in passed and hits(terms, *near))):
            held += held_line('PREFIX'); continue
        if near:
            # The two titles share their opening, so a hit on either withholds both.
            if screen and (shown != title[:70] or hits(terms, *near, near[0][:70])):
                shown, other = withheld(text), withheld(near[0])
            else:
                other = near[0][:70]
            print(f'PREFIX     {typ:<24} {shown}\n           shares its first 30 chars with: {other} (read both; --apply skips it)'); continue
        if hold:
            held += held_line('MISSING'); continue
        missing += 1
        tgt = current_shard(d)
        print(f'MISSING    {typ:<24} {title[:70]} -> {tgt}')
        if apply:
            cur = open(tgt, encoding='utf-8').read()
            sep = '' if cur.endswith('\n\n') else ('\n' if cur.endswith('\n') else '\n\n')
            open(tgt, 'a', encoding='utf-8').write(sep + text)
    print(f'{n} block(s) found · {missing} missing' + (' · appended' if apply and missing else '')
          + f' · {bare} hand-back(s) with no Memory Update heading · {skipped} deep-pass slice(s) skipped'
          + (f' · {held} screen-held · {released} released' if screen else ''))
    if apply and missing:
        print('next: commit these appends, then /wrap Step 6b `node scripts/memory-tier-split.mjs --heal .claude/skills` re-dates, re-indexes and rolls the shards (it skips a dir already dirty when it starts)')
    return 0

if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
