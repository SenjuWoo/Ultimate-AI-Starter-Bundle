#!/usr/bin/env python3
"""In which folder does a shell command push, commit or publish?

completeness_gate.py judges the repository a push publishes. That is often not
the folder of the chat: `cd "$REPO" && git push`, `git -C X push`,
`bash -c "cd X && git push"`, `Set-Location (Join-Path $root 'app'); git push`.

This reads the command the way its shell does - quotes, comments, heredocs,
subshells, blocks, variables, shells started by the command - and follows folder
changes in the order they run. It runs nothing and only looks at whether a
folder exists. What the command does not show (the output of a program, a branch
that may not run, a folder that is not there yet) is unknown, and an unknown
folder is answered with None: no judgement is better than one about another
repository.
"""
from __future__ import annotations

import os
import re
import time
from pathlib import Path

UNKNOWN = "\0"  # stands for every part of a value the command does not show
MAX_TEXT, MAX_DEPTH, MAX_VALUE = 300_000, 25, 4096  # a value longer than any path is unknown, so F=$F$F cannot grow
MAX_SECONDS = 1.0  # a real command takes milliseconds; one built to take long gets no answer
WINDOWS = os.name == "nt"

PUSH = frozenset({"git push"})
PUBLISH = PUSH | {"gh release", "npm publish", "twine upload", "cargo publish"}
WORK = PUSH | {"git " + verb for verb in ("commit", "tag", "merge", "cherry-pick", "revert", "am", "rebase")} | {
    "gh pr", "gh release", "gh issue"}

_CD = frozenset({"cd", "chdir", "pushd", "sl", "set-location", "push-location"})
_SH = frozenset({"sh", "bash", "dash", "zsh", "ksh"})
_SAYS = frozenset({"echo", "printf", "write-host", "write-output", "write-verbose", "alias", "man", "help", "which", "type"})
_ELSEWHERE = frozenset({"ssh", "sshpass", "plink", "mosh", "docker", "docker-compose", "podman", "podman-compose", "nerdctl", "kubectl", "lxc", "multipass", "devcontainer",
                        "oc", "vagrant", "wsl", "xargs", "parallel", "find", "invoke-command", "icm"})  # also behind sudo, timeout, rtk
_MOVES = _CD | _ELSEWHERE | {"popd", "pop-location", "-c", "--git-dir", "--work-tree"}  # in a function: its arguments may run elsewhere
_REMOTE = re.compile(r"(?i)-(?:computer(?:name)?|cn|session|hostname|vmname|vmid|containerid|connectionuri)$")
_RUNS = frozenset({"foreach-object", "%", "where-object", "?", "measure-command", "invoke-command", "icm"})  # a block given to it
_JOBS = frozenset({"start-job", "sajb", "start-threadjob"})  # each shell version starts them somewhere else
_PS_COMMON = re.compile(  # parameters every PowerShell command takes, with their value
    r"(?i)-(?:(?:error|warning|information|progress)action|(?:error|warning|information|out|pipeline)variable|outbuffer"
    r"|ea|wa|infa|proga|ev|wv|iv|ov|pv|ob)(:.*)?")
_SURE = frozenset({"echo", "printf", "write-host", "set", "true", ":", "source", ".", "shopt", "unset", "pwd"})
_QUIET = frozenset({"activate", ".bashrc", ".bash_profile", ".profile", ".zshrc", "nvm.sh"})  # sourced, they set no folder of a script
_BATCH_QUIET = frozenset({"activate", "deactivate", "npm", "npx", "yarn", "pnpm", "corepack", "code", "tsc", "eslint", "gradlew", "gradle", "mvnw", "mvn", "vsdevcmd",
                          "vcvarsall", "vcvars64", "vcvars32"})  # batch files that keep the folder
_NO_BATCH = _CD | {"git", "gh", "node", "python", "py", "pip", "uv", "dotnet", "cargo",  # programs and cmd's own commands, without a path or .bat behind them
                   "popd", "set", "echo", "echo.", "rem", "if", "for", "exit", "type", "copy", "del", "md", "mkdir", "rd", "rmdir", "ren", "move", "start", "title", "ver", "timeout"}
_THROWS = frozenset({"invoke-restmethod", "irm", "invoke-webrequest", "iwr", "convertfrom-json", "add-type", "new-object"})
_STOPS = re.compile(r"(?i)(?:^|\0)-(?:erroraction|ea)[\0:]stop(?:\0|$)")  # in the words, joined with \0
_ASKS = frozenset({"[", "[[", "test", "false", "grep", "test-path"})  # what follows `&&` hangs on the answer
_PWSH_VALUE = ("-executionpolicy", "-ep", "-ex", "-exec", "-version", "-v", "-inputformat", "-outputformat", "-windowstyle",
               "-w", "-psconsolefile", "-configurationname", "-settingsfile", "-custompipename")
_POWERSHELL = re.compile(
    r"""(?m)(?:^|[;{(|&=])[ \t]*(?:\$(?:\w+:)?\w+(?:[ \t]*,[ \t]*\$\w+)*[ \t]*\+?=|(?:foreach|if|while|switch)[ \t]*\([ \t]*\$"""
    r"""|(?:Set|Get|New|Write|Push|Pop|Remove|Start|Invoke|Test|Out|Join|Copy|Move|Select|Where|ForEach|Resolve)-[A-Z]\w+|(?:set|push)-location\b)"""
    r"""|(?:^|[ \t=])[A-Za-z]:\\\w|\$env:\w|\btry[ \t]*\{|\}[ \t]*(?:catch|finally|else)\b|(?:^|;)[ \t]*[.&][ \t]*\{|\)[ \t]*\{[ \t]*\w""")
_POSIX = re.compile(r"""(?m)(?:^|[;&|(])[ \t]*(?:export[ \t]+)?[A-Za-z_]\w*=|/dev/null|(?:^|[;&|])[ \t]*(?:then|done|esac|fi)\b|\A\#!|\[\[|[ \t"'=]/[A-Za-z]/|\w\(\)[ \t]*\{""")
_GOES = re.compile(r"""(?im)((?:^|[;&|({])[ \t]*(?:cd|chdir|pushd|sl|set-location|push-location|git[ \t]+-C|\w+=|&)[ \t]*)(["'])(?=\$env:\w|/[A-Za-z]/)([^"'\n]*)\2""")  # cd "/c/my app": the path in the quotes speaks for its shell
_CMD = re.compile(r"""(?ix)(?:(?:^|[&|(\n]|\)[ \t]*else(?=[ \t])|[ \t]do(?=[ \t]))[ \t]*|(?:^|[&|(\n]|[ \t]do(?=[ \t]))[ \t]*@?if[ \t](?:"[^"\n]*"|[^\n&|()"]){0,200}[ \t])@?(?:call[ \t]+)?(?:cd|chdir)[ \t]+/d(?:[ \t]+[^\s;&|<>]|")  # not Git Bash's /d/folder
    |(?:\A|[\n&])[ \t\r@(]*(?:if[ \t]+(?:/i[ \t]+)?(?:not[ \t]+)?(?:exist|defined|errorlevel)[ \t](?![^\n]*(?:;|\n)[ \t]*then\b)  # not Bash's own if
    |if[ \t]+[^\s(;&|](?![\s\S]*?\bthen\b)    |for[ \t]+(?:/[dlrf][ \t][^\n%]{0,200})?%%?[a-z][ \t]+in[ \t]*\(|call[ \t]+[^\s;&|<>]|\.{1,2}\\[^\s;&|<>][^\n;&|<>]{0,300}&(?!&))""")
_CMD_TOO = re.compile(r"""(?i)(?:\A|[\n&|;])[ \t\r@(]*(?:(?:cd|chdir|pushd|popd)\b[^\n;&|]{0,300}&(?!&)|\.{1,2}\\[^\s;&|<>])""")  # cmd takes this another way than the others
_TEXTS = {  # quoted texts and comments as each shell reads them; one that is not closed goes to the end
    "sh": re.compile(r"""\\[\s\S]|\$'(?:[^'\\]|\\[\s\S])*(?:'|\\?\Z)|'[^']*(?:'|\Z)|"(?:[^"\\]|\\[\s\S])*(?:"|\\?\Z)|(?<![^\s;&|()])\#[^\n]*"""),
    "ps": re.compile(r"""`[\s\S]|<\#[\s\S]*?(?:\#>|\Z)|'(?:[^']|'')*(?:'|\Z)|"(?:[^"`]|`[\s\S]|"")*(?:"|`?\Z)|(?<![^\s;&|(){}])\#[^\n]*"""),
    "cmd": re.compile(r"""\^[\s\S]|"[^"\n]*(?:"|(?=\n)|\Z)""")}
_ALL = ("ps", "sh", "cmd")
_HERE = re.compile(r"""(?<![\w"'])@['"][ \t]*\r?\n""")
_HERE_END = re.compile(r"""(?m)^['"]@""")
_PLAIN = {"sh": re.compile(r"""[^\s;&|()<>"'`$\\]+"""), "ps": re.compile(r"""[^\s;&|(){}<>"'`$]+"""),
          "cmd": re.compile(r"""[^\s;&|()<>"^]+""")}
_HEREDOC = re.compile(r"""<<(-?)[ \t]*(?:'([^'\n]*)'|"([^"\n]*)"|(\\?)([^\s;&|()<>'"`]+))""")
_HERE_STRING = re.compile(r"""@(["'])[ \t]*\r?\n""")
_SH_NAME = re.compile(r"\$([A-Za-z_]\w*)")
_PS_NAME = re.compile(r"(?i)\$((?:env|global|script|local|private|using):)?([A-Za-z_]\w*)")
_PROPERTY = re.compile(r"(?:\??\.[A-Za-z_]\w*|\[[^\]\n]{0,300}\]|::\w+)+")
_TILDE = re.compile(r"((?:[A-Za-z_]\w*=)?)~(?=/|$)")
_ASSIGN = re.compile(r"(?s)([A-Za-z_]\w*)(?:\[[^\]]*\])?(\+?)=(.*)")
_GIT_VALUE = frozenset({"-c", "--namespace", "--config-env", "--exec-path", "--super-prefix"})


class Unreadable(ValueError):
    """An open quote or bracket: not this shell's syntax, or not a whole command."""


class TooLong(Exception):
    """The time for one command is used up."""


_ends = [float("inf")]  # when that is


def _tick() -> None:
    if time.monotonic() > _ends[0]:
        raise TooLong


# ---- words -------------------------------------------------------------------
# lex() gives a list of ("op", text), ("word", parts), ("group", tokens) for a
# (...) of its own, ("block", tokens) for a PowerShell {...} and ("doc", parts) for
# a heredoc or here-string. A word's parts: ("lit", text) unquoted, ("str", text)
# quoted, ("var", scope, name) with a True behind it for $script:name, ("sub", tokens),
# ("table", tokens) for @{...} and ("unknown",), with NAME behind it for ${NAME:=x}, "()" for $f.Invoke.

def _value(text: str, i: int, sh: str, depth: int, quoted: bool) -> tuple:
    """The part that starts with the `$` at i, and where it ends."""
    follow = text[i + 1:i + 2]
    if follow == "(":
        if sh == "sh" and text.startswith("$((", i):
            level = 0
            for j in range(i + 1, len(text)):
                level += (text[j] == "(") - (text[j] == ")")
                if not level:
                    return ("unknown",), j + 1
            raise Unreadable
        tokens, end = lex(text, sh, i + 2, ")", depth + 1)
        return ("sub", tokens), end
    if follow == "{":
        level = 0
        for j in range(i + 1, len(text)):
            level += (text[j] == "{") - (text[j] == "}")
            if not level:
                found = re.fullmatch(r"(?i)(env:)?(\w+)" if sh == "ps" else r"()(\w+)", text[i + 2:j])
                sets = re.match(r"([A-Za-z_]\w*):?=", text[i + 2:j]) if sh == "sh" else None
                if sets:
                    return ("unknown", sets.group(1)), j + 1
                return (("var", (found.group(1) or "").lower(), found.group(2)) if found else ("unknown",)), j + 1
        raise Unreadable
    found = (_PS_NAME if sh == "ps" else _SH_NAME).match(text, i)
    if found:
        scope, name = (found.group(1) or "", found.group(2)) if sh == "ps" else ("", found.group(1))
        part, end = ("var", "env:" if scope.lower() == "env:" else "", name), found.end()
        if scope.lower() in ("script:", "global:"):
            part += (True,)
        of = _PROPERTY.match(text, end) if sh == "ps" and not quoted else None
        if of:
            runs = re.search(r"(?i)\.(?:invoke\w*|foreach)$", of.group()) and text.startswith("(", of.end())
            return (part if name.lower() == "pwd" and of.group().lower() == ".path" else ("unknown", "()") if runs else ("unknown",)), of.end()
        return part, end
    if follow and follow in "0123456789@*#?$!-^":
        return ("unknown",), i + 2
    return ("lit", "$"), i + 1


def _quoted(text: str, i: int, sh: str, depth: int, closing: str) -> tuple:
    """Parts of a double-quoted text from i on, and the place after its closing quote ("" reads to the end)."""
    parts, plain, n = [], [], len(text)
    escape = "`" if sh == "ps" else "\\"
    stop = re.compile("[" + re.escape(closing + "$`" + escape) + "]")
    while True:
        found = stop.search(text, i)
        if not found:
            if closing:
                raise Unreadable
            plain.append(text[i:])
            i = n
            break
        plain.append(text[i:found.start()])
        i, c = found.start(), found.group()
        if c == closing:
            if sh == "ps" and text[i + 1:i + 2] == closing:
                plain.append(closing)
                i += 2
                continue
            i += 1
            break
        if c == escape:
            follow = text[i + 1:i + 2]
            if sh == "ps":
                plain.append({"n": "\n", "t": "\t", "r": "\r"}.get(follow, follow))
            else:
                plain.append("" if follow == "\n" else follow if follow and follow in '$`"\\' else "\\" + follow)
            i += 2
            continue
        if plain:
            parts.append(("str", "".join(plain)))
            plain = []
        if c == "$":
            part, i = _value(text, i, sh, depth, True)
        else:
            part, i = _backticks(text, i, depth)
        parts.append(part)
    return parts + [("str", "".join(plain))], i


def _backticks(text: str, i: int, depth: int) -> tuple:
    found = re.compile(r"(?s)`((?:[^`\\]|\\.)*)`").match(text, i)
    if not found:
        raise Unreadable
    return ("sub", lex(re.sub(r"\\([`$\\])", r"\1", found.group(1)), "sh", 0, "", depth + 1)[0]), found.end()


def _bodies(text: str, i: int, docs: list) -> int:
    """Read the heredocs announced on the line that ends before i."""
    for closing, tabs, literal, parts, depth in docs:
        end = re.compile(r"(?m)^" + (r"\t*" if tabs else "") + re.escape(closing) + r"\r?$").search(text, i)
        body = text[i:end.start() if end else len(text)]
        parts.extend([("str", body)] if literal else _quoted(body, 0, "sh", depth, "")[0])
        i = min(end.end() + 1, len(text)) if end else len(text)
    return i


_BRANCHES = frozenset({"if", "while", "until", "for", "select", "case"})
_OPENERS = frozenset({"then", "do", "else", "if", "elif", "while", "until", "{", "!"})  # a command follows


def lex(text: str, sh: str, i: int = 0, until: str = "", depth: int = 0) -> tuple:
    """Tokens of text from i up to the closing `until`, and the place after it."""
    if depth > MAX_DEPTH:
        raise Unreadable
    out, docs, n, plain = [], [], len(text), _PLAIN[sh]
    word, target = None, False  # target: the next word is where a redirect goes
    cases, pattern = 0, False  # open case commands; the next ) ends a pattern, not this group

    def end_word():
        nonlocal word, target, cases, pattern
        if word is not None:
            if not target:
                if sh == "sh" and word in ([("lit", "case")], [("lit", "esac")]) and (
                        not out or out[-1][0] == "op" or _bare(out[-1]) in _OPENERS):
                    pattern = word[0][1] == "case"
                    cases = max(0, cases + (1 if pattern else -1))
                out.append(("word", word))
            word, target = None, False

    def add(part):
        nonlocal word
        if word is None:
            word = []
        word.append(part)

    while i < n:
        _tick()
        c = text[i]
        if c == "\n":
            end_word()
            target = False
            out.append(("op", "\n"))
            i += 1
            if docs:
                i, docs = _bodies(text, i, docs), []
        elif c.isspace() or (c == ";" and sh == "cmd"):
            end_word()
            i += 1
        elif c == "#" and word is None and sh != "cmd":
            end = text.find("\n", i)
            i = n if end < 0 else end
        elif c == until:
            end_word()  # it may be the esac
            if not pattern or c != ")":
                return out, i + 1
            out.append(("op", ")"))
            pattern = False
            i += 1
        elif c == "<" and sh == "ps" and text.startswith("<#", i):
            i = text.find("#>", i) + 2
            if i < 2:
                raise Unreadable
        elif c in "<>" or (c == "&" and sh == "sh" and text.startswith("&>", i)):
            if word is not None and len(word) == 1 and word[0][0] == "lit" and re.fullmatch(r"\d+|\*", word[0][1]):
                word = None  # the 2 of 2>file
            here = _HEREDOC.match(text, i) if sh == "sh" and not text.startswith("<<<", i) else None
            if sh == "sh" and text[i:i + 2] in ("<(", ">("):
                tokens, i = lex(text, sh, i + 2, ")", depth + 1)
                add(("sub", tokens))
                continue
            end_word()
            if here:
                parts = []
                closing = next(g for g in (here.group(2), here.group(3), here.group(5)) if g is not None)
                docs.append((closing, here.group(1), here.group(5) is None or bool(here.group(4)), parts, depth + 1))
                out.append(("doc", parts))
                i = here.end()
            elif sh == "sh" and text.startswith("<<<", i):
                out.append(("op", "<<<"))
                i += 3
            else:
                i = re.compile(r"&?[<>]+[&|]?").match(text, i).end()
                target = True
        elif c in ";&|":
            before = out[-1] if out and word is None else None
            start = word is None and (before is None or before[0] == "op" or before == ("word", [("lit", "=")]))
            if c == "&" and sh == "ps" and start and not text.startswith("&&", i):
                i += 1
                out.append(("word", [("lit", "&")]))  # the call operator
                continue
            end_word()
            target = False
            op = next(op for op in (";;&", ";;", ";&", "&&", "||", "|&", ";", "&", "|") if text.startswith(op, i))
            i += len(op)
            out.append(("op", {";;&": ";;", ";&": ";;", "|&": "|"}.get(op, op)))
            pattern = pattern or (cases > 0 and op in (";;&", ";;", ";&"))
        elif c == "(":
            if sh == "ps" or (word is not None and word[-1][0] == "lit" and word[-1][1].endswith("=")):
                tokens, i = lex(text, sh, i + 1, ")", depth + 1)
                add(("sub", tokens) if sh == "ps" else ("unknown",))  # F=(a b) is a list
                of = _PROPERTY.match(text, i) if sh == "ps" else None
                if of:
                    i = of.end()
                    if of.group().lower() not in (".path", ".fullname", ".providerpath"):
                        add(("unknown",))
                continue
            end_word()
            empty = re.compile(r"\(\s*\)").match(text, i) if sh == "sh" else None
            if empty and out and out[-1][0] == "word":
                out.append(("op", "()"))
                i = empty.end()
            else:
                tokens, i = lex(text, sh, i + 1, ")", depth + 1)
                out.append(("group", tokens))
                pattern = False  # `(x)` as a pattern
        elif c == ")":
            if sh == "ps":
                raise Unreadable
            end_word()
            out.append(("op", ")"))
            pattern = False
            i += 1
        elif sh == "ps" and c == "{":
            table = word is not None and word[-1] == ("lit", "@")
            if not table:
                end_word()
            tokens, i = lex(text, sh, i + 1, "}", depth + 1)
            if table:
                add(("table", tokens))
            else:
                out.append(("block", tokens))
        elif sh == "ps" and c == "}":
            raise Unreadable
        elif sh == "ps" and c == "@" and word is None and _HERE_STRING.match(text, i):
            opened = _HERE_STRING.match(text, i)
            end = re.compile(r"\r?\n" + opened.group(1) + "@").search(text, opened.end() - 1)
            if not end:
                raise Unreadable
            body = text[opened.end():max(end.start(), opened.end())]
            for part in [("str", body)] if opened.group(1) == "'" else _quoted(body, 0, sh, depth, "")[0]:
                add(part)
            i = end.end()
        elif c == "'" and sh != "cmd":
            body, i = [], i + 1
            while True:
                end = text.find("'", i)
                if end < 0:
                    raise Unreadable
                body.append(text[i:end])
                i = end + 1
                if sh != "ps" or text[i:i + 1] != "'":
                    break
                body.append("'")
                i += 1
            add(("str", "".join(body)))
        elif c == '"' and sh == "cmd":
            end = text.find('"', i + 1)
            end = n if end < 0 else end
            for part in _percent(text[i + 1:end], "str"):
                add(part)
            i = end + 1
        elif c == '"':
            parts, i = _quoted(text, i + 1, sh, depth, '"')
            for part in parts:
                add(part)
        elif c == "$" and sh != "cmd":
            ansi = re.compile(r"\$'((?:[^'\\]|\\.)*)'").match(text, i) if sh == "sh" else None
            if ansi:
                add(("unknown",) if "\\" in ansi.group(1) else ("str", ansi.group(1)))
                i = ansi.end()
            else:
                part, i = _value(text, i, sh, depth, False)
                add(part)
        elif c == "`" and sh == "sh":
            part, i = _backticks(text, i, depth)
            add(part)
        elif c == {"sh": "\\", "ps": "`", "cmd": "^"}[sh]:
            follow = text[i + 1:i + 2]
            if follow == "\r":
                follow = text[i + 1:i + 3]
            i += 1 + len(follow)
            if follow not in ("\n", "\r\n"):
                add(("str" if sh == "sh" else "lit", follow))
        else:
            found = plain.match(text, i)
            for part in _percent(found.group(), "lit") if sh == "cmd" else [("lit", found.group())]:
                add(part)
            i = found.end()
    if until:
        raise Unreadable
    end_word()
    return out, i


def _percent(text: str, kind: str) -> list:
    """cmd: the text with its %NAME% read as variables."""
    pieces = re.split(r"%(\w+)%", text)
    return [("var", "env:", piece) if k % 2 else (kind, piece) for k, piece in enumerate(pieces)]


# ---- what the command does ---------------------------------------------------

class _State:
    """Folder, variables and functions of one shell. The body of f is kept as the variable `f()`, a block in $f as `$f()`."""

    def __init__(self, folder, env, names=None, back=None, stack=(), over=False):
        self.folder, self.env, self.names, self.back, self.stack = folder, env, names or {}, back, tuple(stack)
        self.over = over  # exit or throw ended it: nothing after this runs

    def copy(self):
        return _State(self.folder, dict(self.env), dict(self.names), self.back, self.stack, self.over)

    def take(self, other):
        self.folder, self.env, self.names, self.back, self.stack, self.over = (
            other.folder, dict(other.env), dict(other.names), other.back, other.stack, other.over)

    def either(self, other):
        """Either of the two happened: only what both agree on is known. One that ended has no say in what follows."""
        _tick()
        if other.over:
            return
        if self.over:
            self.take(other)
            return
        self.folder = self.folder if self.folder == other.folder else None
        self.back = self.back if self.back == other.back else None
        self.stack = self.stack if self.stack == other.stack else (None,)
        for mine, theirs in ((self.names, other.names), (self.env, other.env)):
            for name in set(mine) | set(theirs):
                if mine.get(name) != theirs.get(name):
                    mine[name] = UNKNOWN


class _Ways:
    """The ways out of an open block or function: the state at its throws, exits and returns, None without any."""

    def __init__(self, key="", base=0):
        self.thrown = self.left = self.returned = None
        self.early = False  # a return came by, so what follows may not run
        self.fails = False  # .. with something else than 0
        self.key, self.base = key, base  # the function, and how many try blocks were open around its call
        self.local, self.outer = {}, set()  # what `local` hides until it returns; what $script: sets for good
        self.names = None  # PowerShell: the variables around the call, which are back after it

    def back(self, state) -> dict:
        return {**self.names, **{name: state.names.get(name, UNKNOWN) for name in self.outer}}

    def add(self, way: str, state):
        self.early = self.early or way == "returned"
        here, seen = state.copy(), getattr(self, way)
        here.over = False
        if seen:
            seen.either(here)
        else:
            setattr(self, way, here)


class _Chain:
    """What the `&&` and `||` of the line so far leave open."""

    def __init__(self):
        self.doubt = None  # the state in which the rest of the chain did not run
        self.guards = 0  # how many questions the chain hangs on
        self.failed = None  # where the c of `a && cd b || c` starts
        self.start = None  # the state before `a && b`, for an & behind it


class _Frame:
    """An open if, loop, case or { }."""

    def __init__(self, kind, start, sure=False, drop=False):
        self.kind, self.start, self.sure, self.drop, self.ends = kind, start, sure, drop, []
        self.function, self.begin, self.perhaps, self.open = "", 0, False, False
        self.refused = None  # the state in which `if a && b` stopped at a
        self.other = None  # the state without it, for `a || if ...`
        self.held = None, 0, None

    def hold(self, chain):
        """`test && { a; b; }`: the chain outside goes on after the }, the lines inside have their own."""
        self.held = chain.doubt, chain.guards, chain.start
        chain.doubt, chain.guards, chain.start = None, 0, None

    def close(self, state, drop=False):
        if self.start is None:
            return
        if self.drop or drop:
            state.take(self.start)
            return
        for end in self.ends + ([] if self.sure else [self.start]):
            state.either(end)


def _env_name(name: str) -> str:
    return name.upper() if WINDOWS else name


def _program(word: str) -> str:
    """`"C:\\Program Files\\Git\\bin\\git.exe"` is git."""
    return re.sub(r"\.(?:exe|cmd|bat|ps1)$", "", re.split(r"[\\/]", word)[-1].lower().lstrip("@"))


def _bare(token) -> str:
    """The word when all of it is plain unquoted text, as keywords are."""
    return "".join(part[1] for part in token[1]) if token[0] == "word" and all(part[0] == "lit" for part in token[1]) else ""


def _lead(token) -> str:
    """The keyword a PowerShell word starts with: `if` of `if($x)`."""
    return token[1][0][1].lower() if token[0] == "word" and token[1][0][0] == "lit" and all(
        part[0] == "sub" for part in token[1][1:2]) else ""


def _deep(tokens: list):
    """Every word, those in groups, blocks, tables and $(..) too."""
    for token in tokens:
        if token[0] == "word":
            yield token
            for part in token[1]:
                if part[0] in ("sub", "table"):
                    yield from _deep(part[1])
        elif token[0] in ("group", "block"):
            yield from _deep(token[1])


def _variables(tokens: list) -> tuple:
    return tuple(part[2].lower() for token in _deep(tokens) for part in token[1] if part[0] == "var" and not part[1])


def _moves(tokens: list) -> bool:
    return any(_program(_bare(token)) in _MOVES or any(  # c="ssh host"; $c "$@"
        part[0] == "str" and _program(part[1].split(" ")[0]) in _ELSEWHERE for part in token[1]) for token in _deep(tokens))


def _joined(words: list) -> str:
    return words[0] if len(words) == 1 else " ".join('"' + word + '"' if re.search(r"\s", word) else word for word in words)


def _positional(args: list) -> list:
    """The arguments of a PowerShell command without the parameters every command takes."""
    left, k = [], 0
    while k < len(args):
        common = _PS_COMMON.fullmatch(args[k])
        if common:
            k += not common.group(1)  # `-ErrorAction Stop`, or -ErrorAction:Stop in one
        elif not re.fullmatch(r"(?i)-(?:verbose|vb|debug|db)", args[k]):
            left.append(re.sub(r"(?i)^-(?:Literal)?Path:", "", args[k]))
        k += 1
    return left


class _Walk:
    def __init__(self):
        self.acts = []  # (what, folder or None, in a branch that may not run), in the order written
        self.branch = 0  # how many such branches are open
        self.sure = self.asks = False  # the last command cannot have failed; it was a question
        self.tries, self.calls = [], []  # the open blocks a throw or exit leaves, and the functions
        self.dry = 0  # inside a Bash function that is being defined
        self.hidden = False  # a function or block that changes the folder exists, so a call this cannot name may be one
        self.away = 0  # inside a block that runs on another machine

    # -- folders and values --
    def enter(self, folder, target: str, sh: str):
        """The folder after a change to target; None when that is unknown or not there."""
        if UNKNOWN in target:
            return None
        if not target:
            return None if sh == "ps" else folder  # cd "" goes home in PowerShell 7 and fails in 5.1
        if WINDOWS and sh == "sh" and target.startswith("/") and not target.startswith("//"):
            drive = re.fullmatch(r"/([A-Za-z])(/.*)?", target)  # Git Bash spells a drive as /z/folder
            if not drive:
                return None
            target = drive.group(1) + ":" + (drive.group(2) or "/")
        if WINDOWS and re.match(r"[A-Za-z]:(?![\\/])", target):
            return None  # hangs on the last folder used on that drive; C:\x without quotes is C:x to Bash
        try:
            path = Path(target) if sh == "sh" else Path(target).expanduser()
            if not path.is_absolute():
                if folder is None:
                    return None
                path = folder / path
            path = Path(os.path.normpath(path))
            return path if path.is_dir() else None
        except (OSError, ValueError, RuntimeError):
            return None

    def value(self, scope: str, name: str, state, sh: str) -> str:
        low = name.lower()
        if sh != "cmd" and not scope:
            if low == "pwd":
                return UNKNOWN if state.folder is None else str(state.folder)
            if low == "oldpwd" and sh == "sh":  # the one in the environment is of another shell
                return UNKNOWN if state.back is None else str(state.back)
            known = state.names.get(low if sh == "ps" else name)
            if known is not None:
                return known
            if low == "home":
                return os.path.expanduser("~")
            if sh == "ps":
                return UNKNOWN
        return state.env.get(_env_name(name), UNKNOWN)

    def text(self, parts: list, state, sh: str, depth: int) -> str:
        out, grown = [], 0
        if sh == "sh" and parts and parts[0][0] == "lit" and "~" in parts[0][1]:  # quoted, it stays a ~
            home = _TILDE.match(parts[0][1])
            if home and (home.end() < len(parts[0][1]) or len(parts) == 1):
                parts = [("lit", home.group(1) + os.path.expanduser("~") + parts[0][1][home.end():])] + parts[1:]
        for part in parts:
            if part[0] in ("lit", "str"):
                out.append(part[1])
                continue
            if part[0] == "var":
                got = self.value(part[1], part[2], state, sh)
                if part[3:] and self.calls and self.calls[0].names is not None:  # $script:x beside a local $x
                    got = self.calls[0].back(state).get(part[2].lower(), UNKNOWN)
            elif part[0] == "sub":
                apart = state if sh == "ps" else state.copy()
                got = self.run(part[1], apart, sh, depth + 1)
                self.asks = self.asks or (apart.folder is None and state.folder is not None)
            else:
                got = UNKNOWN
                if part[1:] == ("()",):
                    state.folder = None if self.hidden else state.folder
                elif part[0] == "unknown" and part[1:]:  # ${REPO:=x} sets it when it is empty
                    got = self.value("", part[1], state, sh) or UNKNOWN
                    self.keep(state, sh, part[1], got)
                if part[0] == "table" and any(_bare(token).lower() in _CD for token in _deep(part[1])):
                    self.hidden = True
            grown += len(got)
            out.append(got if grown <= 16 * MAX_VALUE else UNKNOWN)
        return "".join(out)

    def keep(self, state, sh: str, name: str, value: str, env: bool = False) -> None:
        value = value if len(value) <= MAX_VALUE else UNKNOWN
        if not env:
            state.names[name.lower() if sh == "ps" else name] = value
        if env or (sh == "sh" and _env_name(name) in state.env):
            state.env[_env_name(name)] = value

    # -- running --
    def script(self, text: str, state, sh: str, depth: int) -> str:
        if depth > MAX_DEPTH:
            raise Unreadable
        return self.run(lex(text, sh, 0, "", depth)[0], state, sh, depth)

    def run(self, tokens: list, state, sh: str, depth: int) -> str:
        """Follow the commands; the text they print when that is known, else UNKNOWN."""
        if depth > MAX_DEPTH:
            raise Unreadable
        printed, frames, fed, past = [], [], [], 0
        before, items, defined, chain, branch = "", [], "", _Chain(), self.branch
        jobs = sh == "sh" and ("op", "&") in tokens
        for at, token in enumerate(tokens + [("op", "\n")]):
            _tick()
            if at < past:
                continue
            if token[0] != "op" or token[1] == "<<<":
                items.append(token)
                continue
            op = token[1]
            if op == "\n" and sh == "ps" and items and items[-1][0] == "block":
                k = at + 1
                while k < len(tokens) and tokens[k] == ("op", "\n"):
                    k += 1
                if k < len(tokens) and _bare(tokens[k]).lower() in ("else", "elseif", "catch", "finally"):
                    continue
            if op == "\n" and not items and before in ("&&", "||", "|"):
                continue  # the line goes on after an operator
            if chain.failed is not None and (op in ("()", ")") or (items and sh == "sh" and _bare(items[0]) in _BRANCHES)):
                state.either(chain.failed)
                chain.failed = None
            if op == "()":
                if len(items) > 1:
                    self.keywords(items[:-1], frames, state, before, "", defined, chain, tokens, at - 1)  # `{ f() {`
                    before = ""
                defined = _bare(items[-1]) if items else ""
                items, defined = [], "" if "=" in defined else defined  # not arr=()
                continue
            if op == ")":  # a case pattern
                case = next((k for k, item in enumerate(items) if _bare(item) == "case"), None)
                if case is not None:
                    self.keywords(items[:case], frames, state, before, "", defined, chain, tokens, at - len(items) + case)  # `then case x in`
                    defined = ""
                    frames.append(_Frame("case", state.copy(), drop=before == "|"))
                    frames[-1].hold(chain)
                    self.branch += 1
                    if before == "||":
                        self.alternative(frames[-1], state)
                    before = ""
                items = []
                continue
            if items and sh == "cmd" and _bare(items[0]).lower().lstrip("@") in ("if", "for"):  # the rest of the line is its body
                past = next((k for k in range(at, len(tokens)) if tokens[k] == ("op", "\n")), len(tokens))
                refused = state.copy() if before == "||" else None
                (self.choice if _bare(items[0]).lower().endswith("if") else self.each)(
                    items[1:] + tokens[at:past], state.copy() if before == "|" else state, depth)
                if refused:
                    state.either(refused)
                before, items = "", []
                if at < past:
                    continue
            piped = sh != "ps" and "|" in (before, op)
            ran = bool(items)
            if items and sh == "sh":
                opened = len(frames)
                items, defined = self.keywords(items, frames, state, before, op, defined, chain, tokens, at)
                if defined and items:  # f() ( .. ), or a body this does not read
                    if not self.dry:
                        self.hidden = self.hidden or _moves(items)
                        state.names[defined + "()"] = (items[:1], ()) if items[0][0] == "group" and before != "||" else UNKNOWN
                    items, defined = [], ""
                if len(frames) > opened:  # `| while read F; do`: the loop as a whole is the subshell
                    piped = op == "|"
                    before, chain.failed = "", None
            if op in ("&&", "||") and jobs and chain.start is None:
                chain.start = state.copy()
            if items:
                was_sure = self.sure and chain.failed is None
                apart = (chain.failed or state).copy() if piped or before == "||" or (op == "&" and sh == "sh") else state
                self.branch += before == "||"
                got, fed = self.command(items, apart, sh, depth, fed if before == "|" else [])
                self.branch -= before == "||"
                if got:
                    printed.append(got)
                if before == "||" and not was_sure:
                    state.either(apart if not piped else chain.failed or state)
                chain.failed = None
            if ran and op == "&&":
                if self.asks:
                    self.branch += 1
                    chain.guards += 1
                if not self.sure:  # what follows may not run
                    if chain.doubt is None:
                        chain.doubt = state.copy()
                    else:
                        chain.doubt.either(state)
            if op in (";", "\n", "&", ";;", "||") and chain.doubt is not None:  # `a && cd b || c`: c may run without the cd
                if op == "||":
                    chain.failed = state.copy()
                    chain.failed.either(chain.doubt)
                elif frames and any(_bare(t) in ("then", "do") for t in tokens[at + 1:at + 2]):  # `if a && cd b; then`: both ran
                    frames[-1].refused = chain.doubt
                else:
                    state.either(chain.doubt)
                chain.doubt = None
            if op in (";", "\n", "&", ";;"):
                self.branch, chain.guards = self.branch - chain.guards, 0
                if op == "&" and chain.start is not None:  # `cd a && b &`: all of it runs beside this shell
                    state.take(chain.start)
                chain.start = None
            if op == ";;" and frames and frames[-1].kind == "case":
                frames[-1].ends.append(state.copy())
                state.take(frames[-1].start)
            before, items = op, []
        if chain.failed is not None:
            state.either(chain.failed)
        self.branch = branch
        return printed[0] if len(printed) == 1 else UNKNOWN if printed else ""

    def choice(self, tokens: list, state, depth: int) -> None:
        """cmd's if: tokens is all that follows it on the line. Which of the two ways it goes is not known."""
        words = ["".join(part[1] if part[0] == "lit" else "x" for part in token[1]).lower() if token[0] == "word" else ""
                 for token in tokens[:6]]  # x: in quotes or a variable, there also when it is empty
        k = 0
        while words[k:k + 1] in (["/i"], ["not"]):
            k += 1
        first, second = (words[k:] + ["", ""])[:2]
        if first in ("exist", "defined", "errorlevel", "cmdextversion"):
            k += 2
        elif "==" in first:
            k += 1 + first.endswith("==")
        elif second.startswith("=="):
            k += 2 + (second == "==")
        else:  # a equ b
            k += 3
        rest = tokens[k:]
        cut = 1 if rest[1:] and rest[0][0] == "group" and _bare(rest[1]).lower() == "else" else len(rest)
        ways = state, state.copy()
        self.branch += 1
        for way, body in zip(ways, (rest[:cut], rest[cut + 1:])):
            self.run(body, way, "cmd", depth + 1)
        self.branch -= 1
        state.either(ways[1])

    def each(self, tokens: list, state, depth: int) -> None:
        """cmd's for .. do: what follows on the line runs any number of times, or never."""
        at = next((k for k, token in enumerate(tokens) if _bare(token).lower() == "do"), len(tokens))
        way = state.copy()
        if _moves(tokens[at + 1:]):
            way.folder = None  # where the round before it left off
        self.branch += 1
        self.run(tokens[at + 1:], way, "cmd", depth + 1)
        self.branch -= 1
        state.either(way)

    def keywords(self, items: list, frames: list, state, before: str, after: str, defined: str, chain, tokens: list,
                 end: int) -> tuple:
        """Take the reserved words off the front of a sh command, whose last word is tokens[end - 1], and open or
        close what they stand for."""
        while items:
            word = _bare(items[0])
            top = frames[-1] if frames else None
            if items[0][0] == "group" and top and top.kind == "case" and len(items) > 1:
                items = items[1:]  # the pattern of `(x) cd ...`
                continue
            if word in ("if", "while", "until"):
                frames.append(_Frame(word, None, drop=before == "|"))
                frames[-1].hold(chain)
                if before == "|":
                    frames[-1].start = state.copy()
                if before == "||":
                    self.alternative(frames[-1], state)
            elif word in ("for", "select", "case"):
                frames.append(_Frame(word, state.copy(), drop=before == "|"))
                frames[-1].hold(chain)
                self.branch += 1
                if before == "||":
                    self.alternative(frames[-1], state)
                if word == "case":
                    items = next((items[k:] for k, item in enumerate(items) if item[0] == "group"), [])
                    continue
                if len(items) > 1 and _bare(items[1]):
                    self.keep(state, "sh", _bare(items[1]), UNKNOWN)
                return [], ""
            elif word == "{":
                frames.append(_Frame(word, state.copy(), sure=not defined and before != "||",
                                     drop=before == "|" or (before == "||" and self.sure and chain.failed is None)))
                frames[-1].hold(chain)
                if chain.failed is not None:
                    state.take(chain.failed)
                self.branch += not frames[-1].sure
                if defined:  # a function runs where it is called
                    frames[-1].function, frames[-1].begin, defined = defined, end - len(items) + 1, ""
                    frames[-1].perhaps = before == "||"
                    self.dry += 1
            elif word in ("then", "do"):
                if top and top.kind in ("if", "while", "until"):
                    self.branch += not top.open
                    top.open = True
                    if not top.drop:
                        top.start = state.copy()
                        if top.refused:
                            top.start.either(top.refused)
                            top.refused = None
            elif word in ("else", "elif"):
                if top and top.start is not None:
                    top.ends.append(state.copy())
                    top.sure = word == "else"
                    state.take(top.start)
            elif word in ("fi", "done", "esac", "}"):
                if top:
                    self.branch -= top.open or not (top.sure or top.kind in ("if", "while", "until"))
                    frames.pop().close(state, drop=after in ("|", "&") or bool(top.function))
                    chain.doubt, chain.guards, chain.start = top.held
                    if after in ("&&", "||") and chain.start is None:
                        chain.start = top.start
                    if top.other:
                        self.branch -= 1
                        state.either(top.other)
                    self.sure = False
                    if top.function:
                        self.dry -= 1
                        if not self.dry:
                            body = tokens[top.begin:end - len(items)]
                            self.hidden = self.hidden or _moves(body)
                            state.names[top.function + "()"] = UNKNOWN if top.perhaps else (body, ())
            elif word == "function":
                items, defined = items[1:], _bare(items[1]) if len(items) > 1 else ""
            elif word not in ("!", "time", "coproc"):
                break
            items = items[1:]
        return items, defined

    def alternative(self, frame, state) -> None:
        """`a || if ...`: whether it runs hangs on `a`."""
        frame.other = state.copy()
        self.branch += 1

    def command(self, items: list, state, sh: str, depth: int, fed: list) -> tuple:
        """One command. Gives what it prints, and the text it hands to the next one in a pipe."""
        self.sure = self.asks = False
        if self.dry or state.over:
            return "", []
        if sh == "ps":
            at = next((k for k, item in enumerate(items) if _lead(item)[:1] != "["), 0)  # after [CmdletBinding()]
            if items[at:] and _lead(items[at]) == "param":  # param($d) cd $d
                parts = [part for item in items[at:at + 2] for part in item[1]] if len(items[at][1]) == 1 else items[at][1]
                state.names.update(dict.fromkeys(_variables([("word", parts[1:2])]), UNKNOWN))
                items = [("word", parts[2:])] * bool(parts[2:]) + items[at + 1 + (len(items[at][1]) == 1):]
        given = []
        if ("op", "<<<") in items:
            kept, k = [], 0
            while k < len(items):
                if items[k] != ("op", "<<<"):
                    kept.append(items[k])
                elif k + 1 < len(items):
                    k += 1
                    given += [self.text(items[k][1], state, sh, depth)] if items[k][0] == "word" else []
                k += 1
            items = kept
        given += [self.text(item[1], state, "sh", depth) for item in items if item[0] == "doc"]
        items = [item for item in items if item[0] != "doc"]
        if any(item[0] == "block" for item in items):
            self.blocks(items, state, depth)
            return UNKNOWN, []
        said = ""
        for item in items:
            if item[0] == "group":
                apart = state if sh == "cmd" else state.copy()
                said = self.run(item[1], apart, sh, depth + 1)
                # Its last command does not speak for `(a && b)`; one that ends in no known folder may have failed.
                self.sure, self.asks = False, (apart.over and not state.over) or (apart.folder is None and state.folder is not None)
        items = [item for item in items if item[0] == "word"]
        if not items:
            return said, given or ([said] if said else fed)
        call = sh == "ps" and len(items) > 1 and _bare(items[0]) in ("&", ".")
        if call and items[1][1][0][0] == "var":
            key = "$" + items[1][1][0][2].lower() + "()"
            if key in state.names and len(items[1][1]) == 1:
                self.call(key, state, sh, depth, _bare(items[0]) == "&")
                return UNKNOWN, []
        if call and _bare(items[0]) == "." and _bare(items[1]).lower() + "()" in state.names:
            self.call(_bare(items[1]).lower() + "()", state, sh, depth, own=False)
            return UNKNOWN, []
        if call and (_bare(items[0]) == "&" or items[1][1][0][0] in ("var", "unknown")):
            items = items[1:]
        elif sh == "ps":
            done = self.assign(items, state, depth)
            if done:
                self.sure = True
                return "", []
            if self.hidden and items[0][1][0][0] == "unknown" and any(part[0] == "sub" for part in items[0][1]):
                state.folder = None  # $go.Invoke()
            if len(items) == 1 and items[0][1][0][0] != "lit":  # an expression: 'text' | iex
                got = self.text(items[0][1], state, sh, depth)
                return got, [got]
        words = [self.text(item[1], state, sh, depth) for item in items]
        for item in items[1:] if sh == "ps" and _program(words[0]) in _RUNS else ():  # 1 | ForEach-Object $go
            key = "$" + item[1][0][2].lower() + "()" if len(item[1]) == 1 and item[1][0][0] == "var" else ""
            if key in state.names:
                skipped = state.copy()
                if any(_REMOTE.match(word) for word in words):
                    state.folder = None
                self.branch += 1
                self.call(key, state, sh, depth)
                self.branch -= 1
                state.either(skipped)
                return UNKNOWN, []
        ahead, asked = {}, False
        if sh == "sh":
            front = 0
            for item in items:
                if item[1][0][0] != "lit" or not _ASSIGN.match(item[1][0][1]):
                    break
                name, more, value = _ASSIGN.fullmatch(words[front]).groups()
                asked = asked or any(part[0] == "sub" for part in item[1])
                ahead[name] = UNKNOWN if more or "[" in item[1][0][1].split("=")[0] else value
                front += 1
            items, words = items[front:], words[front:]
        if not words:
            for name, value in ahead.items():
                self.keep(state, sh, name, value)
            self.sure, self.asks = not asked, asked and self.asks  # x=$(..) fails with what it runs
            return "", []
        kept, names = state.env, {}
        if ahead:  # F=B make: for that one command
            state.env = {**kept, **{_env_name(name): value for name, value in ahead.items()}}
            if words[0] + "()" in state.names:  # a function sees it as its own variable
                names = {name: state.names.get(name) for name in ahead}
                state.names.update(ahead)
        called = sh == "cmd" and len(words) > 1 and words[0].lower().lstrip("@") == "call"
        if called:
            words = words[1:]
        if sh == "cmd" and (glued := re.fullmatch(r"(?i)@?(cd|chdir)([.\\/].*)", words[0])):  # cd.. or cd\src
            words = [*glued.groups(), *words[1:]]
        batch = sh == "cmd" and re.search(  # a file without its extension may be one
            r"(?i)\.(?:bat|cmd)$|^:\w" + (r"|^(?!.*\.(?:exe|com|py|ps1)$)" if called else r"|^\.{1,2}\\(?:.*\\)?[^\\.]+$"), words[0]) and not (
                _program(words[0]) in _BATCH_QUIET or words[0].lower().lstrip("@") in _NO_BATCH and not (  # `call set` starts a set.bat that is there
                    called and state.folder and any((state.folder / (words[0] + end)).is_file() for end in (".bat", ".cmd"))))
        got = self.program(words, state, sh, depth, given or fed)
        if batch:  # it runs in this shell, and its cd stays
            state.folder = None
        if ahead:
            state.env = kept
            for name, value in names.items():
                state.names.pop(name, None)
                if value is not None:
                    state.names[name] = value
        says = [_joined(words[1:])] if len(words) > 1 and _program(words[0]) in ("echo", "printf", "write-output") else []
        return got, given or says or fed

    def blocks(self, items: list, state, depth: int) -> None:
        """PowerShell: if (..) {..} else {..}, foreach, try, functions, & {..}."""
        first = _lead(items[0])
        if first in ("function", "filter") and items[1][0] == "word":
            k = next(k for k, item in enumerate(items) if item[0] == "block")
            name = re.sub(r"^(?:global|script|local|private):", "", _lead(items[1]))
            state.names[name + "()"] = (items[k][1], _variables(items[1:k]))
            self.hidden = self.hidden or _moves(items[k][1])
            if re.match(r"(?:global|script):", _lead(items[1])):
                self.reach(name + "()")
            self.sure = True
            if items[k + 1:]:
                self.command(items[k + 1:], state, "ps", depth, [])
            return
        frame, last, tried, thrown, leaves, rest = None, "", None, None, [], []
        call, earlier = self.calls[-1] if self.calls else None, None
        closing = first == "try" and any(_bare(item).lower() == "finally" for item in items)
        whole = first in ("if", "for", "while", "switch", "try", "do", "trap") or (
            first == "foreach" and [part[0] for item in items[:2] if item[0] == "word" for part in item[1]][1:2] == ["sub"])
        goes_on = ("else", "elseif", "catch", "finally") + ("while", "until") * (first == "do")
        names, kept = [_program(_bare(item)) for item in items if item[0] == "word"], False
        steps = any(name in ("begin", "process", "end", "foreach-object", "%") for name in names)  # one after the other
        given = [part for item in items[:3] if item[0] == "word" for part in item[1]]
        given = given[bool(given) and given[0][0] == "lit" and given[0][1].startswith("["):][:2]  # [string]$x = if ..
        given = given[0] if len(given) == 2 and given[0][0] == "var" and given[1][0] == "lit" and re.match(r"\+?=", given[1][1]) else None
        if first + "()" in state.names:  # With-Location 'A' { git push }: where and whether the block runs is up to the function
            body = state.names[first + "()"]
            for item in items:
                if item[0] == "word":
                    self.text(item[1], state, "ps", depth)
                    continue
                apart = state.copy()
                if body == UNKNOWN or _moves(body[0]) or self.hidden:
                    apart.folder = None
                self.hidden = self.hidden or _moves(item[1])
                self.branch += 1
                self.guarded(item[1], apart, depth)
                self.branch -= 1
            self.call(first + "()", state, "ps", depth)
            self.sure = self.asks = False
            return
        job = any(name in _JOBS for name in names)
        away = any(name in ("invoke-command", "icm") for name in names) and any(_REMOTE.match(name) for name in names)
        for k, item in enumerate(items):
            if whole and last == "}" and _lead(item) not in goes_on:
                rest = items[k:]  # `if (..) {..} cd A`: the next command, no `;` needed
                break
            if item[0] == "word":
                word = _bare(item).lower()
                last = last if last == "catch" and word.startswith("[") else word  # catch [IO.IOException] {
                self.text(item[1], state, "ps", depth)
            elif item[0] == "block":
                maybe = last not in (".", "&", "try", "finally", "do", "begin", "end", "-begin", "-end") and item is not items[0]
                self.branch += maybe
                if job or away:
                    apart = state.copy()
                    apart.folder = None
                    self.away += away
                    self.guarded(item[1], apart, depth)
                    self.away -= away
                elif names[:1] in (["pwsh"], ["powershell"]):
                    moved = any(re.match(r"-(?:wd|wo)", name) for name in names)
                    self.apart(lambda child: self.run(item[1], child, "ps", depth + 1), _State(None if moved else state.folder, dict(state.env)))
                elif last.endswith("=") or (kept and last == ","):
                    kept = True
                    self.hidden = self.hidden or _moves(item[1])
                    if items[0][0] == "word" and items[0][1][0][0] == "var":
                        key = "$" + items[0][1][0][2].lower() + "()"
                        self.keep(state, "ps", items[0][1][0][2], UNKNOWN)
                        state.names[key] = (item[1], ()) if len(items) == k + 1 else UNKNOWN
                        if items[0][1][0][3:]:
                            self.reach(items[0][1][0][2].lower(), key)
                elif last in ("catch", "trap"):
                    apart = (tried or state).copy()
                    if thrown:
                        apart.either(thrown)
                    apart.over = False  # a throw in the try leads here
                    ways = self.guarded(item[1], apart, depth)
                    leaves += [ways.thrown, ways.left]
                    self.throws(ways.thrown)
                    state.either(apart)
                elif last == "try":
                    if call and closing:
                        earlier, call.returned = call.returned, None
                    ways = self.guarded(item[1], state, depth)
                    tried, thrown, leaves = state.copy(), ways.thrown, [ways.left]
                    if not any(_bare(other).lower() == "catch" for other in items):
                        leaves.append(thrown)
                        self.throws(thrown)
                elif last == "finally":  # it runs on every way out, and what comes after it only on the normal one
                    normal = state.copy()
                    for way in leaves:
                        if way:
                            state.either(way)
                    state.over = False
                    self.run(item[1], state, "ps", depth + 1)
                    if thrown in leaves and thrown or normal.over and self.branch:
                        self.acts.append(("exit", None, True))
                    acts = len(self.acts)
                    if normal.over:
                        state.over = True
                    else:
                        self.run(item[1], normal, "ps", depth + 1)
                        state.take(normal)
                    if call and closing:  # a return in the try or catch goes through it too
                        gone, call.returned = call.returned, None
                        if gone:
                            self.run(item[1], gone, "ps", depth + 1)
                        for way in (gone, earlier):
                            if way and not way.over:
                                call.add("returned", way)
                    del self.acts[acts:]
                elif last in (".", "&"):
                    self.inline(item[1], state, "ps", depth, own=last == "&")
                elif last == "do" or item is items[0]:
                    self.run(item[1], state, "ps", depth + 1)
                elif steps:
                    skipped = state.copy()
                    self.run(item[1], state, "ps", depth + 1)
                    if maybe:
                        state.either(skipped)
                else:
                    if frame is None:
                        frame = _Frame("if", state.copy())
                    else:
                        frame.ends.append(state.copy())
                        state.take(frame.start)
                    self.run(item[1], state, "ps", depth + 1)
                    frame.sure = last == "else"
                self.branch -= maybe
                last = "}"
        if frame:
            frame.close(state)
        if given and not kept:  # $x = if (..) { 'a' } else { 'b' }
            state.names.pop("$" + given[2].lower() + "()", None)
            self.keep(state, "ps", given[2], UNKNOWN, bool(given[1]))
            if given[3:]:
                self.reach(given[2].lower())
        self.sure = False
        if rest:
            self.command(rest, state, "ps", depth, [])

    def call(self, key: str, state, sh: str, depth: int, own: bool = True) -> str:
        """Run a function, or a block kept in a variable, where it is called."""
        body = state.names[key]
        if body == UNKNOWN or any(way.key == key for way in self.calls):
            state.folder = None
            return UNKNOWN
        return self.inline(body[0], state, sh, depth, key, body[1], own)

    def inline(self, tokens: list, state, sh: str, depth: int, key: str = "", unknown: tuple = (), own: bool = True) -> str:
        """Run a body here. Its arguments are unknown; PowerShell gives it variables of its own."""
        ways = _Ways(key, len(self.tries))
        ways.names = dict(state.names) if sh == "ps" and own else None
        state.names.update(dict.fromkeys(unknown, UNKNOWN))
        self.calls.append(ways)
        try:
            got = self.run(tokens, state, sh, depth + 1)
        finally:
            self.calls.pop()
        if ways.returned:
            state.either(ways.returned)
            got = UNKNOWN
        if ways.names is not None:
            state.names = ways.back(state)
        for name, (value, env) in ways.local.items():
            state.names.pop(name, None)
            if value is not None:
                state.names[name] = value
            if env is not None:
                state.env = {**state.env, _env_name(name): env}
        self.sure, self.asks = False, ways.fails
        return got

    def apart(self, run, child) -> None:
        """Run something in a shell of its own: no exit or throw in it leaves a block out here."""
        kept, self.tries, self.calls = (self.tries, self.calls), [], []
        try:
            run(child)
        finally:
            self.tries, self.calls = kept

    def guarded(self, tokens: list, state, depth: int):
        """Run a PowerShell block; the ways out of it."""
        self.tries.append(_Ways())
        try:
            self.run(tokens, state, "ps", depth + 1)
        finally:
            ways = self.tries.pop()
        return ways

    def unsure(self) -> bool:
        """What stands here may not run: it is in a branch, or behind a throw or return that may come first."""
        return self.branch > 0 or any(way.thrown or way.early for way in self.tries + self.calls)

    def reach(self, *names) -> None:
        """What is set here stays when the functions around it return."""
        for way in self.calls:
            way.outer.update(names)

    def forget(self, state) -> None:
        """A variable was set and the command does not show which."""
        for name in [name for name in state.names if not name.endswith("()")]:
            state.names[name] = UNKNOWN

    def seen(self, state, at: int):
        """The state as the try block number `at` finds it: the functions called in it are over."""
        call = next((way for way in self.calls if way.base > at and way.names is not None), None)
        if call:
            state = state.copy()
            state.names = call.back(state)
        return state

    def throws(self, state) -> None:
        """What stands here may lead to the catch of the try around it."""
        if self.tries and state and not state.over:
            self.tries[-1].add("thrown", self.seen(state, len(self.tries) - 1))

    def assign(self, items: list, state, depth: int) -> bool:
        """PowerShell `$x = ...`, `[string]$x = ...`, `foreach ($x in ...)`."""
        if re.fullmatch(r"\[[\w.\[\]]+\]", _bare(items[0])) and len(items) > 1:
            items = items[1:]
        parts = items[0][1]
        if len(parts) > 1 and parts[0][0] == "lit" and re.fullmatch(r"\[[\w.\[\]]+\]", parts[0][1]):
            parts = parts[1:]
        if parts[0][0] != "var":
            return False
        scope, name = parts[0][1:3]
        state.names.pop("$" + name.lower() + "()", None)
        if parts[0][3:]:
            self.reach(name.lower())
        rest = [("word", parts[1:])] * bool(parts[1:]) + items[1:]
        first = rest[0][1][0] if rest else ("", "")
        if first[0] != "lit":
            return False
        if first[1].lower() == "in" and len(rest) > 1:
            self.keep(state, "ps", name, UNKNOWN, bool(scope))
            return True
        sign = re.match(r"(\+|-|\*|/|%|\?\?)?=", first[1])
        if not sign:
            if first[1].startswith(","):  # $a, $b = ...
                for item in items:
                    for part in item[1]:
                        if part[0] == "var":
                            self.keep(state, "ps", part[2], UNKNOWN, bool(part[1]))
                return True
            return False
        left = [part for part in [("lit", first[1][sign.end():])] + rest[0][1][1:] if part != ("lit", "")]
        value = [("word", left)] * bool(left) + rest[1:]
        got = UNKNOWN
        if value and value[0][1][0][0] == "lit":  # a command, or a number
            got = self.command(value, state, "ps", depth, [])[0]
        elif value:
            texts = [self.text(item[1], state, "ps", depth) for item in value]
            got = texts[0] if len(texts) == 1 else UNKNOWN
        self.keep(state, "ps", name, UNKNOWN if sign.group(1) else got, bool(scope))
        return True

    def program(self, words: list, state, sh: str, depth: int, fed: list) -> str:
        name = _program(words[0])
        key = (words[0].lower() if sh == "ps" else words[0]) + "()"
        while name in ("command", "builtin") and len(words) > 1 and not words[1].startswith("-"):
            words = words[1:]
            name, key = _program(words[0]), ""
        if key in state.names:
            before, body = state.copy(), state.names[key]
            if body == UNKNOWN or _moves(body[0]) or any(  # in_dir A git push
                    _bare(token) + "()" in state.names and self.hidden for token in _deep(body[0])):
                before.folder = None
            got = self.call(key, state, sh, depth)
            if len(words) > 1:  # `retry 3 git push`, `retry publish`: it runs them, or not
                other = next((word for word in words[1:] if word + "()" in before.names), "")
                self.branch += 1
                if other:
                    self.call(other + "()", before, sh, depth)
                    state.either(before)
                elif any(_program(word) in _CD or word in ("popd", "eval", "exit") for word in words[1:]):  # run cd X
                    state.folder = None
                else:
                    self.tools(words, "", before, sh, depth, fed)
                self.branch -= 1
                self.sure = self.asks = False
            return got
        if sh == "ps" and re.fullmatch(r"cd(?:\.\.|\\)", name):  # `cd..` is a command of its own there
            words, name = ["cd", name[2:]], "cd"
        self.sure, self.asks = name in _SURE or (name == "mkdir" and "-p" in words), name in _ASKS
        stop = sh == "ps" and state.names.get("erroractionpreference", "").lower() == "stop"
        if name == "write-error" and stop:
            name = "throw"
        if name == "exit" or (sh == "ps" and name in ("throw", "return")) or (name == "return" and self.calls):
            inner = self.calls[-1] if name == "return" and self.calls else None
            if not state.over:
                if name == "throw":
                    self.throws(state)
                else:
                    for at in range(inner.base if inner else 0, len(self.tries)):
                        self.tries[at].add("left", self.seen(state, at))
                if inner:
                    inner.fails = inner.fails or sh == "sh" and words[1:2] != ["0"]
                    inner.add("returned", state)
                elif self.unsure() and not (name == "throw" and self.tries):
                    self.acts.append(("exit", None, True))
            state.over = True
            return ""
        if self.hidden and (UNKNOWN in words[0] or name in ("invoke-command", "icm")):  # & $actions.release, "$@"
            state.folder = None
            return self.tools(words, name, state, sh, depth, fed) or UNKNOWN
        if sh == "ps" and name in ("set-alias", "new-alias", "sal", "nal") and len(args := _positional(words[1:])) > 1:
            args = [arg.lower() for arg in args if not re.fullmatch(r"(?i)-(?:name|value|scope|option|force)", arg)]
            if args[1:] and args[1] + "()" in state.names:
                state.names[args[0] + "()"] = state.names[args[1] + "()"]
            return ""
        if name in (".", "source") and len(words) > 1 and _program(words[1]) not in _QUIET:
            self.forget(state)  # . ./.env
        if sh != "sh" and re.fullmatch(r"[a-z]:", name):
            state.folder = None  # the last folder used on that drive
            return ""
        if name in _CD or name in ("popd", "pop-location"):
            before = state.copy() if sh == "ps" else None
            self.change(name, words[1:], state, sh)
            if before and state.folder is None:  # cd "" ends the try around it, -ErrorAction Stop the script
                self.throws(before)
                if not self.tries and _STOPS.search(UNKNOWN.join(words[1:])):
                    self.acts.append(("exit", None, True))
            return ""
        if self.tries and sh == "ps" and (_STOPS.search(UNKNOWN.join(words[1:])) or name in _THROWS or words[0].startswith("[") or (
                stop and "-" in name and name not in _SURE | _ASKS | _SAYS)):
            self.throws(state)
        if sh == "sh" and name in ("export", "declare", "typeset", "local", "readonly"):
            self.sure = True
            for word in words[1:]:
                found = _ASSIGN.fullmatch(word)
                if self.calls and name in ("local", "declare", "typeset") and "-g" not in words:
                    mine = found.group(1) if found else word
                    self.calls[-1].local.setdefault(mine, (state.names.get(mine), state.env.get(_env_name(mine))))
                    if not found and re.fullmatch(r"[A-Za-z_]\w*", word):
                        state.names[word] = ""
                    if re.match(r"-\w*n", word):
                        self.forget(state)  # local -n: another name for a variable
                if found:
                    self.keep(state, sh, found.group(1), UNKNOWN if found.group(2) else found.group(3))
                    word = found.group(1)
                if name == "export" and "-f" in words and word + "()" in state.names:
                    state.env[word + "()"] = state.names[word + "()"]
                if (name == "export" or "-x" in words) and re.fullmatch(r"[A-Za-z_]\w*", word) and word in state.names:
                    state.env[_env_name(word)] = state.names[word]
            return ""
        if name in ("read", "mapfile", "readarray", "getopts", "unset", "set-variable", "new-variable", "sv", "nv") or (
                name == "printf" and "-v" in words):
            for word in words[1:]:
                if name == "unset" and "-f" in words:
                    state.names.pop(word + "()", None)
                elif re.fullmatch(r"[A-Za-z_]\w*", word):
                    self.keep(state, sh, word, UNKNOWN)
                    if sh == "ps":
                        self.reach(word.lower())
                elif word == UNKNOWN:  # printf -v "$1"
                    self.forget(state)
            return ""
        if sh == "cmd" and name == "set":  # %F% later on the same line still has the old value
            found = re.match(r"(\w+)=", " ".join(words[1:]))
            if found:
                state.env[_env_name(found.group(1))] = UNKNOWN
            return ""
        if name in ("eval", "iex", "invoke-expression"):
            for text in [_joined(words[1:])] if len(words) > 1 else fed:
                self.script(re.sub(r"(?i)^-command\s+", "", text), state, sh, depth + 1)
            self.sure = self.asks = False
            return UNKNOWN
        if name in _SAYS:
            return _joined(words[1:]) if name in ("echo", "write-output") and len(words) == 2 else UNKNOWN
        got = self.tools(words, name, state, sh, depth, fed)
        if got is not None:
            return got
        return self.prints(name, [w for w in words[1:] if not w.startswith("-")], [w for w in words[1:] if w.startswith("-")], state, sh)

    def tools(self, words: list, name: str, state, sh: str, depth: int, fed: list):
        """The git, gh or shell somewhere in the command: `sudo -u x git push`. None without any."""
        elsewhere = bool(words) and " " in words[0] and any(_program(word) in _ELSEWHERE for word in words[0].split())  # R="ssh host"; $R ..
        for k, word in enumerate(words):
            tool = _program(word)
            if tool in _ELSEWHERE and "=" not in word and not (k and words[k - 1] in ("-u", "-g", "--user", "--group")):
                elsewhere = True  # not GIT_SSH=/usr/bin/ssh, nor `sudo -u docker`
            if tool in _SH or tool in ("pwsh", "powershell", "cmd"):
                if not elsewhere:
                    self.shell(tool, words[k + 1:], state, sh, depth, fed)
                self.sure = self.asks = False
                return UNKNOWN
            if tool in ("git", "gh", "npm", "twine", "cargo"):
                away = elsewhere or self.away or any(w.startswith(("GIT_DIR=", "GIT_WORK_TREE=")) for w in words[1:k]) or (
                    name in ("start-process", "saps", "start", "env") and any(
                        re.match(r"(?i)-(?:wo|c$|-chdir)", w) for w in words[1:k + 1] + words[k + 1:] * (name != "env")))
                return self.act(tool, words[k + 1:], state, sh, bool(away))
        return None

    def change(self, name: str, args: list, state, sh: str) -> None:
        was, moved = state.folder, True
        if name.startswith("pop"):
            moved = bool(state.stack)
            if state.stack:
                state.folder, state.stack = state.stack[-1], state.stack[:-1]
        else:
            flag = {"sh": r"-[LPe@]+|--", "cmd": r"(?i)/d", "ps": r"(?i)-(?:Literal)?Path|-PassThru"}[sh]
            args = [arg for arg in args if not re.fullmatch(flag, arg)]
            if sh == "ps":
                args = _positional(args)
            if sh == "cmd" and args:
                args = [" ".join(args)]
            if args == ["-"]:
                state.folder = state.back
            elif not args:
                if name == "pushd" or sh == "ps":
                    state.folder = None
                elif sh == "sh":
                    state.folder = Path(os.path.expanduser("~"))
            else:
                state.folder = self.enter(was, args[0], sh) if len(args) == 1 else None
            if name.startswith("push"):
                state.stack += (was,)
            elif was is None and state.stack:  # the pushd before it may have failed, and then popd does not lead back
                state.stack = state.stack[:-1] + (None,)
        if moved:  # a cd that fails keeps the older one
            state.back = was if args != [""] and state.folder is not None else None
        self.sure = moved and state.folder is not None and args != [""] and not (was is None and name.startswith("pop"))  # its pushd may have failed
        self.asks = not self.sure  # it may fail, and what follows `&&` with it

    def shell(self, tool: str, args: list, state, outer: str, depth: int, fed: list) -> None:
        """A shell started by the command: it gets the folder and the environment, and changes neither here."""
        child, scripts = _State(state.folder, dict(state.env), {name: body for name, body in state.env.items() if name.endswith("()")}), fed
        k = 0
        while k < len(args):
            arg = args[k].lower()
            k += 1
            if tool in _SH:
                if re.fullmatch(r"-[a-z]*c[a-z]*", arg):
                    while k < len(args) - 1 and re.match(r"[-+]", args[k]):
                        k += 1
                    scripts = args[k:k + 1]
                    break
                if re.fullmatch(r"[-+][a-z]*o|--(?:rcfile|init-file)", arg):
                    k += 1
                elif not re.match(r"[-+]", arg):
                    scripts = []  # a script file
                    break
            elif tool == "cmd":
                if re.fullmatch(r"//?[ck]", arg):
                    scripts = [_joined(args[k:])] if args[k:] else []
                    break
            elif arg in ("-wd", "-workingdirectory"):
                child.folder = self.enter(child.folder, "".join(args[k:k + 1]), "ps")
                k += 1
            elif arg in _PWSH_VALUE:
                k += 1
            elif len(arg) > 1 and "-command".startswith(arg):
                scripts = fed if args[k:] == ["-"] else [_joined(args[k:])] if args[k:] else []
                break
            elif not arg.startswith("-") or arg in ("-f", "-file", "-e", "-ec", "-enc", "-encodedcommand"):
                scripts = [_joined(args[k - 1:])] if tool == "powershell" and not arg.startswith("-") else []
                break
        inner = "sh" if tool in _SH else "cmd" if tool == "cmd" else "ps"
        for text in scripts:
            try:
                self.apart(lambda state: self.script(text, state, inner, depth + 1), child)
            except Unreadable:
                self.acts.append(("", None, True))

    def act(self, tool: str, args: list, state, sh: str, away: bool) -> str:
        if state.over:
            return UNKNOWN
        maybe = self.unsure()
        folder, k = None if away else state.folder, 0
        if tool != "git":
            verb = " ".join([tool] + args[:1])
            for before, arg in zip(args, args[1:]) if verb == "npm publish" else ():
                if re.match(r"[.~/\\]|[A-Za-z]:", arg):  # npm publish ./dist; behind an option it may be the option's value
                    folder = None if folder is None or before.startswith("-") and "=" not in before else self.enter(folder, arg, sh)
            if tool != "gh" or args[1:2] in (["create"], ["edit"], ["comment"]):
                self.acts.append((verb, folder, maybe))
            return UNKNOWN
        if any(state.env.get(key) != os.environ.get(key) for key in ("GIT_DIR", "GIT_WORK_TREE")):
            folder = None
        while k < len(args) and args[k].startswith("-"):
            option, eq, value = args[k].partition("=")
            if not eq and (option == "-C" or option in _GIT_VALUE or option in ("--git-dir", "--work-tree")):
                k += 1
                value = args[k] if k < len(args) else UNKNOWN
            if option in ("-C", "--work-tree"):
                folder = self.enter(folder, value, sh)
            elif option == "--git-dir":
                folder = self.enter(folder, re.sub(r"(?:^|[\\/])\.git[\\/]?$", "", value) or ".", sh)
            k += 1
        verb = args[k] if k < len(args) else ""
        folder = None if away else folder  # `ssh host git -C /srv/x push`
        self.asks = folder is None  # perhaps not there, and then what follows `&&` does not run
        self.acts.append(("git " + verb, folder, maybe))
        if verb == "rev-parse" and args[k + 1:] == ["--show-toplevel"] and folder is not None:
            return next((str(up) for up in (folder, *folder.parents) if (up / ".git").exists()), UNKNOWN)
        return UNKNOWN

    def prints(self, name: str, args: list, flags: list, state, sh: str) -> str:
        """Output of the few commands that only spell a path."""
        if name in ("pwd", "get-location", "gl"):
            return UNKNOWN if state.folder is None else str(state.folder)
        flags = [flag.lower() for flag in flags]
        if name == "join-path" and len(args) == 2:
            args = [args[0].rstrip("\\/") + os.sep + args[1].lstrip("\\/")]
            if not any(flag.startswith("-r") for flag in flags):  # -Resolve
                return args[0]
        elif name == "cygpath" and len(args) == 1 and not any(re.match(r"-\w*a|--absolute", flag) for flag in flags):
            return args[0]  # stays as relative as it was
        elif name not in ("cygpath", "resolve-path", "convert-path", "realpath") or len(args) != 1 or any(
                "relative" in flag for flag in flags):
            return UNKNOWN
        there = self.enter(state.folder, args[0], sh) if args[0] else None  # `realpath .` is this folder, also after the next cd
        return UNKNOWN if there is None else str(there)


def act_folder(text: str, cwd: Path, wanted: frozenset, tool: str = ""):
    """The folder of the first `wanted` act (PUSH, PUBLISH, WORK) that surely runs, or of the ones that may
    when they agree. None when there is none or the command does not show where. `tool` is the host's name for its shell tool."""
    if len(text) > MAX_TEXT:
        return None
    _ends[0] = time.monotonic() + MAX_SECONDS
    try:
        return _answer(text, cwd, wanted, tool.lower())
    except TooLong:
        return None
    finally:
        _ends[0] = float("inf")


def _bared(text: str, sh: str) -> str:
    """The commands without what this shell takes for quoted text or a comment."""
    return _TEXTS[sh].sub(lambda found: ("" if found.group().startswith(("#", "<#")) else '""' if found.group()[0] in "\"'$" else
                                         " " if found.group()[1:] == "\n" else found.group()), text)


def _answer(text: str, cwd: Path, wanted: frozenset, low: str):
    bare = [] if "powershell" in low or "pwsh" in low or low == "bash" else [_bared(text, sh) for sh in _TEXTS]
    if "powershell" in low or "pwsh" in low:
        shells = ("ps",)
    elif low == "bash":
        shells = ("sh",)
    elif any(cmd := [bool(_CMD.search(one)) for one in (text, *bare)]) and not _HERE.search(text) and "<<" not in bare[0]:
        # No other shell has `cd /d` or `if exist`. Seen by one shell and a quoted text for another: they have to agree.
        shells = ("cmd",) if all(cmd[1:]) else _ALL
    elif _CMD_TOO.search(text) and not _HERE.search(text) and "<<" not in bare[0]:
        shells = _ALL
    else:  # a host that does not say which shell it uses
        plain = _GOES.sub(lambda found: found.group(1) + " " + re.sub(r"\s.*", "", found.group(3)), text)
        as_sh, as_ps = _bared(plain, "sh"), _bared(plain, "ps")
        # A text over several lines is its shell's own: @' .. '@ outside quotes, and <<EOF .. EOF.
        here = '@""' in as_sh and bool(_HERE.search(text) and _HERE_END.search(text))
        ends = {found[2] or found[3] or found[5] for found in _HEREDOC.finditer(text)}
        doc = bool(ends and ends & {line.strip() for line in text.splitlines()})
        ps, posix = here or bool(_POWERSHELL.search(as_ps)), doc or bool(_POSIX.search(as_sh))
        # One shell alone decides when both readings show its signs, and the other shell sees none of its own.
        shells = (("ps", "sh") if here and doc else ("ps",) if here else ("sh",) if doc else
                  ("ps",) if ps and not posix and _POWERSHELL.search(as_sh) else
                  ("sh",) if posix and not ps and _POSIX.search(as_ps) else ("ps", "sh"))
    read = [_read(text, cwd, wanted, sh) for sh in shells]
    if read == [None] and shells != ("cmd",):  # not that shell after all
        read = [_read(text, cwd, wanted, "ps" if shells == ("sh",) else "sh")]
    found = {folder for one in read for folder in one or ()}
    return found.pop() if len(found) == 1 else None


def _read(text: str, cwd: Path, wanted: frozenset, sh: str):
    """What this shell makes of the text: [folder], [None] for an unknown one, [] when nothing in it is
    wanted, None when it is not this shell's syntax."""
    walk = _Walk()
    try:
        env = {_env_name(name): value for name, value in os.environ.items()}
        walk.script(text, _State(Path(cwd), env), sh, 0)
    except (Unreadable, RecursionError):
        return None
    acts, ended = [], False
    for what, folder, maybe in walk.acts:
        if what == "exit":  # `a || { git push; exit; }; cd b; git push`: either the one or the other
            ended = ended or bool(acts)
        elif what in wanted:
            acts.append((folder, maybe or ended))
    sure = [folder for folder, maybe in acts if folder is not None and not maybe]
    if sure or not acts:
        return sure[:1]
    return [acts[0][0] if len({folder for folder, _ in acts}) == 1 else None]


def selftest() -> int:
    import tempfile

    with tempfile.TemporaryDirectory(prefix="shell-walk-") as raw:
        base = Path(os.path.realpath(raw))
        for name in ("a", "b"):
            (base / name).mkdir()
        cases = (("git push", "Bash", base), ("cd a && git push", "Bash", base / "a"), ("F=a; cd \"$F\" && git push", "Bash", base / "a"),
                 ("(cd a); git push", "Bash", base), ("bash -c 'cd a && git push'", "Bash", base / "a"), ("git -C b push", "Bash", base / "b"),
                 ("cd \"$(mktemp -d)\" && git push", "Bash", None), ("echo 'cd a && git push'", "Bash", None),
                 ("$f = 'a'; Set-Location $f; git push", "PowerShell", base / "a"), ("if ($x) { cd a }; git push", "PowerShell", None))
        failed = [text for text, tool, folder in cases if act_folder(text, base, PUSH, tool) != folder]
    for text in failed:
        print("FAIL:", text)
    print("shell_walk selftest: " + ("FAIL" if failed else "PASS"))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(selftest())
