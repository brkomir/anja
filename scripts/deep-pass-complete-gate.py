#!/usr/bin/env python3
"""The deep-pass complete-pass gate: decide whether a pass's slice reports cover every line, and
on PASS (with --write) record the covered range.

Ported 2026-11-20 from the inline shell command in .claude/skills/deep-pass/SKILL.md, whose
`grep -E` patterns put a variable-width quantifier before an alternation, the shape
.claude/hooks/grep-blowup-warn.sh blocks, so an orchestrator in this harness could not run the
codified gate verbatim. Same semantics, plus the sealed-skip rule, except
the deliberate tightenings references/deep-pass-detail.md names.

Usage: deep-pass-complete-gate.py --returns DIR --topups DIR --slices N --first F --last L
           --sid8 S [--sealed FILE] [--transcript FILE] [--state-dir DIR] [--write]

The four tests (all must hold):
  1. one report per planned slice: entries in --returns named `slice-*` == N;
  2. no report (after the top-up overlay) still reads `status: dispatched`;
  3. every report AFFIRMS `Unscanned regions: none` alone on its line, or (sealed rule) declares
     unscanned ranges that are every one listed in the sealed-skip file;
  4. no line carrying "unscanned" also carries a digit range in any dash form (or "to", "through"), unless that range
     is listed in the sealed-skip file; every range the reader finds on such a line must be listed.

Top-up overlay: for slice-NN.md, `<topups>/slice-NN-topup.md` replaces the report when it reads
`status: returned`, affirms none or passes tests 3 and 4 itself, its `range:` line names every
range the slice declared (a range in the sealed-skip file needs no top-up), and the slice declared
a readable range or itself affirms none, and a slice that declared a sealed range passes tests 3 and 4
itself with its sealed ranges and the top-up's named ranges counted as read (so a region it names that
no `range:` line can be checked against, a line below its declaration or a number on its line the reader
cannot read as a range, refuses rather than riding along; a slice that declared no sealed range keeps that
gap for a line below its declaration, a known one). The overlay
is in memory; nothing is written but the record.

Sealed-skip file (default <state-dir>/deep-pass-sealed-<sid8>): one line per record range the
orchestrator lists as reads of a file the session seals, `<first>-<last> <reason words>` (a single
record is `n-n`). On the path that does not affirm none, every line carrying "unscanned" must name a
readable range and nothing else the reader cannot parse (no digit left over, and no digit on any
non-blank line below it to the end of the report, a line itself carrying "unscanned" excepted, as it is
judged as its own declaration; a digit is a decimal digit in any script, `str.isdecimal()`), so a bare
header with a list under it still refuses.

A sealed range counts as read only when the log confirms it. A pass that relies on any listed range
needs --transcript (the stripped session log, one JSON record per line, line n = record n), else
exit 2. Every record of every relied-on range must be a sealed read (an assistant record holding
only tool_use blocks, each a `Read` whose string `file_path` holds no `..` segment and, normalised,
names a place in SEALED_PLACES on path-segment boundaries), or the result of one (a user record
holding only tool_result blocks, each answering such a call at most CALL_LOOKBACK lines above,
and never once a second call above it reused that call's id). A shell, Grep or Glob call,
or any other tool, never confirms, nor does its result. Anything else refuses the whole pass,
printing record numbers only; no byte of a record, path or command is ever printed. SEALED_PLACES is a committed constant: no
flag or environment variable changes it.

Prints one verdict line, `PASS` or `REFUSE — <reason>`, then on PASS each sealed range relied on
(`sealed: <range> <reason>`), a range cleared through a top-up overlay included. A sealed line no
report declared is ignored, with a warning on stderr. With --write and PASS only, writes
`<first> <last> <UTC> <N> sampled` to <state-dir>/deep-pass-covered-<sid8>. Exit 0 PASS, 1 REFUSE,
2 bad arguments (a missing --sealed or --transcript file, or no --transcript when one is needed).
"""
import argparse
import bisect
import datetime
import json
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# The places the session seals, as path fragments matched against a `Read` call's file_path on
# path-segment boundaries (names_place): a fragment ending in "/" names a folder, one ending in "*"
# names a file-name prefix, any other ends exactly at a "/" or the path's end; a leading "-" is a
# folder-name suffix. Change only in a reviewed commit.
SEALED_PLACES = (
    ".local/state/rc26",  # the rc26 owner-blind state outside the repo
    "eval/.frame-cache/fresh-set",  # the fresh-set frame cache
    "eval/.frame-cache/owner-blind-2026-11-07",  # the 2026-11-07 owner-blind frame cache
    "plans/fresh-set-batch1-2026-11-14/OWNER-RECORD.md",  # the owner's sealed record for fresh-set batch 1
    "fresh-set-batch1/SELECTION*",  # batch 1's sealed selection files (SELECTION-<name>.md)
    "fresh-set-batch1-tools/",  # batch 1's selection tools and their outputs
    "-fetch/sealed/",  # a fetch run's sealed folder
    "-pick/selector-brief*",  # a pick run's selector briefs (selector-brief-<batch>.txt)
    "scripts/probe-results/perfect-frame/",  # the perfect-frame probe results
)
CALL_LOOKBACK = 400  # a result's call sits at most this many lines above it

# [[:space:]] in this box's UTF-8 locale: NBSP and em space included; the C0 separators U+001C-U+001F and
# NEL U+0085, which str.isspace() counts and the C library does not, excluded (measured against the old gate).
WS = "".join(c for c in map(chr, range(0x3000 + 1)) if c.isspace() and c not in "\x1c\x1d\x1e\x1f\x85")
AFFIRM_PREFIX = set(WS + "#*0123456789).-")
RANGE_PREFIX = set(WS + "*#>-")
AFFIRM_RX = re.compile(r"unscanned regions:", re.IGNORECASE)
RANGE_RX = re.compile(r"range:", re.IGNORECASE)
UNSCANNED_RX = re.compile(r"unscanned", re.IGNORECASE)

# The range grammar, in one place: hyphen, en dash, em dash, "to", "through" or "thru" between two numbers, [[:space:]]
# either side, an optional L line prefix. Scanned inside this process, never on a command line, so
# grep-blowup-warn.sh (a Bash command-string hook) does not see it; report lines are short.
_S = f"[{re.escape(WS)}]*"
_SEP = "(?:-|–|—|through|thru|to)"
SPAN_RX = re.compile(f"L?([0-9][0-9,]*){_S}{_SEP}{_S}L?([0-9][0-9,]*)")
# The fourth test's `[0-9]\s*(-|–|—|to)\s*L?[0-9]`, in a lookahead so every start digit is a hit
# (overlapping: in 1-2-3 both 1-2 and 2-3 must be checked against the sealed spans).
DIGIT_SPAN_RX = re.compile(f"(?=[0-9]{_S}{_SEP}{_S}L?([0-9]))")
# A list marker before "unscanned" (`8) `, `3. `, `- `, `## `): its digits are an ordinal, not a record.
# A bare leading number (`7000 unscanned`) is a record and must stay visible to the unread-digit test,
# and so is a marker-shaped number of 3 or more digits (`7000. unscanned`): an ordinal has at most 2.
LIST_MARKER_RX = re.compile(f"^[{re.escape(WS)}#*>-]*(?:[0-9]{{1,2}}[).][{re.escape(WS)}])?")


def is_digit(c):
    # A decimal digit in any script, not only 0-9 (isdecimal, the class a regex \d matches, chosen over
    # isdigit, which adds superscripts): the range reader takes only 0-9, so a region written in fullwidth or
    # Arabic-Indic digits is no range it can clear, and on the sealed path it must refuse rather than pass.
    return c.isdecimal()


def ranges_in(line):
    """grep -o of SPAN_RX, leftmost and non-overlapping, each normalised the shell's way (commas
    and L dropped, the separator made `-`). Returns [(normalised, start, end)]."""
    return [(f"{m[1].replace(',', '')}-{m[2].replace(',', '')}", m.start(), m.end()) for m in SPAN_RX.finditer(line)]


def digit_range_hits(line):
    """Every DIGIT_SPAN_RX hit: [(first digit index, second digit index)]."""
    return [(m.start(), m.start(1)) for m in DIGIT_SPAN_RX.finditer(line)]


def affirms_line(line):
    """`^[[:space:]#*0-9).-]*unscanned regions:[[:space:]*]*none[[:space:]*.]*$`, case-insensitive."""
    m = AFFIRM_RX.search(line)
    if not m or not all(c in AFFIRM_PREFIX for c in line[: m.start()]):
        return False
    rest = line[m.end():].lstrip(WS + "*")
    if rest[:4].lower() != "none":
        return False
    return all(c in WS + "*." for c in rest[4:])


def affirms(lines):
    """Some line of the report affirms `Unscanned regions: none` alone."""
    return any(affirms_line(line) for line in lines)


def is_range_line(line):
    """`^[[:space:]*#>-]*range:`, case-insensitive."""
    m = RANGE_RX.search(line)
    return bool(m) and all(c in RANGE_PREFIX for c in line[: m.start()])


def read_lines(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read().split("\n")


def declared(lines):
    """Normalised ranges on the lines carrying "unscanned", in order."""
    return [r for line in lines if UNSCANNED_RX.search(line) for r, _, _ in ranges_in(line)]


def declaration_below(lines, i):
    """The lines continuing the "unscanned" line i: every non-blank line after it, to the end of the
    report, whatever its shape. No rule for where a declaration ends can be written: every list-item
    shape, lead-in or heading a rule names leaves the next shape (a second prose line, an en-dash or
    `a)` bullet) naming an unread region below it, so the gate reads to the end and errs toward refusing."""
    return [line for line in lines[i + 1:] if line.strip(WS)]


def judge(lines, sealed):
    """Tests 3 and 4 on one report: (None, sealed ranges it relied on) when it passes, else (reason, set()).
    One pass over the "unscanned" lines; a range refusal returns at once, and the sealed-path refusals
    (no readable range, an unread digit) are kept for after the loop, so the reasons keep their order."""
    all_ranges, no_range, unread = [], False, None
    for i, line in enumerate(lines):
        if not UNSCANNED_RX.search(line):
            continue
        found = ranges_in(line)
        all_ranges.extend(r for r, _, _ in found)
        bad = [r for r, _, _ in found if r not in sealed]
        if bad:
            return f"declares unscanned range {bad[0]!r} not in the sealed-skip file", set()
        covered = [(s, e) for _, s, e in found]
        for p, q in digit_range_hits(line):
            if not any(s <= p and q < e for s, e in covered):
                return f"declares unscanned range {line.strip()[:80]!r} not in the sealed-skip file", set()
        no_range = no_range or not found
        if unread is None:
            body = LIST_MARKER_RX.sub("", line, count=1)  # a marker only at the line's own start, never after a range
            for _, s, e in reversed(ranges_in(body)):
                body = body[:s] + body[e:]
            unread_digit = any(map(is_digit, body))
            digit_below = any(any(map(is_digit, b)) for b in declaration_below(lines, i) if not UNSCANNED_RX.search(b))
            if unread_digit or digit_below:
                unread = line
    relied = {r for r in all_ranges if r in sealed}
    if affirms(lines):
        return None, relied
    if not all_ranges:
        return "never affirms `Unscanned regions: none` alone on its line", set()
    if no_range:
        return "a line carrying \"unscanned\" names no range the gate can read, so the sealed rule cannot clear it", set()
    if unread is not None:
        return f"a line carrying \"unscanned\" also names a region the gate cannot read, so the sealed rule cannot clear it: {unread.strip()[:80]!r}", set()
    return None, relied


def parse_sealed(path):
    """{range: reason}, or raises ValueError naming the bad line."""
    sealed = {}
    for n, raw in enumerate(read_lines(path), 1):
        line = raw.strip()
        if not line:
            continue
        parts = line.split(None, 1)
        a, dash, b = parts[0].partition("-")
        ok = dash and a.isascii() and a.isdigit() and b.isascii() and b.isdigit() and len(parts) == 2
        if not ok or int(a) > int(b):
            raise ValueError(f"sealed-skip line {n} is not `<first>-<last> <reason>`: {line[:80]!r}")
        sealed[parts[0]] = parts[1]
    return sealed


def merge(spans):
    """Sorted, merged (first, last) spans."""
    out = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1] + 1:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def within(n, spans, starts):
    i = bisect.bisect_right(starts, n) - 1
    return i >= 0 and n <= spans[i][1]


def is_sealed_read(block):
    """True when a tool_use block is a `Read` whose string `file_path` holds no `..` segment and,
    after os.path.normpath, names a SEALED_PLACES place on path-segment boundaries. Any other tool never confirms: a shell
    command can read a sealed file and ordinary files in one record."""
    if block.get("name") != "Read":
        return False
    inp = block.get("input")
    path = inp.get("file_path") if isinstance(inp, dict) else None
    if not isinstance(path, str) or ".." in path.split("/"):
        return False
    path = os.path.normpath(path)
    return any(names_place(path, place) for place in SEALED_PLACES)


def names_place(path, place):
    """`place` occurs in `path` on path-segment boundaries: it starts a segment (or itself starts
    with "-") and ends one (or itself ends with "/", or with "*", a file-name prefix), so a sibling
    whose name merely starts or ends with a sealed name (fresh-set-2/, rc260/, OWNER-RECORD.md.bak)
    never confirms."""
    prefix = place.endswith("*")
    place = place.rstrip("*")
    i = path.find(place)
    while i >= 0:
        j = i + len(place)
        if (place[0] == "-" or i == 0 or path[i - 1] == "/") and (prefix or place[-1] == "/" or j == len(path) or path[j] == "/"):
            return True
        i = path.find(place, i + 1)
    return False


def confirmed(rec, n, calls):
    """Record n is a path-confirmed read of a sealed place: a call whose every block is a sealed
    `Read`, or a result whose every block answers such a call at most CALL_LOOKBACK lines above."""
    msg = rec.get("message") if isinstance(rec, dict) else None
    content = msg.get("content") if isinstance(msg, dict) else None
    if not isinstance(content, list) or not content or not all(isinstance(b, dict) for b in content):
        return False
    kinds = {b.get("type") for b in content}
    if kinds == {"tool_use"} and rec.get("type") == "assistant":
        return all(is_sealed_read(b) for b in content)
    if kinds == {"tool_result"} and rec.get("type") == "user":
        for b in content:
            call = calls.get(b.get("tool_use_id"))
            if call is None or not 0 < n - call[0] <= CALL_LOOKBACK or not call[1]:
                return False
        return True
    return False


def unconfirmed_records(transcript, ranges):
    """Record numbers inside `ranges` [(first, last)] that are not path-confirmed. Streams the log
    and parses only the lines inside a range or within CALL_LOOKBACK above one; reads tool INPUT
    only, never a result body."""
    need = merge(ranges)
    look = merge((max(1, a - CALL_LOOKBACK), b) for a, b in need)
    need_starts, look_starts = [a for a, _ in need], [a for a, _ in look]
    last = need[-1][1]
    calls = {}
    bad = [0] if need[0][0] < 1 else []  # record 0 does not exist: records count from 1
    n = 0  # the last record read; drives the past-the-end check below
    with open(transcript, "rb") as f:
        for n, raw in enumerate(f, 1):
            if n > last:
                n = last
                break
            if not within(n, look, look_starts):
                continue
            try:
                rec = json.loads(raw)
            except Exception:
                rec = None
            if within(n, need, need_starts) and not confirmed(rec, n, calls):
                bad.append(n)
            msg = rec.get("message") if isinstance(rec, dict) else None
            content = msg.get("content") if isinstance(msg, dict) else None
            for b in content if isinstance(content, list) else ():
                if isinstance(b, dict) and b.get("type") == "tool_use" and isinstance(b.get("id"), str):
                    calls[b["id"]] = (n, is_sealed_read(b) and b["id"] not in calls)  # a reused id is never trusted
    for a, b in need:  # a record past the end of the log
        bad.extend(range(max(a, n + 1), b + 1))
    return sorted(bad)


def runs(numbers):
    """1,2,3,7 -> '1-3, 7'."""
    out, i = [], 0
    while i < len(numbers):
        j = i
        while j + 1 < len(numbers) and numbers[j + 1] == numbers[j] + 1:
            j += 1
        out.append(str(numbers[i]) if i == j else f"{numbers[i]}-{numbers[j]}")
        i = j + 1
    return ", ".join(out)


class NeedsTranscript(Exception):
    pass


def gate(args):
    """Returns (verdict, sealed ranges relied on, sealed ranges no report declared, {range: reason})."""
    sealed_path = args.sealed or os.path.join(args.state_dir, f"deep-pass-sealed-{args.sid8}")
    sealed = {}
    if args.sealed and not os.path.isfile(args.sealed):
        raise FileNotFoundError(f"--sealed {args.sealed} does not exist")
    if args.transcript and not os.path.isfile(args.transcript):
        raise FileNotFoundError(f"--transcript {args.transcript} does not exist")
    if os.path.isfile(sealed_path):
        try:
            sealed = parse_sealed(sealed_path)
        except ValueError as e:
            return f"REFUSE — {e}", set(), set(), {}

    try:
        entries = os.listdir(args.returns)
    except OSError:
        entries = []
    reports = sorted(e for e in entries if e.startswith("slice-") and e.endswith(".md"))
    view = {name: read_lines(os.path.join(args.returns, name)) for name in reports}
    seen = set()
    for lines in view.values():
        seen.update(declared(lines))

    # Top-up overlay: walk the slice reports, never the top-up dir.
    overlaid = set()
    for name, lines in list(view.items()):
        t = os.path.join(args.topups, name[: -len(".md")] + "-topup.md")
        if not os.path.isfile(t):
            continue
        tlines = read_lines(t)
        seen.update(declared(tlines))
        if not any(line.strip() == "status: returned" for line in tlines):
            continue
        if not (affirms(tlines) or judge(tlines, sealed)[0] is None):
            continue
        mine = declared(lines)
        named = {r for line in tlines if is_range_line(line) for r, _, _ in ranges_in(line)}
        if any(r not in named and r not in sealed for r in mine):
            continue
        if not mine and not affirms(lines):
            continue
        # A slice the overlay clears partly through the sealed rule must pass that rule's reading itself (its
        # sealed and top-up-named ranges as read): a region it names that no range: line can be checked against
        # (a line continuing the declaration, a number on its line the reader cannot read as a range) would
        # otherwise ride along on any top-up.
        if any(r in sealed for r in mine) and judge(lines, {**sealed, **dict.fromkeys(named, "")})[0] is not None:
            continue
        view[name] = tlines
        overlaid.update(r for r in mine if r in sealed and r not in named)

    relied = set()
    count = sum(1 for e in entries if e.startswith("slice-"))
    if count != args.slices:
        verdict = f"REFUSE — {count} slice reports in {args.returns}, {args.slices} planned"
    else:
        verdict = "PASS"
        for name in reports:
            # A status is its own line: a finding that quotes `status: dispatched` in prose is not a stub.
            if any(line.strip() == "status: dispatched" for line in view[name]):
                verdict = f"REFUSE — {name} is still a dispatch stub (status: dispatched)"
                break
        if verdict == "PASS":
            for name in reports:
                why, used = judge(view[name], sealed)
                relied |= used
                if why:
                    verdict = f"REFUSE — {name} {why}"
                    break
        # test 3's count in the shell form ran over slice-*.md only: a non-.md slice-* entry satisfies test 1 and must still refuse
        if verdict == "PASS" and len(reports) != args.slices:
            verdict = f"REFUSE — {len(reports)} slice-*.md reports for {args.slices} planned slices"
    relied |= overlaid
    if verdict == "PASS" and relied:
        if not args.transcript:
            raise NeedsTranscript("the pass relies on a sealed-skip range, so --transcript <stripped session log> is required")
        bad = unconfirmed_records(args.transcript, [tuple(map(int, r.split("-"))) for r in relied])
        if bad:
            verdict = f"REFUSE — {len(bad)} record(s) of the listed ranges are not path-confirmed reads of a sealed place: {runs(bad)}"
    if verdict != "PASS":
        relied = set()
    return verdict, relied, {r for r in sealed if r not in seen}, sealed


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--returns", required=True)
    p.add_argument("--topups", required=True)
    p.add_argument("--slices", required=True, type=int)
    p.add_argument("--first", required=True, type=int)
    p.add_argument("--last", required=True, type=int)
    p.add_argument("--sid8", required=True)
    p.add_argument("--sealed")
    p.add_argument("--transcript")
    p.add_argument("--state-dir", default=os.path.join(REPO, ".claude", "state"))
    p.add_argument("--write", action="store_true")
    args = p.parse_args(argv)
    if len(args.sid8) != 8 or not args.sid8.isalnum() or args.slices < 1 or args.first > args.last:
        print("deep-pass-complete-gate: need --sid8 of 8 letters or digits, --slices >= 1, --first <= --last", file=sys.stderr)
        return 2
    try:
        result = gate(args)
    except (FileNotFoundError, NeedsTranscript) as e:
        print(f"deep-pass-complete-gate: {e}", file=sys.stderr)
        return 2
    verdict, relied, unused, sealed = result
    print(verdict)
    for r in sorted(relied):
        print(f"sealed: {r} {sealed.get(r, '')}".rstrip())
    for r in sorted(unused):
        print(f"warning: sealed range {r} is declared by no report; ignored", file=sys.stderr)
    if verdict != "PASS":
        return 1
    if args.write:
        os.makedirs(args.state_dir, exist_ok=True)
        stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with open(os.path.join(args.state_dir, f"deep-pass-covered-{args.sid8}"), "w") as f:
            f.write(f"{args.first} {args.last} {stamp} {args.slices} sampled\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
