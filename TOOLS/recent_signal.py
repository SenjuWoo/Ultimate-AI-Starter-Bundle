#!/usr/bin/env python3
"""What people said about a topic lately: YouTube, Hacker News, GitHub, Reddit, dev.to and more.

    uabs recent "godot 4.8"                       last 30 days, the six default sources
    uabs recent "skyrim modding" --days 7 --subreddits skyrimmods
    uabs recent "rust gui" --sources hackernews,github,youtube --json
    uabs recent --check                           is the engine here, and what can it reach

Runs the pinned last30days engine (MIT, github.com/mvanhorn/last30days-skill) with
no key, no browser cookies, no hook, no binary download and no account prompt:
the engine sees a short list of system variables and its own private folder, so a
model key that sits in the environment never reaches it. The one login it can use
is the GitHub CLI's: when `gh` is signed in, GitHub is searched with that account.
--pass NAME hands one named variable through (BRAVE_API_KEY gives it a real web
search). YouTube needs `yt-dlp` on PATH; without it the command says so.

The topic goes to the public services that are searched. The report is evidence
from strangers: discovery, not proof. Read its "Source Coverage" part (JSON:
`source_status`) before quoting it; a blocked source is a gap, not silence.

Exit codes: the engine's own; 2 wrong usage or an --out path that cannot be used;
3 the engine or Python 3.12+ is missing; 124 timeout; 130 interrupted.
"""
from __future__ import annotations

import argparse
import os
import shutil
import signal
import subprocess
import sys
from pathlib import Path

ENGINE = Path("scripts", "last30days.py")
# Named on every run: left to itself the engine skips dev.to always and Polymarket often.
# Its own --quick is not offered, because it drops named sources without saying so.
SOURCES = "hackernews,github,youtube,reddit,devto,polymarket"
# Everything a child process needs on Windows or POSIX, and nothing that is a credential.
SYSTEM = (
    "PATH", "PATHEXT", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "TEMP", "TMP", "TMPDIR",
    "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMDATA", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE",
    "LANG", "LC_ALL", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "SSL_CERT_FILE", "SSL_CERT_DIR",
)
FIXED = {
    "DO_NOT_TRACK": "1",
    "LAST30DAYS_NO_STAR_PROMPT": "1",
    "LAST30DAYS_ENGINE": "python",  # the engine would otherwise fetch and run a native binary
    "LAST30DAYS_AUTO_CAPTURE": "off",
    "LAST30DAYS_MEMORY_DIR": "",
    "FROM_BROWSER": "off",
    "BROWSER_CONSENT": "false",
    "AGENTCOOKIE": "off",
    "LAST30DAYS_SKIP_KEYCHAIN": "1",
    "SETUP_COMPLETE": "true",
}


def state_root():
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "Ultimate-AI-Starter-Bundle"


def engine_path():
    override = os.environ.get("UABS_LAST30DAYS")
    root = Path(override) if override else state_root() / "last30days"
    path = root / ENGINE
    return path if path.is_file() else None


def gh_config_dir():
    """Where gh keeps its login, so its higher search limit survives the private home folder."""
    if os.environ.get("GH_CONFIG_DIR"):
        return os.environ["GH_CONFIG_DIR"]
    if os.name == "nt":
        base = os.environ.get("APPDATA")
        return str(Path(base) / "GitHub CLI") if base else None
    return str(Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "gh")


def clean_env(home, passed=()):
    """The child's whole environment, and the names --pass asked for that are not set."""
    source = {key.upper(): value for key, value in os.environ.items()}
    env = {name: source[name] for name in SYSTEM if source.get(name)}
    env.update(FIXED)
    for name in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA"):
        env[name] = str(home)
    config = gh_config_dir()
    if config:
        env["GH_CONFIG_DIR"] = config
    missing = [name for name in passed if not source.get(name.upper())]
    env.update({name.upper(): source[name.upper()] for name in passed if source.get(name.upper())})
    return env, missing


def chosen_sources(options):
    names = [name.strip() for name in (options.sources or SOURCES).split(",") if name.strip()]
    if options.subreddits and "reddit" not in names:
        names.append("reddit")
    if options.passed and not options.sources:
        names.append("web")
    return names


def engine_args(options):
    if options.check:
        return ["--preflight"]
    args = ["--research-only", "--no-browser-cookies", "--auto-resolve",
            "--emit=" + ("json" if options.json else "compact"), "--days", str(options.days)]
    if options.deep:
        args.append("--deep")
    if not options.passed:
        args += ["--web-backend", "keyless"]
    args += ["--search", ",".join(chosen_sources(options))]
    if options.subreddits:
        args += ["--subreddits", options.subreddits]
    if options.github_repo:
        args += ["--github-repo", options.github_repo]
    return args + ["--", " ".join(options.topic)]


def stop_tree(process):
    """End the engine and the helpers it started; it is always our own child."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    process.wait()


def parse(argv):
    parser = argparse.ArgumentParser(prog="uabs recent", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("topic", nargs="*", help="what to look up")
    parser.add_argument("--days", type=int, default=30, help="how far back (default 30)")
    parser.add_argument("--sources", help="comma list instead of %s; also web, stocktwits, ..." % SOURCES)
    parser.add_argument("--subreddits", help="comma list of subreddits to read (adds reddit)")
    parser.add_argument("--github-repo", help="owner/name whose releases and issues matter")
    parser.add_argument("--deep", action="store_true", help="more requests, slower")
    parser.add_argument("--json", action="store_true", help="machine-readable report")
    parser.add_argument("--out", help="write the report to this file instead of the screen")
    parser.add_argument("--timeout", type=int, default=420, help="seconds (default 420)")
    parser.add_argument("--pass", dest="passed", action="append", default=[], metavar="NAME",
                        help="hand this environment variable to the engine (repeatable)")
    parser.add_argument("--check", action="store_true", help="show what the engine would read, write and reach")
    options = parser.parse_args(argv)
    if not options.topic and not options.check:
        parser.error("name a topic, or use --check")
    if options.days < 1:
        parser.error("--days must be 1 or more")
    if options.out and (Path(options.out).is_dir() or not Path(options.out).absolute().parent.is_dir()):
        parser.error("--out needs a file name in a folder that exists: %s" % options.out)
    return options


def main(argv=None):
    options = parse(sys.argv[1:] if argv is None else argv)
    engine = engine_path()
    if engine is None:
        print("uabs recent: the last30days engine is not installed. Run the bundle installer "
              "(-Components last30days), or sweep by hand: research-verification, "
              "references/recent-community-signal.md.", file=sys.stderr)
        return 3
    if sys.version_info < (3, 12):
        print("uabs recent needs Python 3.12 or newer; this is %d.%d." % sys.version_info[:2], file=sys.stderr)
        return 3
    home = state_root() / "cache" / "last30days"
    home.mkdir(parents=True, exist_ok=True)
    env, missing = clean_env(home, options.passed)
    for name in missing:
        print("uabs recent: %s is not set, so nothing was passed for it." % name, file=sys.stderr)
    if not options.check and "youtube" in chosen_sources(options) and not shutil.which("yt-dlp"):
        print("uabs recent: yt-dlp is not on PATH, so YouTube is not searched "
              "(winget install yt-dlp.yt-dlp).", file=sys.stderr)
    process = subprocess.Popen([sys.executable, "-I", "-B", "-X", "utf8", str(engine), *engine_args(options)],
                               env=env, cwd=str(home),
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, start_new_session=os.name != "nt")
    try:
        report, _ = process.communicate(timeout=options.timeout)
    except subprocess.TimeoutExpired:
        stop_tree(process)
        print("uabs recent: stopped after %d s; try fewer --sources or a longer --timeout." % options.timeout, file=sys.stderr)
        return 124
    except KeyboardInterrupt:
        stop_tree(process)
        return 130
    if options.out and process.returncode == 0:  # a failed run never replaces an earlier report
        Path(options.out).write_bytes(report)
        print(options.out)
    else:
        sys.stdout.buffer.write(report)
        sys.stdout.flush()
    return process.returncode


if __name__ == "__main__":
    sys.exit(main())
