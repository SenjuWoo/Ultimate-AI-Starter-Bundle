#!/usr/bin/env python3
"""Random commands in the real Bash, PowerShell and cmd, beside the folder the push check names for them.

Run by hand after a change to TOOLS/hooks/shell_walk.py (Windows with Git for Windows; no gate runs it):
    python TESTS/compare_shells.py SEED COUNT sh|ps|cmd [--tool Bash|PowerShell]
Without --tool the check does not know which shell the host uses. A wrong folder is a fault, no answer is not.
`git` is a stand-in that prints its folder: it is compiled here, must be the git all three shells find,
GIT_DIR points nowhere and the folders are no repository."""
import argparse
import atexit
import os
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "TOOLS" / "hooks"))
import shell_walk as walk

options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
options.add_argument("seed", type=int)
options.add_argument("count", type=int)
options.add_argument("shell", choices=("sh", "ps", "cmd"))
options.add_argument("--tool", default="run_command")
options = options.parse_args()
seed, count, shell = options.seed, options.count, options.shell
base = Path(tempfile.mkdtemp(prefix="sf-")).resolve()
atexit.register(shutil.rmtree, base, ignore_errors=True)
S = base / "S"
BASH_S = "/" + S.drive[0].lower() + S.as_posix()[2:]  # as Git Bash writes it
for d in ("S/A", "S/B", "S/A/B"):
    (base / d).mkdir(parents=True)
for d in (S, S / "A", S / "B", S / "A/B"):
    (d / "zz.bat").write_text("@cd ..\r\n")
    (d / "make.bat").write_text("@cd ..\r\n")
    (d / "ok.cmd").write_text("@echo ok\r\n")
root = os.environ["SystemRoot"]
STUB = base / "git"
STUB.mkdir()
(STUB / "git.cs").write_text('using System; class P { static int Main(string[] a) { if (a.Length > 0 && a[0] == "push") '
                             'Console.WriteLine("@@" + Environment.CurrentDirectory); return 0; } }')
subprocess.run([root + "\\Microsoft.NET\\Framework64\\v4.0.30319\\csc.exe", "/nologo", "/out:git.exe", "git.cs"], cwd=STUB, check=True)
env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT") and k.upper() != "NODEFAULTCURRENTDIRECTORYINEXEPATH"}
env.update(GIT_DIR="Z:\\nowhere\\at\\all", STUBDIR=str(STUB),
           PATH=f"{STUB};{root}\\System32;{root}\\System32\\WindowsPowerShell\\v1.0;C:\\Program Files\\Git\\usr\\bin")
r = random.Random(seed)
FRAG = ["fix & if needed retry", "Fix login\n\nIf the token is old, refresh it", "x\n\ncall zz.bat now", "a & cd /d B & b", "it's done", "see #12 & if it works, ship",
        "a; cd B", "(cd B)", 'say "hi" & if x y', "one\nif exist A cd A\ntwo", "plain", "it's & if a b's", "10% & call zz", "line \\", "tick ` & if a b",
        "a\n# if x y\ncd /d B\nb", "then & if a b", ".\\zz & if", "x\nfor %i in (1) do cd B", "a 'b & if c d' e", "end'",
        "run: cd C:\\app first", "Set-Location $env:TEMP first", "run cd /c/app first", "see $(x) or [[ y", "run; cd \"$(pwd)", "$env:USERNAME", "fix: it reads $env:TEMP", "fix \"$env:PATH\" lookup", "use @'\nx\n'@ here", "done\nF=1\nthen Get-Item x"]
ONE = [f for f in FRAG if "\n" not in f]
Q, A = '"', "'"


def sh_q(m):
    double = Q + m.replace("\\", "\\\\").replace(Q, "\\" + Q).replace("`", "\\`") + Q
    return r.choice([double, double, A + m.replace(A, "'\\''") + A, "$'" + m.replace("\\", "\\\\").replace(A, "\\'") + A, A + m.replace(A, "'\"'\"'") + A])


def ps_q(m):
    return r.choice([Q + m.replace("`", "``").replace(Q, "`" + Q).replace("$", "`$") + Q, A + m.replace(A, "''") + A, Q + m.replace("`", "``").replace(Q, Q + Q) + Q])


def cmd_q(m):
    return Q + m.replace(Q, A).replace("%", "") + Q


def commit(q, m):
    return r.choice(["git commit -m ", "git commit -m", "git commit -am ", "echo ", "git commit --message="]) + q(m)


def one(kind):
    m, d, o = r.choice(FRAG), r.choice("AB"), r.choice(ONE)
    if kind == "sh":
        rows = [commit(sh_q, m), commit(sh_q, m), "# " + o, f"(cd {d} && ls >/dev/null)", f"cd {d}", f"pushd {d} >/dev/null && ls >/dev/null; popd >/dev/null",
                f"cd \\\n  {d}", "cd ..", f"if [ -d {d} ]; then cd {d}; fi", f"F={d}; cd $F", f"cd '{d}'", "echo hi & wait", f"cat > n.txt <<'EOF'\n{m}\nEOF", f"git commit -m \"$(cat <<'EOF'\n{m}\nEOF\n)\"", f"cd {BASH_S}/{d}",
                f"[ -d {d} ] && {{ cd {d}; echo x; }}", f"[ -f no ] && {{ cd {d}; exit 1; }}", f"[ -d {d} ] || exit 1", f"bash -c 'cd {d}; git push'", f"(cd {d}; git push)", f"f() {{ cd {d}; }}; f", f"cd {d} || exit 1",
                f"cd no 2>/dev/null || cd {d}", f"for x in {d}; do cd $x; done", f"while [ -d {d} ]; do cd {d}; break; done", f"case {d} in A) cd A;; *) cd B;; esac", f"cd {d} & wait", f"true && cd {d} && ls >/dev/null &", "wait", "msg=" + sh_q(m), f'cd "$PWD/{d}"', f"git -C {d} commit -m x",
                f"{{ cd {d} && ls; }} & true", f"{{ cd {d}; }} && true & wait", f"true && {{ cd {d}; true; }} & wait", f"if true; then cd {d}; fi & wait", f'cd "/c/no such" ; cd {d}', "echo -d @'n.json' u", "echo -F f=@\"a b\"", f"cd {d} | cat", f"echo done; (cd {d})", "echo a#b", "echo it\\'s", "echo \\#1", f"cd {d} # {o}"]
    elif kind == "ps":
        rows = [commit(ps_q, m), commit(ps_q, m), "# " + o, f"Set-Location {d} | Out-Null", f"cd {d}", f"Push-Location {d}; Pop-Location", f"(cd {d})", "cd ..",
                f"if (Test-Path {d}) {{ cd {d} }}", "$x = 'a'," + ps_q(m), f"$f = '{d}'; cd $f", f"$t = @'\n{m}\n'@\n$n = 1", "<# " + m + " #> $k = 1", f"Set-Location '{d}'",
                f"function f {{ cd {d} }}; f", f"& {{ cd {d} }}", f"try {{ cd {d} }} catch {{ exit 1 }}", f"foreach ($x in '{d}') {{ cd $x }}", f"$m = {ps_q(m)}; cd {d}", f"cmd /c {Q}cd {d} && git push{Q}", f"cmd /c {Q}cd /d {d}{Q}", f"cd {Q}$PWD\\{d}{Q}",
                f"if ($true) {{ cd {d} }} else {{ cd .. }}", f"pushd {d}; popd", f"Set-Location -LiteralPath {d}", f"git -C {d} commit -m x", f"cd {d} -ErrorAction Stop", "'a & if x y' | Out-Null", 'echo "$env:USERNAME"', "echo $(1)", 'echo "/c/x"', "echo done"]
    else:
        rows = [commit(cmd_q, o), commit(cmd_q, o), "echo it's 'done'", "echo build #12", f"cd /d {d}", f"cd {d}", f"if exist {d} cd {d}", f"if exist {d} (cd /d {d})",
                f"if not exist {d} (exit /b 1)", "call zz", "call zz.bat", ".\\zz", ".\\zz x", "call make.bat", "call make", "call ok.cmd", f"pushd {d} & popd", "cd ..",
                f"call cd {d}", f"if 1==1 cd {d}", f"echo 'a & cd /d {d} & echo b'", f"(cd {d})", "title #1", f"cd /d \"{d}\"", f"cd {d} || exit /b 1", f"for %i in ({d}) do cd %i", f"for %i in (1) do (cd {d})", f"echo a ^& if x y ^& cd {d}", f"cd /d {Q}{d}\\{Q}", f"if exist no (cd A) else (cd {d})", f"cd no 2>nul || cd {d}", f"pushd {d}", "popd",
                f"set X={d}& call cd %X%", f"@cd {d}", f"if exist {d} (git push) else (cd ..)", f"cmd /c {Q}cd {d} & git push{Q}", f"(cd {d} & git push)", f"if not exist no cd {d}", f"cd {d} | more", f"echo y | (cd {d})", f"git -C {d} commit -m x", f"IF EXIST {d} CD {d}", "call git add -A", "ver", f"cd.. & cd {d}"]
    return r.choice(rows)


def text():
    seps = {"sh": ["\n", "\n", " && ", "; "], "ps": ["\n", "\n", "; "], "cmd": [" & ", " & ", " && "]}[shell]
    done, last = "", ""
    for part in [one(shell) for _ in range(r.randrange(1, 5))] + ["git push"]:
        line = last.split("\n")[-1]
        glue = "" if not done else "\n" if shell != "cmd" and ("#" in line or line == "EOF") else r.choice(seps)
        done += glue + part
        last = part
    return done


def real(texts):
    if shell == "ps":
        script = ""
        for i, t in enumerate(texts):
            (base / f"t{i}.txt").write_text(t, encoding="utf-8", newline="")
            script += f"Set-Location -LiteralPath '{S}'; '##{i}'; try {{ Invoke-Expression ([IO.File]::ReadAllText('{base}\\t{i}.txt')) }} catch {{ '!!' }}\n"
        (base / "all.ps1").write_text(script, encoding="utf-8")
        out = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(base / "all.ps1")], cwd=S, env=env, capture_output=True,
                             text=True, errors="replace", stdin=subprocess.DEVNULL, timeout=200, check=False).stdout
        return [[x[2:].strip() for x in p.splitlines() if x.startswith("@@")] for p in out.split("##")[1:]]
    res = []
    for t in texts:
        if shell == "sh":
            run = ["C:\\Program Files\\Git\\usr\\bin\\bash.exe", "--noprofile", "--norc", "-c", 'PATH="$(/usr/bin/cygpath -u "$STUBDIR"):/usr/bin"\n' + t]
        else:
            run = 'cmd /d /s /c "' + t + '"'
        try:
            p = subprocess.run(run, cwd=S, env=env, capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL, timeout=15, check=False)
        except subprocess.TimeoutExpired:
            print("STUCK", repr(t))
            res.append([])
            continue
        res.append([x[2:].strip() for x in p.stdout.splitlines() if x.startswith("@@")])
    return res


if real(["git push"]) != [[str(S)]]:
    sys.exit("the stand-in is not the git this shell finds: nothing was run")
texts = [text() for _ in range(count)]
got = real(texts)
assert len(got) == count, (len(got), count)
bad = none = right = idle = 0
for t, g in zip(texts, got):
    a = walk.act_folder(t, S, walk.PUSH, options.tool)
    if not g:
        idle += 1
    elif a is None:
        none += 1
    elif os.path.normcase(str(a)) in [os.path.normcase(one) for one in g]:
        right += 1
    else:
        bad += 1
        if bad <= 8:
            print("WRONG real", os.path.relpath(g[0], base), "said", os.path.relpath(a, base), repr(t))
print(f"{shell} seed {seed}: right {right}, no answer {none}, wrong {bad}, push never ran {idle}")
