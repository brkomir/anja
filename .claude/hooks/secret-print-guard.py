#!/usr/bin/env python3
"""secret-print-guard.py — PreToolUse (Bash, Monitor, Read, Grep), BLOCK mode: refuses a call that would print the
contents of a secret-bearing local config file into the transcript.

Why: the env block of .claude/settings.local.json and the .env files can hold live credentials, and a session that
prints one puts it into the transcript. A warning does not stop such a print, so this guard refuses it. A transcript
copy goes to the model API and cannot be fully scrubbed, so a printed credential must be rotated.

Targets (matched on the file's own name, case-insensitively, since APFS is case-insensitive):
  * settings.local.json and its backup spellings (settings.local.json.bak, "settings.local copy.json"): any folder.
  * secret env files: .env, .envrc, and every name that starts .env / .envrc followed by a non-letter, non-digit
    character (.env.local, .env.production, .env.local.bak, ".env copy.local", .env~). <x>.env is NOT a
    target (it read JS's `s.env` and plan prose as file names in the corpus replay, and no such file exists here).
    NOT a template: a name ending .example, .sample, .template or .dist (.env.example, .env.local.example).
  * A wildcard word (.env*, .*, .claude/*, *.json in a .claude folder) counts when it could match a target.
A Read is also checked against the file's resolved path, so a link to a target is refused.

What counts as printing (Bash and Monitor): the command is split into pipelines with a small shell lexer (quotes,
escapes, $(...), `...`, <(...), heredocs, redirects with their fd). Data read from a target is followed down the
pipe: a stage that prints it (cat, head, tail, less, sed, awk, cut, sort, grep/rg without -l/-L/-c/-q, od, xxd,
strings, base64, diff, jq/yq unless the filter is keys/length/type, ...) taints its output; a counting or hashing
stage (wc, shasum, grep -c, ...) or a stdout redirect to a file ends the taint. A pipeline whose final stdout is
tainted is refused. Also refused: cp/dd/install/ditto/rsync of a target to /dev/stdout, /dev/stderr, /dev/tty or
/dev/fd/1-2, and vercel env pull to one of those; find -exec <printer> over a target; xargs <printer> fed target names; a printer run on a loop or
assigned variable holding a target name; an inline interpreter program (node -e/-p, python -c, a heredoc into
python/node, perl -ne) whose quoted path literal (not prose) names a target and which prints what it read: the read
call inside the print call (wrapped only in pass-throughs such as json.dumps), a variable assigned from a read printed
whole or by its env/permissions block, or a dotenv value read by name; python -m json.tool on a target; the dotenv CLIs' list/get/-p (they print values); a whole-environment dump (env, printenv,
export -p, declare -p/-x, set with no arguments) and echo/printf/printenv of a secret-named variable, because the
settings env block is exported into every session's environment, and so is the same print by an interpreter
(console.log(process.env), node -p process.env.X, print(os.environ), awk ENVIRON[...]), a variable that holds a value
read from a target, and set -x in a command that also names a secret variable (xtrace echoes the expanded value); a
recursive grep/rg for a secret- or vendor-shaped pattern over a root that can hold a target. A dump piped into
cut -d= -f1, into grep '^NAME' / '^(A|B)=' where no anchored name is a prefix of a secret- or vendor-named variable,
or into grep -i on one plain non-secret token of 4+ characters, with no -v/-A/-B/-C, is allowed (it prints only names
or those variables), and so is a grep -o of upper-case key names alone over a target.
Allowed and silent: ls, stat, test/[ ], wc, chmod, touch, mv, rm, git (but git diff --no-index), shasum/md5/cksum,
source/., grep -c/-l/-L/-q, cmp without -l, diff -q, sed -i, jq 'keys' / '.x | length' / '.<one key>' (not .env or
.permissions), a parser printing key names (the dotenv one-liner in shell-traps.md), an inline program that hashes
(createHash, hashlib) or prints keys only, or prints something derived (len, a wrapper function such as which(v), one
non-secret settings key), cp to a real file, a script file run with the env file as an argument, a redirect
that WRITES a target (cat > .env.local <<EOF), and a target named only as a grep/sed/awk PATTERN.
An unknown command reading a target, or an inline program that reads one and prints something derived, is ALLOWED
with a stderr warning and a log row (fail open when unsure; the rows are the calibration corpus).
Measured before wiring by replaying this project's transcripts with a replay script that is not in this copy (counts
and arm names only; it can diff two versions). The first fold (2026-12-15, all 392 top-level transcripts: 523,744 Bash,
18,544 Monitor, 18,816 Read, 28 Grep calls) cut the Bash denies by more than a quarter, mostly names-only or non-secret
reads newly allowed, and newly refused a few; the Read, Monitor and Grep arms did not move. The first version's own
count was never reproducible (its replay was not shipped). Re-run a replay before any change to what is refused.

Known gaps (a text guard sees words, not what the shell builds at run time): a name assembled from pieces or read
from a file; while-read loops over ls output; copy/link/rename of a target and then a print of the new name; a
recursive grep/rg is refused only for a secret- or vendor-shaped pattern over a root that can hold a target (other
sweeps print only matching lines); an inline program that loops over a target's lines, or prints keys AND values;
unusual printers (vim -es, plutil -p, curl file://, tar -O: a warn at most); a secret printed by a script file. A
Grep tool call is refused only in content mode on a target path or a target-matching glob.

Exit codes: deny = exit 2 with ONE hookSpecificOutput JSON document on stdout (Claude Code reads its reason on exit 2)
and the same reason on stderr; allow = exit 0, empty stdout. Any error inside the guard: allow (exit 0) with a stderr
line and a log row. The settings.json wiring blocks ONLY when this file printed a deny document (it captures stdout
and matches `"permissionDecision": "deny"`), never on an exit code alone: python3 itself exits 2 on an unreadable
file, and so does an uncaught SystemExit(2), and either would otherwise refuse every Bash/Read/Grep/Monitor call of
every seat, sub-agents included. It also skips a missing file and carries a 10 s timeout (a timed-out PreToolUse hook
does not block). So a broken, unreadable or absent guard can never block.
Escape (the owner's; deliberately NOT named in the deny text, which reaches the seat that was just refused):
SKIP_SECRET_PRINT_GUARD=1 in the environment the HARNESS was started with (an env block in settings.json,
settings.local.json or the user-scope settings, then a restart). The wiring reads it before it runs python, so it also reaches a guard whose predicate denies everything. An
inline `SKIP_SECRET_PRINT_GUARD=1 cmd` prefix cannot reach a PreToolUse hook: the hook runs before the command, with
the session's environment. Log: <project>/.claude/logs/secret-print-guard-fires.jsonl (decision, tool, arm, target
name, agent_id, the first 300 characters of the command with key-shaped tokens masked); SECRET_PRINT_GUARD_NO_LOG=1
turns it off.
"""
import datetime
import fnmatch
import json
import os
import re
import sys

GUARD = "secret-print-guard.py"

# ----------------------------------------------------------------------------------------------------------------
# Target names
# ----------------------------------------------------------------------------------------------------------------
TEMPLATE_SUFFIX = re.compile(r"\.(example|sample|template|dist)$")
ENV_START = re.compile(r"^\.env(rc)?($|[^a-z0-9])")
SETTINGS_NAME = re.compile(r"^settings\.local([^a-z0-9].*)?$")
GLOB_CHARS = set("*?[")
# Spellings a wildcard is tested against. Dot names only for a pattern that starts with a dot (the shell does not
# match a leading dot with * or ?).
ENV_SAMPLES = [".env", ".env.local", ".envrc", ".env.production", ".env.local.bak", ".env copy.local",
               ".env.deploy-prod"]
SETTINGS_SAMPLES = ["settings.local.json"]


def _is_template(base):
    return bool(TEMPLATE_SUFFIX.search(base))


def env_name(base):
    """base: a lower-cased file name with no folder."""
    if _is_template(base):
        return False
    return bool(ENV_START.match(base))


def settings_name(base):
    return bool(SETTINGS_NAME.match(base)) and "json" in base


def literal_target(path):
    """A file name (no wildcard) that is a target. Returns the kind or None."""
    p = path.strip()
    if not p or p.endswith("/"):
        return None
    base = p.rstrip("/").rsplit("/", 1)[-1].lower()
    if env_name(base):
        return "env file"
    if settings_name(base):
        return "settings.local.json"
    folder = p.rstrip("/").rsplit("/", 1)[0].lower() if "/" in p else ""
    if SETTINGS_NAME.match(base) and folder.rsplit("/", 1)[-1] == ".claude":
        return "settings.local.json"  # a backup in .claude/ that dropped "json" (settings.local.bak)
    return None


def _glob_hits(pattern, samples):
    pat = pattern.lower()
    for s in samples:
        if s.startswith(".") and not pat.startswith("."):
            continue
        try:
            if fnmatch.fnmatchcase(s, pat):
                return True
        except Exception:  # a bracket set Python cannot compile ([z-a]) matches nothing in the shell either
            return False
    return False


def glob_target(word, cwd):
    """A wildcard word that could match a target."""
    w = word.strip()
    if not any(c in GLOB_CHARS for c in w):
        return None
    folder, _, base = w.rstrip("/").rpartition("/")
    if not base:
        return None
    if _glob_hits(base, ENV_SAMPLES):
        return "env file"
    if _glob_hits(base, SETTINGS_SAMPLES):
        last = folder.rsplit("/", 1)[-1] if folder else os.path.basename(str(cwd or "").rstrip("/"))
        try:
            if last and fnmatch.fnmatchcase(".claude", last.lower()):
                return "settings.local.json"
        except Exception:
            return None
    return None


def word_target(word, cwd):
    return literal_target(word) or glob_target(word, cwd)


# A target spelled inside program text (an inline interpreter program, a find -name value).
TEXT_TARGET = re.compile(r"(?<![A-Za-z0-9_-])(\.env(?:rc)?(?![A-Za-z0-9])[^\s'\"`),;]*|"
                         r"settings\.local[^\s'\"`),;]*json)", re.I)


def text_targets(text):
    out = []
    for m in TEXT_TARGET.finditer(text or ""):
        name = m.group(1).rsplit("/", 1)[-1]
        if literal_target(name) or glob_target(name, ""):
            out.append(name)
    return out


# ----------------------------------------------------------------------------------------------------------------
# A small shell lexer: Command = list of pipelines; pipeline = list of Stage
# ----------------------------------------------------------------------------------------------------------------
class Stage(object):
    def __init__(self):
        self.words = []      # unquoted text of each word
        self.redirs = []     # (fd or None, op, target text)
        self.heredocs = []   # dicts: delim, strip, body
        self.subs = []       # nested Commands from $(...), `...`, <(...), >(...)


def _read_balanced_param(s, i):
    """s[i] == '{' after '$': return index after the matching '}'."""
    depth, n = 0, len(s)
    while i < n:
        c = s[i]
        if c == "\\":
            i += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return n


def parse(s, i=0, stop=None, depth=0):
    """Returns (pipelines, index after the stop character)."""
    if depth > 30:
        raise ValueError("nesting too deep")
    n = len(s)
    pipelines, pipe, stage = [], [], Stage()
    word, in_word = [], False
    pending = {"redir": None}  # (fd, op) awaiting its target word
    heredoc_queue = []
    paren = 0

    def end_word():
        nonlocal word, in_word
        if not in_word:
            return
        text = "".join(word)
        if pending["redir"] is not None:
            fd, op = pending["redir"]
            pending["redir"] = None
            if op in ("<<", "<<-"):
                hd = {"delim": text, "strip": op == "<<-", "body": None}
                stage.heredocs.append(hd)
                heredoc_queue.append(hd)
            else:
                stage.redirs.append((fd, op, text))
        else:
            stage.words.append(text)
        word, in_word = [], False

    def end_stage(new_pipeline):
        nonlocal stage, pipe
        end_word()
        if stage.words or stage.redirs or stage.subs or stage.heredocs:
            pipe.append(stage)
        stage = Stage()
        if new_pipeline and pipe:
            pipelines.append(pipe)
            pipe = []

    def read_heredocs(j):
        while heredoc_queue:
            hd = heredoc_queue.pop(0)
            delim = hd["delim"]
            lines = []
            while j < n:
                k = s.find("\n", j)
                line = s[j:] if k < 0 else s[j:k]
                j = n if k < 0 else k + 1
                check = line.lstrip("\t") if hd["strip"] else line
                if check == delim:
                    break
                lines.append(line)
            hd["body"] = "\n".join(lines)
        return j

    def nested(j, close):
        sub, j2 = parse(s, j, close, depth + 1)
        stage.subs.append(sub)
        return j2

    while i < n:
        c = s[i]
        if stop is not None and c == stop and not (stop == ")" and paren > 0):
            end_stage(True)
            return pipelines, i + 1
        if c == "\n":
            end_stage(True)
            i = read_heredocs(i + 1)
            continue
        if c in " \t":
            end_word()
            i += 1
            continue
        if c == "#" and not in_word:
            k = s.find("\n", i)
            i = n if k < 0 else k
            continue
        if c == "\\":
            if i + 1 < n and s[i + 1] == "\n":
                i += 2
                continue
            if i + 1 < n:
                word.append(s[i + 1])
            in_word = True
            i += 2
            continue
        if c == "'":
            k = s.find("'", i + 1)
            k = n if k < 0 else k
            word.append(s[i + 1:k])
            in_word = True
            i = k + 1
            continue
        if c == '"':
            in_word = True
            i += 1
            while i < n and s[i] != '"':
                d = s[i]
                if d == "\\" and i + 1 < n:
                    if s[i + 1] in '$`"\\':
                        word.append(s[i + 1])
                    elif s[i + 1] != "\n":
                        word.append(s[i:i + 2])
                    i += 2
                    continue
                if d == "$" and s.startswith("$((", i):
                    k = s.find("))", i)
                    k = n if k < 0 else k + 2
                    word.append(s[i:k])
                    i = k
                    continue
                if d == "$" and s.startswith("$(", i):
                    i = nested(i + 2, ")")
                    word.append("$__SUB__")
                    continue
                if d == "`":
                    i = nested(i + 1, "`")
                    word.append("$__SUB__")
                    continue
                if d == "$" and s.startswith("${", i):
                    k = _read_balanced_param(s, i + 1)
                    word.append(s[i:k])
                    i = k
                    continue
                word.append(d)
                i += 1
            i += 1
            continue
        if c == "$" and s.startswith("$((", i):
            k = s.find("))", i)
            k = n if k < 0 else k + 2
            word.append(s[i:k])
            in_word = True
            i = k
            continue
        if c == "$" and s.startswith("$(", i):
            i = nested(i + 2, ")")
            word.append("$__SUB__")
            in_word = True
            continue
        if c == "$" and s.startswith("${", i):
            k = _read_balanced_param(s, i + 1)
            word.append(s[i:k])
            in_word = True
            i = k
            continue
        if c == "`":
            i = nested(i + 1, "`")
            word.append("$__SUB__")
            in_word = True
            continue
        if c in "<>" and i + 1 < n and s[i + 1] == "(" and not in_word:
            i = nested(i + 2, ")")
            stage.words.append("$__SUB__")
            continue
        if c in "<>" or (c == "&" and i + 1 < n and s[i + 1] == ">"):
            fd = None
            if in_word and "".join(word).isdigit() and pending["redir"] is None:
                fd = "".join(word)
                word, in_word = [], False
            else:
                end_word()
            if c == "&":
                op = "&>>" if s.startswith("&>>", i) else "&>"
            else:
                op = None
                for cand in ("<<<", "<<-", "<<", "<>", "<&", ">>", ">|", ">&", "<", ">"):
                    if s.startswith(cand, i):
                        op = cand
                        break
            i += len(op)
            pending["redir"] = (fd, op)
            continue
        if c == "|":
            end_word()
            if s.startswith("||", i):
                end_stage(True)
                i += 2
            else:
                end_stage(False)
                i += 2 if s.startswith("|&", i) else 1
            continue
        if c in ";&":
            end_stage(True)
            i += 2 if s.startswith(";;", i) or s.startswith("&&", i) else 1
            continue
        if c == "(" and not in_word:
            paren += 1
            end_stage(True)
            i += 1
            continue
        if c == ")" and paren > 0:
            paren -= 1
            end_stage(True)
            i += 1
            continue
        word.append(c)
        in_word = True
        i += 1
    end_stage(True)
    return pipelines, n


# ----------------------------------------------------------------------------------------------------------------
# Command classes
# ----------------------------------------------------------------------------------------------------------------
STDOUT_DEVS = {"/dev/stdout", "/dev/stderr", "/dev/tty", "/dev/fd/1", "/dev/fd/2", "/proc/self/fd/1",
               "/proc/self/fd/2", "-"}
RESERVED = {"!", "{", "}", "if", "then", "else", "elif", "fi", "do", "done", "while", "until", "time", "coproc"}
PREFIXES = {"sudo", "command", "builtin", "exec", "nohup", "nice", "timeout", "gtimeout", "stdbuf", "caffeinate",
            "npx", "bunx", "pnpx", "doas", "noglob"}
ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\[[^\]]*\])?\+?=")
SAFE = {"ls", "exa", "eza", "tree", "wc", "stat", "gstat", "test", "[", "[[", "chmod", "chown", "chgrp", "chflags",
        "touch", "rm", "trash", "mv", "ln", "mkdir", "file", "du", "df", "realpath", "grealpath", "readlink",
        "basename", "dirname", "shasum", "sha1sum", "sha224sum", "sha256sum", "sha384sum", "sha512sum", "md5",
        "md5sum", "cksum", "b2sum", "sum", "source", ".", "unset", "true", "false", "cd", "pushd", "popd", "xattr",
        "lsof", "open", "pbcopy", "code", "cursor", "vercel", "supabase", "npm", "pnpm", "yarn", "wait", "sleep",
        "kill", "mdls", "fd", "gpg", "age", "chattr", "sync", "fswatch", "hash", "type", "which", "whence", "alias",
        "local", "readonly", "let", "shift", "return", "exit", "break", "continue", "trap", "umask", "setopt",
        "unsetopt", "emulate", "zmodload", "autoload", "compgen"}
PRINT = {"cat", "gcat", "tac", "nl", "head", "ghead", "tail", "gtail", "less", "more", "most", "pg", "bat", "batcat",
         "view", "cut", "paste", "column", "fold", "fmt", "pr", "rev", "sort", "gsort", "uniq", "comm", "sdiff",
         "join", "expand", "unexpand", "iconv", "strings", "od", "xxd", "hexdump", "hd", "base64", "gbase64",
         "base32", "uuencode", "tr", "tee", "col", "colrm", "vis", "zcat", "gzcat", "awk", "gawk", "mawk", "nawk",
         "look", "grep", "egrep", "fgrep", "ggrep", "ugrep", "ug", "zgrep", "rg", "ag", "ack", "sed", "gsed", "jq",
         "gojq", "yq", "diff", "gdiff", "colordiff", "cmp", "echo", "printf", "print", "printenv", "env"}
GREP = {"grep", "egrep", "fgrep", "ggrep", "ugrep", "ug", "zgrep", "ag", "ack"}
INTERP = re.compile(r"^(node|nodejs|deno|bun|tsx|ts-node|python|python[23](\.[0-9]+)?|pypy3?|ruby|perl|php|lua)$")
SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "fish"}

# Value-taking short options and long options, per verb (so the value is not read as a file operand).
VALUE_OPTS = {
    "grep": ("efABCmdDX", {"regexp", "file", "after-context", "before-context", "context", "max-count", "include",
                           "exclude", "exclude-dir", "include-dir", "label", "binary-files", "devices",
                           "directories", "exclude-from", "group-separator"}),
    "rg": ("efgtTmABCMjEr", {"regexp", "file", "glob", "iglob", "type", "type-not", "max-count", "after-context",
                             "before-context", "context", "max-columns", "threads", "encoding", "replace",
                             "type-add", "sort", "sortr", "max-depth", "max-filesize", "pre", "pre-glob", "colors",
                             "path-separator", "context-separator", "field-match-separator", "ignore-file",
                             "engine", "dfa-size-limit", "regex-size-limit"}),
    "sed": ("ef", {"expression", "file", "line-length"}),
    "awk": ("Fvf", set()),
    "head": ("nc", {"lines", "bytes"}),
    "tail": ("ncb", {"lines", "bytes"}),
    "cut": ("dfcb", {"delimiter", "fields", "characters", "bytes", "output-delimiter"}),
    "sort": ("ktoST", {"key", "field-separator", "output", "buffer-size", "temporary-directory"}),
    "uniq": ("fs", set()),
    "jq": ("fL", {"arg", "argjson", "slurpfile", "rawfile", "indent", "from-file"}),
    "od": ("AjNt", set()),
    "xxd": ("cglso", set()),
    "hexdump": ("efns", set()),
    "base64": ("biob", {"input", "output", "break", "wrap"}),
    "diff": ("UCxXLFI", {"unified", "context", "exclude", "exclude-from", "label", "ignore-matching-lines"}),
    "cmp": ("in", {"ignore-initial", "bytes"}),
    "strings": ("nto", set()),
    "nl": ("bdfhilnsvw", set()),
    "fold": ("w", set()),
    "tr": ("", set()),
}
ALIAS_OPTS = {"egrep": "grep", "fgrep": "grep", "ggrep": "grep", "ugrep": "grep", "ug": "grep", "zgrep": "grep",
              "gsed": "sed", "gawk": "awk", "mawk": "awk", "nawk": "awk", "ghead": "head", "gtail": "tail",
              "gsort": "sort", "gojq": "jq", "yq": "jq", "gbase64": "base64", "gdiff": "diff", "colordiff": "diff",
              "ag": "grep", "ack": "grep"}
JQ_SAFE_FILTER = re.compile(r"^\s*(\.[^|,]*\|\s*)?(keys|keys_unsorted|length|type|has\([^)]*\))\s*$"
                            r"|^\s*\.(?!env\b|permissions\b)[A-Za-z_][A-Za-z0-9_]*\s*$")
SECRET_VAR = re.compile(r"\$\{?[A-Z0-9_]*(KEY|SECRET|TOKEN|PASSWORD|PASSWD|CREDENTIAL|PRIVATE|DATABASE_URL|DB_URL|"
                        r"DSN|COOKIE|SESSION_SECRET)[A-Z0-9_]*")
SECRET_NAME = re.compile(r"^[A-Z0-9_]*(KEY|SECRET|TOKEN|PASSWORD|PASSWD|CREDENTIAL|PRIVATE|DATABASE_URL|DB_URL|DSN|"
                         r"COOKIE)[A-Z0-9_]*$")
READ_PRIM = re.compile(r"readFileSync|readFile\b|createReadStream|\bopen\s*\(|read_text|read_bytes|readlines|"
                       r"\.read\s*\(|File\.read|IO\.read|file_get_contents|dotenv_values|\.parse\s*\(|Deno\.readText"
                       r"|Bun\.file|\bslurp\b|<\$fh>|<FH>")
PRINT_PRIM = re.compile(r"console\.(log|error|dir|info|warn|table)|process\.(stdout|stderr)\.write|\bprint\b|"
                        r"\bprintf\b|\bputs\b|\bpp\b|pprint|sys\.(stdout|stderr)|\becho\b|json\.dumps?|"
                        r"util\.inspect|\bsay\b|\bp\s")
KEYS_ONLY = re.compile(r"Object\.keys\s*\(|\.keys\s*\(\s*\)|\bkeys\s*\(?\s*%")
STDIN_READ = re.compile(r"sys\.stdin|process\.stdin|\bSTDIN\b|\$stdin|readFileSync\(\s*(0|['\"]/dev/stdin)|\binput\(\)"
                        r"|fileinput|<>|<STDIN>")
ENV_PRINT = re.compile(r"process\.env|os\.environ|\bENV\[|getenv|Deno\.env")
_PRINT_OPEN = r"\b(?:console\.(?:log|dir|info|error|table)|print|pprint(?:\.pprint)?|puts|p)\s*\(?\s*"
ENV_WHOLE_PRINT = re.compile(_PRINT_OPEN + r"(?:dict\(\s*|JSON\.stringify\(\s*|json\.dumps\(\s*)?"
                             r"(?:process\.env|os\.environ|ENV|Deno\.env\.toObject\(\))\s*(?:[),;\n]|$)|"
                             r"^\s*(?:process\.env|os\.environ)\s*;?\s*$")
ENV_SECRET_READ = (r"(?:process\.env(?:\.|\[\s*['\"])|os\.environ(?:\[\s*|\.get\(\s*)['\"]|os\.getenv\(\s*['\"]|"
                   r"ENV\[\s*['\"])[A-Z0-9_]*(?:KEY|SECRET|TOKEN|PASSWORD|PASSWD|CREDENTIAL|PRIVATE|DATABASE_URL|"
                   r"DB_URL|DSN|COOKIE)[A-Z0-9_]*['\"]?\s*[\])]?")
ENV_SECRET_PRINT = re.compile(_PRINT_OPEN + ENV_SECRET_READ + r"\s*(?:[),;\n]|$)")


def opt_parse(verb, args):
    """Split args into (flags, long flags, operands). Values of known value-taking options are dropped."""
    key = ALIAS_OPTS.get(verb, verb)
    short_v, long_v = VALUE_OPTS.get(key, ("", set()))
    flags, longs, operands, values = set(), set(), [], []
    i, n = 0, len(args)
    while i < n:
        a = args[i]
        if a == "--":
            operands.extend(args[i + 1:])
            break
        if a.startswith("--") and len(a) > 2:
            name, eq, val = a[2:].partition("=")
            longs.add(name)
            if name in long_v:
                if eq:
                    values.append((name, val))
                elif i + 1 < n:
                    values.append((name, args[i + 1]))
                    i += 1
            i += 1
            continue
        if a.startswith("-") and len(a) > 1 and not (key in ("head", "tail") and a[1:].isdigit()):
            j = 1
            while j < len(a):
                ch = a[j]
                flags.add(ch)
                if ch in short_v:
                    rest = a[j + 1:]
                    if rest:
                        values.append((ch, rest))
                    elif i + 1 < n:
                        values.append((ch, args[i + 1]))
                        i += 1
                    break
                j += 1
            i += 1
            continue
        operands.append(a)
        i += 1
    return flags, longs, operands, values


class Ctx(object):
    def __init__(self, cwd):
        self.cwd = cwd
        self.var_targets = {}  # variable name -> target kind
        self.env_loaded = False
        self.local_vars = set()  # names this command assigns itself
        self.content_vars = set()  # x=$(cat .env.local): the variable HOLDS secret content
        self.warns = []
        self.denies = []


def _var_target(word, ctx):
    for name, kind in ctx.var_targets.items():
        if re.search(r"\$\{?" + re.escape(name) + r"(\}|\b)", word):
            return kind
    return None


def operand_target(word, ctx):
    return word_target(word, ctx.cwd) or _var_target(word, ctx)


def strip_stage(words, ctx):
    """Drop reserved words, assignments (recording target-valued ones) and wrapper prefixes."""
    ws = list(words)
    while ws:
        w = ws[0]
        if w in RESERVED:
            ws.pop(0)
            continue
        if ASSIGN.match(w):
            name, _, val = w.partition("=")
            name = name.rstrip("+").split("[", 1)[0]
            kind = word_target(val, ctx.cwd)
            if kind:
                ctx.var_targets[name] = kind
            ws.pop(0)
            continue
        base = w.rsplit("/", 1)[-1]
        if base in PREFIXES:
            ws.pop(0)
            while ws and ws[0].startswith("-"):
                opt = ws.pop(0)
                if base in ("nice",) and opt == "-n" and ws:
                    ws.pop(0)
            if base in ("timeout", "gtimeout") and ws:
                ws.pop(0)
            continue
        if base == "env":
            rest = ws[1:]
            k = 0
            while k < len(rest) and (rest[k].startswith("-") or ASSIGN.match(rest[k])):
                k += 1
            if k < len(rest):
                ws = rest[k:]
                continue
        break
    return ws


def _for_list(words, ctx):
    """for NAME in w1 w2 ... -> record NAME when a listed word is a target."""
    if len(words) >= 3 and words[0] in ("for", "select") and words[2] == "in":
        for w in words[3:]:
            kind = word_target(w, ctx.cwd)
            if kind:
                ctx.var_targets[words[1]] = kind
        return True
    return words[:1] in (["for"], ["case"], ["select"], ["esac"], ["function"])


def _stdout_to_file(stage):
    for fd, op, tgt in stage.redirs:
        if op in ("&>", "&>>"):
            return tgt not in STDOUT_DEVS
        if op in (">", ">>", ">|") and fd in (None, "1"):
            return tgt not in STDOUT_DEVS and not tgt.startswith("/dev/fd/")
    return False


def _stdin_target(stage, ctx):
    for fd, op, tgt in stage.redirs:
        if op in ("<", "<>") and fd in (None, "0"):
            kind = operand_target(tgt, ctx)
            if kind:
                return kind
    return None


def _interp(verb, args, stage, ctx, in_taint):
    """An interpreter stage: returns (taint, kind) for its stdout."""
    code_parts, inline, print_flag, line_mode = [], False, False, False
    i = 0
    operands = []
    while i < len(args):
        a = args[i]
        if a in ("-e", "--eval", "-c", "-E", "-p", "--print", "eval"):
            if a in ("-p", "--print"):
                print_flag = True
            if a == "-p" and verb.startswith("perl"):
                line_mode = True
                print_flag = True
                i += 1
                continue
            if i + 1 < len(args):
                code_parts.append(args[i + 1])
                inline = True
                i += 2
                continue
        if re.match(r"^-[a-zA-Z]*[np][a-zA-Z]*e$", a) and verb.startswith(("perl", "ruby")):
            line_mode = True
            print_flag = print_flag or "p" in a
            if i + 1 < len(args):
                code_parts.append(args[i + 1])
                inline = True
                i += 2
                continue
        if a == "-m" and i + 1 < len(args):
            mod = args[i + 1]
            rest = args[i + 2:]
            if mod in ("json.tool", "dotenv", "base64", "pprint", "tokenize") and any(
                    operand_target(x, ctx) for x in rest):
                return "tainted", "python -m " + mod
            if mod == "dotenv" and any(x in ("list", "get") for x in rest):
                return "tainted", "python -m dotenv list/get"
            return "clean", None
        if a == "-":
            inline = True
            i += 1
            continue
        if a.startswith("-"):
            i += 1
            continue
        operands.append(a)
        i += 1
    if not inline and not code_parts and stage.heredocs and not operands:
        inline = True
    if not inline and operands and not stage.heredocs:
        # A script file run with arguments (e.g. an ops script handed the env file): the script decides.
        if any(operand_target(x, ctx) for x in operands[1:]) or in_taint:
            ctx.warns.append(("script reads a secret file", verb))
        return "clean", None
    code = "\n".join(code_parts + [h["body"] or "" for h in stage.heredocs])
    named = path_literals(code) or [x for x in operands if operand_target(x, ctx)] or (
        [_stdin_target(stage, ctx)] if _stdin_target(stage, ctx) else [])
    if line_mode and any(operand_target(x, ctx) for x in operands) and (print_flag or PRINT_PRIM.search(code)):
        return "tainted", verb + " -n/-p over a secret file"
    if ctx.env_loaded and ENV_PRINT.search(code) and PRINT_PRIM.search(code):
        return "tainted", "inline program printing the loaded environment"
    # The settings env block is in every session's environment, so these are `env` / `echo $KEY` by another name.
    if ENV_WHOLE_PRINT.search(code) or ENV_SECRET_PRINT.search(code) or (
            print_flag and re.fullmatch(r"\s*" + ENV_SECRET_READ + r"\s*;?\s*", code)):
        return "tainted", "inline " + verb + " program printing the session environment"
    if not named:
        if in_taint and (PRINT_PRIM.search(code) or print_flag):
            if STDIN_READ.search(code) and not (KEYS_ONLY.search(code) or HASHED.search(code)):
                return "tainted", "inline " + verb + " program prints secret data from stdin"
            return "unknown", verb
        return "clean", None
    if KEYS_ONLY.search(code) or HASHED.search(code):
        return "clean", None
    if READ_PRIM.search(code) and clear_print(code, print_flag, named):
        return "tainted", "inline " + verb + " program prints the content of " + str(named[0])
    if READ_PRIM.search(code) and (PRINT_PRIM.search(code) or print_flag):
        ctx.warns.append(("inline program reads a secret file and prints something derived", verb))
    return "clean", None


PATH_LITERAL = re.compile(r"(['\"`])([^'\"`\s]{1,400})\1")
PRINT_CALL = re.compile(r"(console\.(?:log|error|dir|info|warn|table)|process\.(?:stdout|stderr)\.write|"
                        r"sys\.(?:stdout|stderr)\.write|\bprint|\bputs|\bpp|pprint(?:\.pprint)?|util\.inspect|"
                        r"\becho)\s*\(?")
DERIVED = re.compile(r"\blen\(|\.length\b|\.count\(|\bsize\b|\bin\s+[A-Za-z_]|\bbool\(|\btype\(|"
                     r"\bisinstance\(|\bhas\(|\.has\(|\bincludes\(")
ASSIGNED_READ = re.compile(r"\b([A-Za-z_$][A-Za-z0-9_$]*)\s*=\s*[^\n;=]*?(" + READ_PRIM.pattern + r"|json\.load|"
                           r"JSON\.parse|yaml\.(?:safe_)?load)")
HASHED = re.compile(r"createHash|hashlib|\bsha(1|256|512)\b|\.digest\(|md5\(")


def path_literals(code):
    """Target names held in a quoted literal that is a whole path (no spaces): a literal in prose does not count."""
    out = []
    for m in PATH_LITERAL.finditer(code or ""):
        if literal_target(m.group(2)):
            out.append(m.group(2).rsplit("/", 1)[-1])
    return out


PASS_THROUGH = {"json.dumps", "JSON.stringify", "str", "repr", "String", "util.inspect", "pprint", "pprint.pprint",
                "pformat", "pprint.pformat", "dict", "list", "Object.entries", "Object.values", "print", "console.log",
                "f", "format", "toString", ".toString", "JSON.parse", "json.load", "json.loads", "open", "fs.readFileSync",
                "readFileSync", "d.parse", "dotenv.parse", "parse", "parseEnv", "yaml.safe_load", "yaml.load"}
ONE_SETTINGS_KEY = re.compile(r"^\s*(\.get\(\s*|\[\s*)['\"]([A-Za-z0-9_]+)['\"]")
SECRET_SETTINGS_KEYS = {"env", "permissions"}


def _wrapped(arg, at):
    """Is position `at` inside a call to a function that is not a pass-through (a call that derives something)?"""
    stack = []
    for k, ch in enumerate(arg[:at]):
        if ch == "(":
            m = re.search(r"([A-Za-z_$][\w.$]*)\s*$", arg[:k])
            stack.append(m.group(1) if m else "")
        elif ch == ")" and stack:
            stack.pop()
    return any(name and name not in PASS_THROUGH and name.rsplit(".", 1)[-1] not in PASS_THROUGH for name in stack)


def _after_read(arg, m):
    """The text after the read call that the match opens (its closing parenthesis found by depth)."""
    depth, k = 0, m.end()
    if not arg[m.start():m.end()].rstrip().endswith("("):
        j = arg.find("(", m.end())
        if j < 0 or arg[m.end():j].strip():
            return arg[m.end():]
        k = j + 1
    depth = 1
    while k < len(arg) and depth:
        depth += {"(": 1, ")": -1}.get(arg[k], 0)
        k += 1
    rest = arg[k:]
    while True:  # skip chained reads: .read(), json.load(...) wrappers already closed
        mm = re.match(r"\s*\)*\s*\.(read|decode)\([^)]*\)", rest)
        if not mm:
            return rest
        rest = rest[mm.end():]


def clear_print(code, print_flag, named=()):
    """Does the program print what it read, whole or by the env block, rather than something derived from it?"""
    if print_flag:
        return True
    settings_only = bool(named) and all(settings_name(str(n).lower()) for n in named)
    names = set(m.group(1) for m in ASSIGNED_READ.finditer(code))
    reader = re.compile(READ_PRIM.pattern + r"|json\.load|JSON\.parse|yaml\.(safe_)?load")
    for m in PRINT_CALL.finditer(code):
        arg = code[m.end():m.end() + 400].split("\n", 1)[0]
        if DERIVED.search(arg):
            continue
        r = reader.search(arg)
        if r:
            if _wrapped(arg, r.start()):
                continue
            key = ONE_SETTINGS_KEY.match(_after_read(arg, r).lstrip(")"))
            if settings_only and key and key.group(2) not in SECRET_SETTINGS_KEYS:
                continue
            return True
        for name in names:
            mm = re.match(r"\s*(json\.dumps\(|JSON\.stringify\(|repr\(|str\(|String\()?\s*" + re.escape(name) +
                          r"\s*([),]|$|\[\s*['\"]env['\"]|\.env\b|\.get\(\s*['\"]env|\.(values|items)\(|"
                          r"\[\s*['\"](permissions)['\"])", arg)
            if mm:
                return True
            mm = re.match(r"\s*" + re.escape(name) + r"\s*(\[\s*|\.get\(\s*|\.)['\"]?([A-Za-z0-9_]+)", arg)
            if mm and not settings_only:
                return True  # a value read out of a parsed env file by name
    return False


def eval_stage(stage, in_taint, names_in, ctx):
    """Returns (out_taint, arm or None, names_out). out_taint: clean | tainted | unknown."""
    sub_taint = "clean"
    for sub in stage.subs:
        t = eval_command(sub, ctx, nested=True)
        if t == "tainted" or (t == "unknown" and sub_taint == "clean"):
            sub_taint = t
    words = stage.words
    if _for_list(words, ctx):
        return "clean", None, False
    ws = strip_stage(words, ctx)
    stdin_kind = _stdin_target(stage, ctx)
    if not ws:
        # $(<file) or a bare assignment; a lone `< .env.local` inside $( ) reads the file like cat.
        if sub_taint == "tainted":
            ctx.content_vars.update(w.split("=", 1)[0].rstrip("+") for w in words if ASSIGN.match(w))
        if stdin_kind:
            return "tainted", "$(< secret file)", False
        return "clean", None, False
    verb = ws[0].rsplit("/", 1)[-1].lower()
    args = ws[1:]
    names_out = any(operand_target(a, ctx) for a in args)  # this stage named a target (its output may carry names)

    # Shells: bash -c '...' / eval '...'
    if verb in SHELLS or verb == "eval":
        code = None
        if verb == "eval":
            code = " ".join(args)
        elif "-c" in args and args.index("-c") + 1 < len(args):
            code = args[args.index("-c") + 1]
        elif not args and stage.heredocs:
            code = "\n".join(h["body"] or "" for h in stage.heredocs)
        if code is not None:
            t = eval_command(parse(code)[0], ctx, nested=True)
            arm = "shell -c" if t == "tainted" else None
            return t, arm, names_out
        return ("unknown" if in_taint != "clean" else "clean"), None, names_out

    if verb == "xargs":
        k = 0
        while k < len(args) and args[k].startswith("-"):
            if args[k] in ("-I", "-n", "-P", "-L", "-d", "-E", "-s", "-J", "-R") and k + 1 < len(args):
                k += 1
            k += 1
        inner = args[k:]
        if not inner:
            inner = ["echo"]
        iv = inner[0].rsplit("/", 1)[-1].lower()
        if names_in and _prints_files(iv, inner[1:], ctx):
            return "tainted", "xargs " + iv + " over secret file names", False
        if in_taint != "clean":
            return ("tainted" if iv in PRINT else "unknown" if iv not in SAFE else "clean"), None, False
        return "clean", None, False

    if verb in ("find", "gfind"):
        mentions = False
        k = 0
        while k < len(args):
            a = args[k]
            if a in ("-name", "-iname", "-path", "-ipath", "-wholename", "-iwholename", "-regex", "-iregex") \
                    and k + 1 < len(args):
                if word_target(args[k + 1], ctx.cwd) or text_targets(args[k + 1]):
                    mentions = True
                k += 2
                continue
            if not a.startswith("-") and a not in ("(", ")", "!") and operand_target(a, ctx):
                mentions = True
            if a in ("-exec", "-execdir", "-ok", "-okdir"):
                inner = []
                k += 1
                while k < len(args) and args[k] not in (";", "+"):
                    inner.append(args[k])
                    k += 1
                if mentions and inner:
                    iv = inner[0].rsplit("/", 1)[-1].lower()
                    fake = [".env.local" if x == "{}" else x for x in inner[1:]]
                    if _prints_files(iv, fake, ctx):
                        return "tainted", "find -exec " + iv + " on a secret file", mentions
            k += 1
        return "clean", None, mentions

    if verb in ("cp", "gcp", "install", "ditto", "rsync", "scp"):
        ops = [a for a in args if not a.startswith("-")]
        if len(ops) >= 2 and ops[-1] in STDOUT_DEVS | {"/dev/fd/1"} and any(operand_target(a, ctx) for a in ops[:-1]):
            return "tainted", verb + " of a secret file to the terminal", False
        return "clean", None, names_out

    if verb == "vercel" and args[:2] == ["env", "pull"]:  # it writes every pulled value to the file it is given
        if any(a in STDOUT_DEVS for a in args[2:] if not a.startswith("-")):
            return "tainted", "vercel env pull to the terminal", False
        return "clean", None, False

    if verb == "dd":
        src = [a[3:] for a in args if a.startswith("if=")]
        dst = [a[3:] for a in args if a.startswith("of=")]
        if (src and operand_target(src[-1], ctx) or (not src and stdin_kind)) and (not dst or dst[-1] in STDOUT_DEVS):
            return "tainted", "dd of a secret file", False
        return "clean", None, False

    if verb == "openssl":
        ins = [args[k + 1] for k in range(len(args) - 1) if args[k] == "-in"]
        if ins and operand_target(ins[-1], ctx) and "-out" not in args:
            return "tainted", "openssl -in a secret file", False
        return ("unknown" if in_taint != "clean" else "clean"), None, False

    if verb == "git":
        if args[:1] == ["diff"] and "--no-index" in args and any(operand_target(a, ctx) for a in args):
            return "tainted", "git diff --no-index on a secret file", False
        return "clean", None, names_out

    if verb in ("dotenv", "dotenvx", "dotenv-cli"):
        if any(a in ("list", "get") for a in args) or "-p" in args or "--print" in args:
            return "tainted", verb + " printing values", False
        if "--" in args:
            inner = args[args.index("--") + 1:]
            if inner:
                fake = Stage()
                fake.words = inner
                saved = ctx.env_loaded
                ctx.env_loaded = True
                t, arm, _ = eval_stage(fake, "clean", False, ctx)
                ctx.env_loaded = saved
                return t, arm, False
        return "clean", None, False

    if verb in ("source", "."):
        if any(operand_target(a, ctx) for a in args):
            ctx.env_loaded = True
        return "clean", None, False

    if INTERP.match(verb):
        t, arm = _interp(verb, args, stage, ctx, in_taint == "tainted" or bool(stdin_kind))
        return t, arm, names_out
    # awk's ENVIRON is the session environment: `awk 'BEGIN{print ENVIRON["SERVICE_API_KEY"]}'` is `printenv` by name.
    if ALIAS_OPTS.get(verb, verb) == "awk" and any("print" in a and AWK_ENV.search(a) for a in args):
        return _redirect_clears(stage, "tainted"), "awk printing ENVIRON", False

    # Environment dumps and secret-named variables (the settings env block is in every session's environment).
    # strip_stage already removed an env that runs a command, so an env left here prints the environment.
    if verb == "env" or (verb == "printenv" and not [a for a in args if not a.startswith("-")]):
        return _redirect_clears(stage, "tainted"), "whole-environment dump (" + verb + ")", False
    if verb == "printenv" and any(SECRET_NAME.match(a) for a in args):
        return _redirect_clears(stage, "tainted"), "printenv of a secret-named variable", False
    if verb in ("export", "declare", "typeset", "set"):
        # `set -x` / `set -p` set shell options; only a bare `set` lists variables.
        if not args or (verb != "set" and args in (["-p"], ["-x"], ["-px"], ["-xp"], ["-gx"])):
            return _redirect_clears(stage, "tainted"), "whole-environment dump (" + verb + ")", False
        return "clean", None, False
    if verb in ("echo", "printf", "print"):
        if sub_taint == "tainted":
            return _redirect_clears(stage, "tainted"), verb + " of a substitution that read a secret file", False
        # $KEY assigned in this same command (KEY=$(grep -c ...), read -r KEY, for KEY in) is a shell variable,
        # not the session environment, unless it was assigned from a read of a secret file (content_vars).
        env_vars = set(m.group(0).lstrip("${") for a in args for m in SECRET_VAR.finditer(a))
        if env_vars - (ctx.local_vars - ctx.content_vars) or any(
                re.search(r"\$\{?" + re.escape(n) + r"(\}|\b)", a) for n in ctx.content_vars for a in args):
            return _redirect_clears(stage, "tainted"), verb + " of a secret-named variable", False
        return "clean", None, names_out

    if verb == "tee":
        # tee's operands are files it WRITES; it prints its stdin.
        if stdin_kind or in_taint == "tainted":
            return _redirect_clears(stage, "tainted"), ("tee of a secret file" if stdin_kind else None), names_out
        return ("unknown" if in_taint == "unknown" else "clean"), None, names_out
    reads = None
    if verb in PRINT or verb in SAFE:
        reads = _file_operand_target(verb, args, ctx)
    else:
        reads = next((operand_target(a, ctx) for a in args if operand_target(a, ctx)), None)
    reads = reads or stdin_kind
    if (verb in GREP or verb == "rg") and not reads and _verb_class(verb, args) == "print" and \
            sweep_reaches_secret(verb, args):
        return _redirect_clears(stage, "tainted"), verb + " sweep into hidden/ignored files for a secret name", False
    piped = in_taint if not _has_file_operands(verb, args) else "clean"
    if sub_taint != "clean" and piped == "clean":
        piped = sub_taint
    if not reads and piped == "clean":
        return "clean", None, names_out

    cls = _verb_class(verb, args)
    if cls == "print" and grep_names_only(verb, args):
        return "clean", None, names_out
    if cls == "safe":
        return "clean", None, names_out
    if cls == "print":
        out = _redirect_clears(stage, "tainted" if reads or piped == "tainted" else "unknown")
        arm = (verb + " of a secret file") if reads else None
        return out, arm, names_out
    out = _redirect_clears(stage, "unknown")
    if reads and out != "clean":
        ctx.warns.append(("unknown command reads a secret file", verb))
        return "clean", None, names_out
    return out, None, names_out


def _redirect_clears(stage, taint):
    if taint != "clean" and _stdout_to_file(stage):
        return "clean"
    return taint


def _has_file_operands(verb, args):
    flags, longs, operands, values = opt_parse(verb, args)
    key = ALIAS_OPTS.get(verb, verb)
    if key in ("grep", "rg", "sed", "awk", "jq") and not _pattern_given(key, flags, longs):
        operands = operands[1:]
    if key == "base64" and any(k in ("i", "input") for k, _ in values):
        return True
    return bool([o for o in operands if o != "-"])


def _pattern_given(key, flags, longs):
    if key in ("grep", "rg"):
        return "e" in flags or "f" in flags or "regexp" in longs or "file" in longs
    if key == "sed":
        return "e" in flags or "f" in flags or "expression" in longs or "file" in longs
    if key == "awk":
        return "f" in flags
    if key == "jq":
        return "f" in flags or "from-file" in longs
    return False


def _file_operand_target(verb, args, ctx):
    flags, longs, operands, values = opt_parse(verb, args)
    key = ALIAS_OPTS.get(verb, verb)
    if key in ("grep", "rg", "sed", "awk", "jq") and not _pattern_given(key, flags, longs):
        operands = operands[1:]
    if key == "base64":
        operands = operands + [v for k, v in values if k in ("i", "input")]
    if key in ("echo", "printf", "printenv", "env", "tr"):
        return None
    for o in operands:
        kind = operand_target(o, ctx)
        if kind:
            return kind
    return None


def _prints_files(verb, args, ctx):
    """Would `verb args <file>` print the file's content?"""
    if verb in ("echo", "printf", "ls", "stat"):
        return False
    return _verb_class(verb, args) == "print"


def _verb_class(verb, args):
    """print | safe | unknown"""
    key = ALIAS_OPTS.get(verb, verb)
    flags, longs, operands, values = opt_parse(verb, args)
    if key == "grep" or key == "rg":
        safe_short = set("lLcq")
        safe_long = {"files-with-matches", "files-without-match", "count", "count-matches", "quiet", "silent",
                     "files"}
        if flags & safe_short or longs & safe_long:
            return "safe"
        return "print"
    if key == "sed":
        if "i" in flags or "in-place" in longs or any(l.startswith("in-place") for l in longs):
            return "safe"
        return "print"
    if key == "diff":
        return "safe" if ("q" in flags or "brief" in longs) else "print"
    if key == "cmp":
        return "print" if (flags & set("lb") or longs & {"verbose", "print-bytes"}) else "safe"
    if key == "jq":
        if not _pattern_given("jq", flags, longs) and operands and JQ_SAFE_FILTER.match(operands[0]):
            return "safe"
        return "print"
    if key == "sort" and ("o" in flags or "output" in longs):
        return "safe"
    if verb in PRINT:
        return "print"
    if verb in SAFE:
        return "safe"
    return "unknown"


VENDOR_PREFIX = re.compile(r"PADDLE|SUPABASE|OPENAI|ANTHROPIC|STRIPE|RESEND|DATABASE|POSTGRES|^PG|^R2|AWS|UPSTASH|"
                           r"SENTRY|VERCEL|GITHUB|^GH_|CRON|GOOGLE|GCP|CLOUDFLARE|POSTHOG", re.I)
SECRET_ENV_SAMPLES = ["PADDLE_API_KEY", "OPENAI_API_KEY", "SUPABASE_SERVICE_ROLE_KEY", "DATABASE_URL",
                      "RESEND_API_KEY", "ANTHROPIC_API_KEY", "UPSTASH_REDIS_REST_TOKEN", "SENTRY_AUTH_TOKEN"]


def env_filter_is_names_only(stage):
    """`env | grep '^NAME'`: a grep anchored on variable names, none secret-looking, prints only those variables."""
    ws = stage.words
    if not ws or ws[0].rsplit("/", 1)[-1] not in GREP:
        return False
    flags, longs, operands, values = opt_parse(ws[0].rsplit("/", 1)[-1], ws[1:])
    if "v" in flags or "invert-match" in longs or flags & set("ABC") or "context" in longs:
        return False  # -A/-B/-C print the neighbouring variables too
    pats = [v for k, v in values if k in ("e", "regexp")] or operands[:1]
    if not pats:
        return False
    live = [n.upper() for n, v in os.environ.items() if len(v) >= 16 and (
        SECRET_NAME.match(n.upper()) or VENDOR_PREFIX.search(n))] + SECRET_ENV_SAMPLES
    for pat in pats:
        body = pat.strip()
        if not body.startswith("^"):
            # `env | grep -i FORCE_COLOR`: one plain non-secret token of 4+ characters that no credential-length
            # variable's name contains (a random credential value holding it is negligible).
            if not re.fullmatch(r"[A-Za-z0-9_]{4,}", body) or re.search(
                    r"KEY|SECRET|TOKEN|PASSWORD|PASSWD|CREDENTIAL|PRIVATE|DSN|COOKIE", body, re.I) or \
                    VENDOR_PREFIX.search(body) or any(body.upper() in n for n in live):
                return False
            continue
        body = body[1:].rstrip("=$").strip("()")
        for alt in body.split("|"):
            alt = alt.strip("()=$")
            live = [n for n, v in os.environ.items() if len(v) >= 16]  # a flag such as SKIP_X=1 holds no secret
            if any(n.upper().startswith(alt.upper()) for n in live + SECRET_ENV_SAMPLES
                   if SECRET_NAME.match(n.upper()) or VENDOR_PREFIX.search(n)):
                return False  # '^P' / '^SUPA' is a prefix of a secret variable's name, so it prints that line
            if not re.fullmatch(r"[A-Za-z0-9_]+", alt) or re.search(
                    r"KEY|SECRET|TOKEN|PASSWORD|PASSWD|CREDENTIAL|PRIVATE|DSN|COOKIE", alt, re.I) or VENDOR_PREFIX.search(alt):
                return False
    return True


NAME_ONLY_O = re.compile(r"^\^[A-Za-z0-9_\[\]\-()|*+?{},]*=?$")


def grep_names_only(verb, args):
    """grep -o '^[A-Z_]+=' / grep '^FF_X' (a plain, non-secret name): prints variable names or those lines only."""
    if verb not in GREP and verb != "rg":
        return False
    flags, longs, operands, values = opt_parse(verb, args)
    pats = [v for k, v in values if k in ("e", "regexp")] or operands[:1]
    if not pats or flags & set("vABC") or longs & {"invert-match", "context", "after-context", "before-context"}:
        return False
    if "o" in flags or "only-matching" in longs:
        # Upper-case name classes only, ending at "=" or opening on a literal prefix: a lower-case class would print
        # the leading run of a multi-line value (a PEM line).
        return all(NAME_ONLY_O.match(x) and "[^" not in x and not re.search(r"[a-z]", x) and
                   (x.endswith("=") or re.match(r"^\^[A-Z0-9_]{2,}", x)) for x in pats)
    if not all(x.strip().startswith("^") for x in pats):
        return False  # an unanchored pattern over a FILE matches values too
    fake = Stage()
    fake.words = [verb if verb in GREP else "grep"] + args
    return env_filter_is_names_only(fake)


def sweep_reaches_secret(verb, args):
    """rg --hidden --no-ignore / -uu, or grep -r from an absolute root (the shim drops its ignore files there), for a
    secret- or vendor-named pattern: it walks into .env* and settings.local.json and prints the matching lines."""
    flags, longs, operands, values = opt_parse(verb, args)
    pats = [v for k, v in values if k in ("e", "regexp")] or operands[:1]
    # An env-variable-shaped pattern (upper case, as the variables are spelled): `useGithubLogin` is code, not a key.
    if not any(SWEEP_SECRET.search(x) or re.search(VENDOR_PREFIX.pattern, x) for x in pats):
        return False
    if any(k in ("g", "glob", "iglob") and v.startswith("!") and ".env" in v for k, v in values):
        return False
    roots = operands if any(k in ("e", "regexp") for k, _ in values) else operands[1:]
    if roots and not any(_root_holds_secrets(r) for r in roots):
        return False  # src/, tests/, .claude/rules/, a named file: no .env* or settings.local.json below it
    if verb == "rg":
        u = sum(a.count("u") for a in args if a.startswith("-") and not a.startswith("--"))
        return u >= 2 or (("hidden" in longs or "." in flags) and ("no-ignore" in longs or u >= 1))
    return bool(flags & set("rR") or "recursive" in longs) and any(r.startswith("/") for r in roots)


SWEEP_SECRET = re.compile(r"[A-Z0-9_]*(KEY|SECRET|TOKEN|PASSWORD|PASSWD|CREDENTIAL|PRIVATE|DATABASE_URL|DB_URL|DSN)")


def _root_holds_secrets(root):
    r = root.rstrip("/")
    base = r.rsplit("/", 1)[-1]
    if r in ("", ".", "..", "~", "$HOME", "${HOME}") or base.lower().startswith((".claude", ".env")):
        return True
    if "." in base.lstrip("."):
        return False  # a named file (app.client.config.ts)
    return r.startswith(("/", "~")) and not re.search(r"/(src|tests|scripts|messages|docs|plans|supabase|public|node_modules)(/|$)", r)


def _cut_names(stage):
    """`cut -d= -f1` after an environment dump prints the variable names only."""
    if stage.words[:1] != ["cut"]:
        return False
    _, _, _, values = opt_parse("cut", stage.words[1:])
    return [v for k, v in values if k in ("d", "delimiter")] == ["="] and \
        [v for k, v in values if k in ("f", "fields")] == ["1"]


def eval_pipeline(pipe, ctx):
    taint, names, arm = "clean", False, None
    for stage in pipe:
        if arm and arm.startswith("whole-environment dump") and taint == "tainted" and (
                env_filter_is_names_only(stage) or _cut_names(stage)):
            taint, arm = "clean", None
            continue
        t, a, names_out = eval_stage(stage, taint, names, ctx)
        if a and t == "tainted":
            arm = a
        if t == "clean":
            arm = None
        taint, names = t, (names or names_out) and not stage.words[:1] == ["xargs"]
    return taint, arm


def eval_command(pipelines, ctx, nested=False):
    """Top level: record a deny for every pipeline whose final stdout is tainted. Nested: return the joined taint."""
    joined = "clean"
    for pipe in pipelines:
        try:
            t, arm = eval_pipeline(pipe, ctx)
        except Exception as e:  # one unreadable pipeline must not switch the guard off for the others
            ctx.warns.append(("guard could not read a pipeline", type(e).__name__))
            continue
        if nested:
            if t == "tainted" or (t == "unknown" and joined == "clean"):
                joined = t
            continue
        if t == "tainted":
            ctx.denies.append(arm or "a pipeline that prints a secret file")
        elif t == "unknown":
            ctx.warns.append(("secret data reaches an unrecognised command", "pipeline"))
    return joined


# ----------------------------------------------------------------------------------------------------------------
# Tools
# ----------------------------------------------------------------------------------------------------------------
LOCAL_ASSIGN = re.compile(r"(?:^|[\s;&|(!])([A-Za-z_][A-Za-z0-9_]*)\+?=(\"[^\"]*\"|'[^']*'|\S*)|"
                          r"\bfor\s+([A-Za-z_]\w*)\s+in\b|\bread\s+(?:-[A-Za-z]+\s+)*([A-Za-z_][A-Za-z0-9_ ]*)")


def check_bash(command, cwd):
    ctx = Ctx(cwd)
    for m in LOCAL_ASSIGN.finditer(command):
        if m.group(1) and SECRET_VAR.search(m.group(2) or ""):
            continue  # KEY_REAL="${SERVICE_API_KEY}" holds the secret: printing it is printing the key
        ctx.local_vars.update((m.group(1) or m.group(3) or m.group(4) or "").split())
    pipelines, _ = parse(command)
    eval_command(pipelines, ctx)
    # xtrace echoes every expanded command to stderr, so `set -x; curl -H "Bearer $SERVICE_API_KEY"` prints the key.
    if XTRACE.search(command) and SECRET_VAR.search(command) and not ctx.denies:
        ctx.denies.append("shell trace (set -x) over a secret-named variable")
    return ctx


AWK_ENV = re.compile(r"\bin\s+ENVIRON\b|ENVIRON\[\s*\"[A-Z0-9_]*(KEY|SECRET|TOKEN|PASSWORD|PASSWD|CREDENTIAL|PRIVATE|"
                     r"DATABASE_URL|DB_URL|DSN|COOKIE)")
XTRACE = re.compile(r"(^|[\s;&|(])(set\s+-[a-wyz]*x|set\s+-o\s+xtrace|(bash|sh|zsh)\s+-[a-wyz]*x)\b")


def check_read(path, cwd):
    p = str(path or "")
    if not p:
        return None
    kind = literal_target(p)
    if kind:
        return kind
    try:
        full = p if os.path.isabs(p) else os.path.join(cwd or os.getcwd(), p)
        real = os.path.realpath(full)
        if real != full:
            return literal_target(real)
    except Exception:
        return None
    return None


def check_grep(ti, cwd):
    if str(ti.get("output_mode") or "files_with_matches") != "content":
        return None
    kind = check_read(ti.get("path"), cwd) if ti.get("path") else None
    if kind:
        return kind
    g = str(ti.get("glob") or "")
    for part in re.split(r"[,{}]", g):
        part = part.strip()
        if part and not part.startswith("!"):
            k = literal_target(part) or glob_target(part, "")
            if k:
                return k
    return None


SAFE_ROUTES = (
    "Safe alternatives that never print a value: `ls -la <file>` / `stat` (exists, mode), `wc -l <file>`, "
    "`shasum -a 256 <file>` (did it change), `grep -c KEY <file>` / `grep -q KEY <file> && echo present` "
    "(is a key there), key NAMES only via a parser: `node -e 'const fs=require(\"fs\"),d=require(\"dotenv\");"
    "for(const f of process.argv.slice(1))console.log(f+\": \"+Object.keys(d.parse(fs.readFileSync(f))).join(\" \"))' "
    "-- <file>` for an env file, `jq 'keys' <file>` or `jq '.env | keys' .claude/settings.local.json` for the "
    "settings file. Never redact with sed/cut/awk on '=' (it prints comment lines and multi-line values whole: "
    "shell-traps.md). To change one value without reading the file: in an env file `sed -i '' 's/^KEY=.*/KEY=<new>/' "
    "<file>` (a new key: `printf 'KEY=%s\\n' ... >> <file>`); in the JSON settings file NEVER append (the file stops "
    "parsing as JSON): `jq '.env.KEY=\"<new>\"' <file> > <file>.tmp && mv <file>.tmp <file> "
    "&& chmod 600 <file>`. The Edit and Write tools cannot change these files (both need a Read first); or ask the "
    "owner. A template (.env.example) is not refused: read that for variable names.")


def deny_reason(tool, what, arm):
    return ("BLOCKED by secret-print-guard.py: this " + tool + " call would print the contents of " + what +
            " (" + arm + ") into the session transcript, which goes to the model API and cannot be scrubbed, so "
            "a printed credential has to be rotated. Nothing in this call ran. " + SAFE_ROUTES + " A dispatched agent: say in "
            "your report what you needed from the file. No session-side step gets past this guard: if a value "
            "itself is needed, ask the owner to open the file.")


LOG_MASK = re.compile(r"\b(?:sk-|sk_|pdl_|apikey_|re_|sb_secret_|sb_publishable_|ghp_|gho_|github_pat_|xox[abp]-|eyJ)"
                      r"[A-Za-z0-9_.\-]{8,}|postgres(?:ql)?://\S+|[A-Za-z0-9+_\-]{40,}")


def log(root, row):
    if os.environ.get("SECRET_PRINT_GUARD_NO_LOG") == "1":
        return
    try:
        d = os.path.join(root or os.getcwd(), ".claude", "logs")
        os.makedirs(d, exist_ok=True)
        row = dict(row, ts=datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
        with open(os.path.join(d, "secret-print-guard-fires.jsonl"), "a") as f:
            f.write(json.dumps(row) + "\n")
    except Exception:
        pass


def deny(root, row, reason):
    """The one deny channel: a log row, ONE hookSpecificOutput document on stdout, the reason on stderr, exit 2."""
    log(root, row)
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                             "permissionDecisionReason": reason}}))
    sys.stderr.write(reason + "\n")
    return 2


def main(raw, root):
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("payload is not an object")
    tool = str(data.get("tool_name") or "")
    ti = data.get("tool_input")
    if not isinstance(ti, dict):
        raise ValueError("tool_input is not an object")
    cwd = str(data.get("cwd") or os.getcwd())
    row = {"tool": tool, "agent_id": str(data.get("agent_id") or ""), "sid8": str(data.get("session_id") or "")[:8]}
    if tool in ("Bash", "Monitor"):
        command = ti.get("command")
        if command is None:
            return 0  # Monitor's ws form runs no shell
        if not isinstance(command, str):
            raise ValueError("command is not a string")
        ctx = check_bash(command, cwd)
        row["cmd"] = LOG_MASK.sub("<masked>", command)[:300]  # a typed credential must not get a durable copy here
        if ctx.denies:
            arm = ctx.denies[0]
            reason = deny_reason(tool, "a secret-bearing file or the session environment", arm)
            return deny(root, dict(row, decision="deny", arm=arm), reason)
        if ctx.warns:
            arm = "; ".join(sorted(set(w[0] + " (" + w[1] + ")" for w in ctx.warns)))
            log(root, dict(row, decision="warn", arm=arm))
            sys.stderr.write("secret-print-guard.py WARN (allowed): " + arm + ". If this prints a secret file's "
                             "content, stop and use a count/hash/key-names route instead.\n")
        return 0
    if tool == "Read":
        kind = check_read(ti.get("file_path"), cwd)
        if kind:
            name = os.path.basename(str(ti.get("file_path")))
            reason = deny_reason(tool, name, "Read of a " + kind)
            return deny(root, dict(row, decision="deny", arm="read " + kind, target=name), reason)
        return 0
    if tool == "Grep":
        kind = check_grep(ti, cwd)
        if kind:
            reason = deny_reason(tool, "a " + kind, "Grep in content mode over a " + kind)
            return deny(root, dict(row, decision="deny", arm="grep content " + kind), reason)
        return 0
    return 0


if __name__ == "__main__":
    rc = 0
    if os.environ.get("SKIP_SECRET_PRINT_GUARD") != "1":
        root, raw = os.environ.get("CLAUDE_PROJECT_DIR") or "", ""
        try:
            root = root or os.getcwd()
            raw = sys.stdin.read()
            rc = main(raw, root)
        except Exception as e:  # fail open: a broken guard must never block the fleet
            rc = 0
            sys.stderr.write("secret-print-guard.py: internal error, allowing (" + type(e).__name__ + ")\n")
            log(root, {"decision": "error", "error": type(e).__name__, "input_bytes": len(raw)})
    sys.exit(2 if rc == 2 else 0)
