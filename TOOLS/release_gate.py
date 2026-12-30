"""Run every release check and stop starting new ones at the first failure.

CHECKS below is the one list of release checks. The local gate, `--quick`,
`--reuse` and CI's "Release contracts" step (`--ci-contracts`) all read it, so a
check cannot be in one place and missing from another. Every step's exit code is
checked; the gate returns the first failing step's code (in table order).

    python TOOLS/release_gate.py                 # the release proof: every check, nothing reused
    python TOOLS/release_gate.py --jobs 1        # one at a time, in table order, pack gate unsharded
    python TOOLS/release_gate.py --json          # one JSON document on stdout
    python TOOLS/release_gate.py --quick         # inner loop: checks whose inputs changed vs HEAD
    python TOOLS/release_gate.py --reuse         # skip steps that passed on this identical tree
    python TOOLS/release_gate.py --ci-contracts  # CI's contract step
    python TOOLS/release_gate.py --list          # show the steps
    python TOOLS/release_gate.py --extra "cmd"   # prove fail-fast on purpose

Independent steps run in a small worker pool. Each step writes its output to
its own log in one new temp folder and gets its own TEMP/TMP folder (removed
when it finishes), so two steps never share a temp name. Results print in table order with seconds.
After the first failure no new step starts; running ones finish.

`--quick` and `--reuse` never print the release PASS line: their last line
says what kind of run it was. Only the plain run is release evidence (D4).

Register a new test with one line in CHECKS, e.g.
    T("repo inbox", "test_repo_inbox.py"),
`T()` rows run here and in CI; quick mode derives their inputs from the test's
imports and path literals (see `derived_inputs`).

One full gate runs at a time per machine (machine_lock resource
`release-gate`): two overlapping local gates read the same tree and the same
installed cache, and each can fail the other's fixtures, which reads as a
product failure. A second invocation reports busy and exits 3 without running
steps; `--list` stays lock-free. Each step runs with its own UABS_LOCK_DIR, so
the gate's own lock tests never contend with the outer gate.
"""

import argparse
import ast
import fnmatch
import glob
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

import machine_lock  # noqa: E402
import verify_cache  # noqa: E402

# One full gate at a time per machine: two overlapping local gates read the
# same tree and the same installed cache, and each can fail the other's
# fixtures, which reads as a product failure. The holder names its pid, so a
# gate that dies leaves a lock the next run takes over as "process gone".
GATE_LOCK_RESOURCE = "release-gate"
GATE_LOCK_TTL = 4 * 3600


def _gate_lock_holder() -> str:
    return "release-gate pid %d root %s" % (os.getpid(), ROOT)


def _acquire_gate_lock():
    holder = _gate_lock_holder()
    ok, info = machine_lock.acquire(GATE_LOCK_RESOURCE, holder, ttl=GATE_LOCK_TTL, pid=os.getpid())
    return ok, holder, info


def _release_gate_lock(holder: str) -> None:
    try:
        machine_lock.release(GATE_LOCK_RESOURCE, holder)
    except Exception:
        pass  # releasing must never mask the gate verdict; a lost release goes stale by pid

# The gate's own machinery: a change here runs every check in --quick.
GATE_FILES = ("TOOLS/release_gate.py", "TOOLS/verify_cache.py", "TOOLS/machine_lock.py")
# Test-Pack.ps1 shards (its Use-Section map). A parallel run starts all four
# side by side; --jobs 1 runs the pack gate unsharded, as before.
PACK_SHARDS = (1, 2, 3, 4)
# quick mode: always derive from the test's own source.
DERIVE = ()


@dataclass(frozen=True)
class Check:
    name: str
    cmd: object                 # argv list, a shell string (extra), or callable(root) -> CompletedProcess
    parallel: bool = True       # may run beside other checks
    ci: bool = False            # CI's "Release contracts" step runs it
    inputs: object = None       # None: always runs in --quick; a tuple: globs (plus derived inputs)
    slow: bool = False          # start first in a parallel run
    shards: tuple = ()          # split into Test-Pack shards when jobs > 1
    shell: bool = False


def interpreter_with_yaml(candidates=None, current=None):
    """The interpreter the gate should run under: the current one when it can import
    PyYAML (the hook self-tests need it), else the first candidate that can. A shell
    started by an app can resolve `python` to that app's own environment, which has
    no PyYAML, and the hook self-tests then fail only in that shell. None means no
    candidate works; the gate runs as it is and the failing step says why."""
    current = current or sys.executable
    if candidates is None:
        local = os.environ.get("LOCALAPPDATA", "")
        candidates = sorted(glob.glob(os.path.join(local, "Python", "pythoncore-*", "python.exe")), reverse=True)
        candidates += [p for p in (shutil.which("python3"), shutil.which("python")) if p]
    for exe in [current] + [c for c in candidates if c != current]:
        try:
            if subprocess.run([exe, "-c", "import yaml"], capture_output=True, timeout=60).returncode == 0:
                return exe
        except (OSError, subprocess.SubprocessError):
            continue
    return None


def checks(root=ROOT):
    """The table. Order is the --jobs 1 order and the order results print in.

    Serial (parallel=False) steps read tree-wide state that another step could
    touch while it runs: the manifest check lists untracked files and reads the
    working copy and the index. A parallel run starts them first, alone, on the
    tree as you left it.
    """
    py = sys.executable
    pw = ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File"]

    def T(name, script, inputs=DERIVE, ci=True, slow=False):
        """A Python test in TESTS/: run here and by CI's contract step."""
        return Check(name, [py, "TESTS/" + script], ci=ci, inputs=inputs, slow=slow)

    return [
        Check("manifest matches the tree", [py, "TOOLS/verify_manifest.py"], parallel=False),
        # CI runs these three elsewhere: the docs gate in Test-Pack section 20,
        # versions in the version-consistency job, the manifest in its own job.
        Check("docs gate", [py, "TOOLS/verify_docs.py"]),
        Check("context budget", [py, "TOOLS/context_budget.py", "--check"], ci=True),
        Check("context budget selftest", [py, "TOOLS/context_budget.py", "--selftest"], ci=True),
        Check("refusal probe selftest", [py, "TOOLS/refusal_probe.py", "--selftest"], ci=True),
        Check("diagram check selftest",
              [py, "_CANONICAL-SKILLS/diagram-design/scripts/diagram_check.py", "--selftest"], ci=True),
        Check("version declarations agree", [py, ".github/scripts/check_versions.py"]),
        T("release contracts", "test_release_contract.py", inputs=None, slow=True),
        T("task controller", "test_task_state.py", ("STATE.md", "PLAN.md")),
        T("project map", "test_project_map_tool.py",
          ("PROJECT-MAP.md", "PROJECT-TEMPLATE/PROJECT-MAP.md")),
        T("lesson ledger", "test_lesson.py", ("LESSONS.md",)),
        T("provider routing safety", "test_provider_routing.py"),
        T("companion registry", "test_companion_registry.py"),
        T("apps and forges by name", "test_app_paths.py"),
        T("forge skills in every app", "test_owner_skills.py"),
        T("one command for the bundle tools", "test_uabs.py"),
        T("release backup folder", "test_release_backup.py"),
        T("Hermes tool servers on first use", "test_hermes_mcp_shim.py"),
        T("measured vision", "test_eyeproof.py", slow=True),
        T("3D assets from every side", "test_eyeproof_model.py", slow=True),
        T("Codex model roster", "test_codex_models.py"),
        T("Hermes memory", "test_hermes_memory.py"),
        T("skill listing scope", "test_skill_scope.py"),
        T("Hermes config no-op", "test_hermes_config_noop.py"),
        T("Hermes OpenRouter catalog hook", "test_hermes_openrouter_hook.py"),
        T("Codex config defaults", "test_codex_config_defaults.py",
          ("1-TAILORED-PROVIDER-TREES/Codex/COPY-TO-PROVIDER-HOME/config.toml",)),
        T("parallel skill sync", "test_sync_skills.py"),
        T("prompt mirrors", "test_prompt_mirrors.py"),
        T("instruction files", "test_instruction_files.py"),
        T("shared asset hub", "test_asset_hub.py"),
        T("clean install smoke", "test_clean_install_smoke.py"),
        T("retired skill pack cleanup", "test_retire_skill_packs.py"),
        T("skill routing", "test_skill_routing.py"),
        T("task routing", "test_task_route.py"),
        T("task router hook", "test_task_router_hook.py"),
        T("msix appdata redirect", "test_msix_redirect.py"),
        T("claude context audit", "test_claude_context_audit.py"),
        T("ponytail mode", "test_ponytail_mode.py"),
        T("ponytail integration", "test_ponytail_integration.py"),
        Check("hook selftests", [py, "TOOLS/hooks/precommit_check.py", "--selftest-all-hooks"], parallel=False),
        T("privacy boundary", "test_privacy_boundary.py", inputs=None),
        # CI's release contracts. The trunk flow pushes after this gate, so a
        # contract that only CI ran turned main red after a local PASS.
        T("workspace ownership", "test_workspace_ownership.py"),
        T("product delivery", "test_product_delivery.py"),
        T("release provenance", "test_release_provenance.py"),
        T("gateway guard lifecycle", "test_gateway_guard_lifecycle.py"),
        T("version bump", "test_version_bump.py"),
        T("skill-creator eval", "test_skill_creator_eval.py"),
        T("skill trigger parser", "test_skill_trigger_parser.py"),
        T("knowledge contract", "test_knowledge_contract.py"),
        T("shared shell config", "test_shared_shell.py"),
        T("Hermes bootstrap", "test_hermes_bootstrap.py"),
        T("AI attribution stripping", "test_ai_attribution.py"),
        T("which folder a command pushes from", "test_shell_walk.py"),
        T("MCP protocol framing", "test_mcp_protocol.py"),
        T("ponytail auto classifier", "test_ponytail_auto.py"),
        T("free game tools", "test_free_game_tools.py"),
        T("gate parity", "test_gate_parity.py", inputs=None),
        T("stop hook recursion guard", "test_stop_hook_guard.py"),
        T("pre-tool dispatch parity", "test_pre_tool_dispatch.py", ("TOOLS/hooks/**",)),
        T("Kimi hook wiring", "test_kimi_hooks.py", ("TOOLS/hooks/**",)),
        T("field reports", "test_field_report.py"),
        T("recent signal", "test_recent_signal.py"),
        T("machine locks", "test_machine_lock.py"),
        T("game engine runs", "test_engine_run.py"),
        T("pinned MCP builds", "test_pinned_mcp.py"),
        T("backup pruning", "test_prune_backups.py"),
        T("verify cache", "test_verify_cache.py"),
        T("repo inbox", "test_repo_inbox.py"),
        T("offline companion payload", "test_offline_companions.py"),
        T("Windows PowerShell 5.1 children", "test_winps51_children.py"),
        T("machine map forge lines", "test_machine_map_forges.py"),
        T("quality record", "test_quality_record.py"),
        T("catalog pin refresh", "test_catalog_refresh.py"),
        T("upstream watch", "test_upstream_watch.py"),
        T("third-party hook park", "test_park_hooks.py"),
        T("companion health", "test_companion_health.py"),
        # CI runs the pack gate one shard per Python and builds Core in its own steps.
        Check("pack gate", pw + ["TESTS/Test-Pack.ps1"], slow=True, shards=PACK_SHARDS),
        Check("Core artifact from its own tree", core_artifact, slow=True),
    ]


def steps(root=ROOT):
    """(name, command) pairs, for callers that only need the list."""
    return [(c.name, c.cmd) for c in checks(root)]


def core_artifact(root=ROOT):
    """CI's last pack-gate step: build Core, extract it, verify it from inside."""
    py = sys.executable
    logs = []

    def run(cmd, cwd):
        result = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, errors="replace",
                                stdin=subprocess.DEVNULL)
        logs.append(result.stdout + result.stderr)
        return result

    def done(result):
        return subprocess.CompletedProcess(result.args, result.returncode, "".join(logs), "")

    with tempfile.TemporaryDirectory(prefix="uabs-core-gate ") as td:
        out = Path(td)
        build = run([py, "TOOLS/build_release.py", "--root", ".", "--outdir", str(out), "--core-only"], root)
        if build.returncode != 0:
            return done(build)
        prefix = "Ultimate-AI-Starter-Bundle-" + (root / "VERSION.txt").read_text(encoding="utf-8-sig").strip()
        extract = out / "extracted-core"
        unzip = run([py, "-m", "zipfile", "-e", str(out / (prefix + "-Core.zip")), str(extract)], root)
        if unzip.returncode != 0:
            return done(unzip)
        top = extract / prefix
        return done(run([py, str(top / "TOOLS" / "verify_product.py")], top))


# ---------------------------------------------------------------- planning

def display(cmd):
    """A readable command line: the interpreter shows as `python`."""
    if callable(cmd):
        return "%s()" % cmd.__name__
    if isinstance(cmd, str):
        return cmd
    parts = ["python" if c == sys.executable else c for c in cmd]
    return " ".join('"%s"' % p if " " in p else p for p in parts)


def expand(table, jobs):
    """Sharded checks become one row per shard in a parallel run."""
    out = []
    for c in table:
        if c.shards and jobs > 1:
            for k in c.shards:
                out.append(replace(c, name="%s (shard %d of %d)" % (c.name, k, len(c.shards)),
                                   cmd=list(c.cmd) + ["-Shard", str(k)], shards=()))
        else:
            out.append(c)
    return out


def _git_lines(root, *args):
    out = subprocess.run(["git", "-C", str(root)] + list(args), capture_output=True)
    if out.returncode != 0:
        return None
    return [l for l in out.stdout.decode("utf-8", "replace").splitlines() if l.strip()]


def changed_files(root):
    """Tracked changes vs HEAD, staged changes and untracked files; None if unknown."""
    seen = set()
    for args in (("diff", "--name-only", "HEAD"), ("diff", "--cached", "--name-only"),
                 ("ls-files", "--others", "--exclude-standard")):
        lines = _git_lines(root, "-c", "core.quotepath=off", *args)
        if lines is None:
            return None
        seen.update(l.strip() for l in lines)
    return sorted(p for p in seen if not p.startswith(".uabs-cache/"))


def _top_entries(root):
    entries = {}
    for p in Path(root).iterdir():
        if p.name not in (".git",):
            entries[p.name] = p.is_dir()
    return entries


def _code_index(root):
    """basename -> repo path for tools and test helpers a test can name."""
    index = {}
    for folder in ("TOOLS", "TOOLS/hooks", "TESTS", ".github/scripts"):
        d = Path(root) / folder
        if d.is_dir():
            for p in d.iterdir():
                if p.name != "__pycache__":
                    index.setdefault(p.name, (folder + "/" + p.name, p.is_dir()))
    return index


def derived_inputs(root, script):
    """Paths a Python test can read, from its imports and string literals.

    Follows imports and named files into TOOLS/ transitively, so a test reruns
    when a helper its tool imports changes. A literal naming a top-level file
    or folder (`"BUNDLED-TOOLS"`, `"VERSION.txt"`) adds it; a bare `"TOOLS"` or
    `"TESTS"` does not, since every test names them to reach its own module.
    """
    tops, code = _top_entries(root), _code_index(root)
    patterns, todo, done = set(), [script], set()
    while todo:
        rel = todo.pop()
        if rel in done:
            continue
        done.add(rel)
        patterns.add(rel)
        try:
            tree = ast.parse((Path(root) / rel).read_text(encoding="utf-8-sig"))
        except (OSError, SyntaxError, ValueError):
            continue
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name.split(".")[0] + ".py" for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module.split(".")[0] + ".py"]
            elif isinstance(node, ast.Constant) and isinstance(node.value, str) and len(node.value) < 200:
                value = node.value.replace("\\", "/").strip("/")
                first = value.split("/")[0]
                if "/" in value and first in tops:
                    patterns.add(value if (Path(root) / value).is_file() else value + "/**")
                    if value.endswith(".py") and (Path(root) / value).is_file():
                        todo.append(value)
                    continue
                if value in tops and value not in ("TOOLS", "TESTS"):
                    patterns.add(value + "/**" if tops[value] else value)
                    continue
                names = [value]
            for name in names:
                hit = code.get(name)
                if hit:
                    path, is_dir = hit
                    if is_dir:
                        patterns.add(path + "/**")
                    else:
                        patterns.add(path)
                        if path.endswith(".py"):
                            todo.append(path)
    return patterns


def _match(path, patterns):
    for pat in patterns:
        if pat.endswith("/**"):
            base = pat[:-3]
            if path == base or path.startswith(base + "/"):
                return True
        elif fnmatch.fnmatchcase(path, pat):
            return True
    return False


def quick_select(root, plan, changed):
    """(run, skipped) for --quick; every skipped row says why."""
    if changed is None:
        return list(plan), [], "git could not list changes: running every check"
    if any(p in GATE_FILES for p in changed):
        return list(plan), [], "the gate itself changed: running every check"
    run, skipped = [], []
    for c in plan:
        if c.inputs is None:
            run.append(c)
            continue
        patterns = set(c.inputs)
        if isinstance(c.cmd, list) and len(c.cmd) > 1 and str(c.cmd[1]).endswith(".py"):
            patterns |= derived_inputs(root, c.cmd[1])
        if any(_match(p, patterns) for p in changed):
            run.append(c)
        else:
            skipped.append(c)
    return run, skipped, "%d changed file(s)" % len(changed)


def reuse_extra(root):
    """What the tree key cannot see but a check result depends on.

    Fetched companions (gitignored) changed a release-contract result on an
    identical tree: Forge 6.14.0 passed where 6.15.0 failed. The interpreter
    path and PowerShell's module path are folded in for the same reason.
    """
    def frame(value):
        data = os.fsencode(value)
        h.update(len(data).to_bytes(8, "big"))
        h.update(data)

    def walk_error(exc):
        raise exc

    h = hashlib.sha256()
    frame(sys.executable)
    frame(os.environ.get("PSModulePath", ""))
    root = Path(root)
    try:
        bundled = root / "BUNDLED-TOOLS"
        if bundled.is_symlink() or bundled.is_junction():
            return None
        for folder in ("offline", "cache"):
            directory = bundled / folder
            try:
                mode = directory.lstat().st_mode
            except FileNotFoundError:
                continue
            if not stat.S_ISDIR(mode) or directory.is_junction():
                return None
            for parent, dirs, files in directory.walk(on_error=walk_error):
                dirs.sort()
                if any((parent / name).is_junction() for name in dirs):
                    return None
                for name in sorted(files):
                    path = parent / name
                    if not stat.S_ISREG(path.lstat().st_mode):
                        return None
                    frame(path.relative_to(root).as_posix())
                    with path.open("rb") as fh:
                        h.update(hashlib.file_digest(fh, "sha256").digest())
    except OSError:
        return None
    return h.hexdigest()


# ---------------------------------------------------------------- running

@dataclass
class Row:
    index: int
    check: Check
    status: str = "pending"     # pending | pass | fail | reused | invalidated | skipped | not started
    exit: object = None
    seconds: float = 0.0
    log: object = None
    note: str = ""
    key: str = ""


def reuse_inputs(root):
    tree = verify_cache.tree_state(root)
    return (tree, reuse_extra(root) if tree is not None else None)


def cache_command(row):
    cmd = row.check.cmd
    return ["callable", cmd.__name__] if callable(cmd) else cmd


def finish_reuse(rows, root, before):
    """Refresh input fingerprints before recording or returning cached results."""
    if reuse_inputs(root) != before:
        note = "reuse inputs changed or became unreadable during the run; no PASS recorded"
        for row in rows:
            if row.status == "reused":
                row.status, row.exit, row.note = "invalidated", 1, note + "; run the check again"
        return 0, note
    recorded, note = 0, ""
    _, extra = before
    for row in rows:
        if row.status == "pass" and row.key:
            try:
                verify_cache.record(root, row.key, cache_command(row), row.seconds, "", extra, prune_after=False)
                recorded += 1
            except OSError as exc:
                note = f"reuse cache could not be written: {exc}"
                break
    if recorded:
        verify_cache.prune(root, verify_cache.DEFAULT_MAX_AGE_DAYS * 4)
    return recorded, note


def _slug(name):
    return re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-").lower()[:40]


def _tail(path, n):
    try:
        text = Path(path).read_bytes().decode("utf-8", "replace")
    except OSError:
        return []
    lines = [l.rstrip() for l in text.splitlines() if l.strip()]
    return lines[-n:] if n else lines


def _rmtree(path):
    """Delete a folder a test left behind, read-only Git objects included."""
    def writable_then_retry(func, p, _exc):
        try:
            os.chmod(p, stat.S_IWRITE)
            func(p)
        except OSError:
            pass
    shutil.rmtree(path, onexc=writable_then_retry)


def _prune_old_runs(keep_days=2.0):
    """Remove earlier log folders and step temp folders older than keep_days.

    The age limit keeps a gate running in another checkout safe.
    """
    cutoff = time.time() - keep_days * 86400
    temp = Path(tempfile.gettempdir())
    # `uabs-*` covers the log folders and every fixture a test or tool left in
    # the temp root when it was interrupted (485 entries had piled up).
    for p in list(temp.glob("uabs-*")) + [q for q in temp.glob("ug*") if re.fullmatch(r"ug[a-z0-9_]{8}", q.name)]:
        try:
            if p.stat().st_mtime >= cutoff:
                continue
            if p.is_dir():
                _rmtree(p)
            else:
                p.unlink()
        except OSError:
            pass


TIMEOUT_EXIT = 124
DEFAULT_STEP_TIMEOUT = 1200  # seconds; the slowest step runs ~5 min unsharded


def step_timeout():
    """Per-step wall limit: a child that blocks (a hidden dialog, a prompt that
    never gets input) must end as a failing step, never as a gate that waits
    forever with no output. UABS_GATE_STEP_TIMEOUT overrides it; 0 disables."""
    raw = os.environ.get("UABS_GATE_STEP_TIMEOUT", "").strip()
    try:
        value = float(raw) if raw else DEFAULT_STEP_TIMEOUT
    except ValueError:
        value = DEFAULT_STEP_TIMEOUT
    return value if value > 0 else None


def quiet_error_dialogs():
    """Windows: no critical-error, GP-fault or missing-file boxes in this process
    or the children it starts (they inherit the mode). A box nobody sees blocks
    its process until someone clicks it."""
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.kernel32.SetErrorMode(0x8003)
        except (OSError, AttributeError):
            pass


def _kill_tree(proc):
    """End a step and everything it started; a shell or PowerShell child's own
    children would otherwise keep the log handle open."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        proc.kill()
    try:
        proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        proc.kill()


def run_limited(cmd, cwd, fh, env, shell, limit):
    """Run cmd with output to fh; past `limit` seconds kill its tree, log the
    timeout and return TIMEOUT_EXIT."""
    proc = subprocess.Popen(cmd, cwd=str(cwd), stdout=fh, stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL, env=env, shell=shell)
    try:
        return proc.wait(timeout=limit)
    except subprocess.TimeoutExpired:
        _kill_tree(proc)
        fh.flush()
        fh.seek(0, os.SEEK_END)
        fh.write(("\nTIMEOUT: step still running after %d s; the gate ended it "
                  "(UABS_GATE_STEP_TIMEOUT sets the limit).\n" % limit).encode("utf-8"))
        return TIMEOUT_EXIT


def run_row(row, root, run_dir):
    """Run one check with its own log and temp folder; fill row in."""
    c = row.check
    row.log = run_dir / ("%02d-%s.log" % (row.index + 1, _slug(c.name)))
    # A short sibling of the system temp, not a subfolder of the log folder:
    # some fixtures sit near path-length caps (the machine map's 3000 chars).
    tmp = Path(tempfile.mkdtemp(prefix="ug"))
    env = os.environ.copy()
    env["TEMP"] = env["TMP"] = str(tmp)
    env["UABS_NO_SPAWN"] = "1"  # no check may start a scan of the real machine
    # Steps get their own lock directory: fixture locks (and any nested
    # gate invocation) must not contend with this gate's own lock.
    if "UABS_LOCK_DIR" not in env:
        env["UABS_LOCK_DIR"] = str(tmp / "locks")
    start = time.monotonic()
    try:
        if callable(c.cmd):
            result = c.cmd(root)
            row.log.write_text((result.stdout or "") + (result.stderr or ""), encoding="utf-8", errors="replace")
            code = result.returncode
        else:
            if not c.shell and Path(c.cmd[0]).name.lower() == "powershell.exe":
                # Python does not perform PowerShell 7's compatibility launch cleanup.
                # An inherited PS7 module path can shadow WinPS 5.1's standard modules
                # and make Get-FileHash disappear. Let the child build its own defaults.
                env = {k: v for k, v in env.items() if k.upper() != "PSMODULEPATH"}
            with open(row.log, "wb") as fh:
                code = run_limited(c.cmd, root, fh, env, c.shell, step_timeout())
    except Exception as exc:  # a launch failure is a failing step, not a crashed gate
        with open(row.log, "a", encoding="utf-8") as fh:
            fh.write("gate could not run this step: %r\n" % (exc,))
        code = 1
    row.seconds = time.monotonic() - start
    row.exit = code
    row.status = "pass" if code == 0 else "fail"
    _rmtree(tmp)


class Printer:
    """Prints finished rows in table order as soon as every earlier row is done."""

    def __init__(self, rows, quiet, full_failure_log):
        self.rows, self.quiet, self.full = rows, quiet, full_failure_log
        self.cursor = 0
        self.lock = threading.Lock()

    def flush(self, final=False):
        with self.lock:
            while self.cursor < len(self.rows):
                row = self.rows[self.cursor]
                if row.status == "pending":
                    if not final:
                        return
                    row.status = "not started"
                self.cursor += 1
                if not self.quiet:
                    self._print(row)

    def _print(self, row):
        name = row.check.name
        if row.status == "skipped":
            print("--  %s  (skipped: %s)" % (name, row.note), flush=True)
        elif row.status == "not started":
            print("--  %s  (not started: an earlier step failed)" % name, flush=True)
        elif row.status == "reused":
            print("==> %s  [reused]\n    %s" % (name, row.note), flush=True)
        elif row.status == "pass":
            tail = _tail(row.log, 1)
            print("==> %s  (%.1f s)" % (name, row.seconds) + ("\n    %s" % tail[0] if tail else ""), flush=True)
        else:
            print("==> %s  (%.1f s)  FAIL exit %s" % (name, row.seconds, row.exit), flush=True)
            print("\n".join(_tail(row.log, 0 if self.full else 40)), flush=True)


def execute(rows, root, jobs, printer, serial_last=False):
    """Run every pending row; no new start after the first failure."""
    run_dir = Path(tempfile.mkdtemp(prefix="uabs-gate-"))
    pending = [r for r in rows if r.status == "pending"]
    if jobs > 1:
        # Tree-wide serial steps first, alone; then long steps, so the pool
        # does not end with one long step running by itself. --quick runs the
        # serial ones last instead: mid-edit the manifest is usually stale,
        # and that one expected failure must not stop every test from running.
        first = (lambda r: not r.check.parallel) if serial_last else (lambda r: r.check.parallel)
        pending.sort(key=lambda r: (first(r), not r.check.slow, r.index))
    cond = threading.Condition()
    state = {"running": 0, "failed": False}

    def work(row):
        try:
            run_row(row, root, run_dir)
        finally:
            with cond:
                state["running"] -= 1
                if row.status == "fail":
                    state["failed"] = True
                cond.notify_all()
            printer.flush()

    for row in pending:
        with cond:
            limit = jobs if (row.check.parallel and jobs > 1) else 1
            # A serial step waits until nothing else runs.
            cond.wait_for(lambda: state["failed"] or state["running"] < limit)
            if state["failed"]:
                break
            state["running"] += 1
        threading.Thread(target=work, args=(row,), daemon=True).start()
        if limit == 1:
            with cond:
                cond.wait_for(lambda: state["running"] == 0)
    with cond:
        cond.wait_for(lambda: state["running"] == 0)
    printer.flush(final=True)
    return run_dir


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--list", action="store_true", help="show the steps and exit")
    ap.add_argument("--extra", action="append", default=[],
                    help="run this command after the listed steps; used to prove fail-fast")
    ap.add_argument("--jobs", type=int, default=min(8, os.cpu_count() or 2),
                    help="steps that may run side by side (1 = one at a time, in table order)")
    ap.add_argument("--json", action="store_true", help="print one JSON document on stdout and nothing else")
    ap.add_argument("--quick", action="store_true",
                    help="run only checks whose inputs changed vs HEAD plus the always-on ones; not a release proof")
    ap.add_argument("--reuse", action="store_true",
                    help="skip a step that passed with the same command on this identical tree; not a release proof")
    ap.add_argument("--max-age-days", type=float, default=verify_cache.DEFAULT_MAX_AGE_DAYS)
    ap.add_argument("--ci-contracts", action="store_true",
                    help="run the rows CI's Release contracts step owns; never reuses or skips")
    args = ap.parse_args(argv)
    if not args.list and os.environ.get("UABS_GATE_REEXEC") != "1":
        better = interpreter_with_yaml()
        if better and os.path.normcase(better) != os.path.normcase(sys.executable):
            print("release_gate: this python has no PyYAML; running under %s" % better, file=sys.stderr)
            env = dict(os.environ, UABS_GATE_REEXEC="1")
            return subprocess.run([better, os.path.abspath(__file__)] + (sys.argv[1:] if argv is None else list(argv)), env=env).returncode
    if args.ci_contracts and (args.quick or args.reuse):
        ap.error("--ci-contracts runs every contract fresh; it does not combine with --quick or --reuse")
    jobs = max(1, args.jobs)
    quiet_error_dialogs()

    table = checks(ROOT)
    if args.ci_contracts:
        table = [c for c in table if c.ci]
    if args.list:
        for c in table:
            flags = [f for f, on in (("serial", not c.parallel), ("ci", c.ci),
                                     ("always", c.inputs is None), ("shards", bool(c.shards))) if on]
            print("%-32s %s  [%s]" % (c.name, display(c.cmd), ", ".join(flags)))
        return 0

    lock_ok, lock_holder, lock_info = _acquire_gate_lock()
    if not lock_ok:
        busy = ("another release gate is already running (held by %s since %s); "
                "wait for it to finish instead of running two gates over one tree" % (
                    lock_info.get("holder", "unknown"), lock_info.get("since", "?")))
        if args.json:
            busy_doc = {"result": "FAIL", "mode": "busy", "release_proof": False,
                        "seconds": 0, "jobs": jobs, "logs": None, "checks": [],
                        "failures": [{"check": "release gate lock",
                                      "command": "machine_lock acquire release-gate", "exit": 3,
                                      "cause": busy, "log": None}],
                        "summary": busy}
            print(json.dumps(busy_doc, indent=2))
        else:
            print("release gate: " + busy, flush=True)
        return 3

    started = time.monotonic()
    plan = expand(table, jobs)
    plan += [Check("extra: %s" % cmd, cmd, parallel=False, shell=True) for cmd in args.extra]
    rows = [Row(i, c) for i, c in enumerate(plan)]
    note = ""
    if args.quick:
        run, skipped, note = quick_select(ROOT, plan, changed_files(ROOT))
        names = {c.name for c in skipped}
        for row in rows:
            if row.check.name in names:
                row.status, row.note = "skipped", "no declared input changed"

    fingerprints = None
    reuse_note = ""
    if args.reuse:
        tree, extra = reuse_inputs(ROOT)
        if tree is None or extra is None:
            reuse_note = "reuse unavailable: inputs could not be fingerprinted"
        else:
            fingerprints = (tree, extra)
            for row in rows:
                if row.status != "pending":
                    continue
                command = cache_command(row)
                row.key = verify_cache.make_key(tree, command, "", extra)
                hit = verify_cache.lookup(ROOT, row.key, args.max_age_days, command=command, extra=extra)
                if hit:
                    row.status, row.exit, row.note = "reused", 0, verify_cache.reused_line(hit)

    if not args.json:
        mode = ["CI contracts" if args.ci_contracts else "release gate"]
        if args.quick:
            mode.append("quick (%s)" % note)
        if args.reuse:
            mode.append(reuse_note or "reuse")
        print("%s: %d steps, jobs %d" % ("; ".join(mode), len(rows), jobs), flush=True)

    _prune_old_runs()
    printer = Printer(rows, quiet=args.json, full_failure_log=args.ci_contracts)
    run_dir = execute(rows, ROOT, jobs, printer, serial_last=args.quick)

    recorded = 0
    if fingerprints is not None:
        recorded, reuse_note = finish_reuse(rows, ROOT, fingerprints)
        if reuse_note and not args.json:
            print(reuse_note, flush=True)

    seconds = time.monotonic() - started
    failures = [r for r in rows if r.status in ("fail", "invalidated")]
    first = failures[0] if failures else None
    count = len(table) + len(args.extra)   # table rows: the same for every --jobs
    ran = [r for r in rows if r.status in ("pass", "fail")]
    reused = [r for r in rows if r.status == "reused"]
    skipped = [r for r in rows if r.status == "skipped"]
    not_started = [r for r in rows if r.status == "not started"]

    if first is None:
        verdict = "PASS"
    elif first.check.shell:
        verdict = "FAIL at extra step (exit %d)" % first.exit
    else:
        verdict = "FAIL at '%s' (exit %d)" % (first.check.name, first.exit)
    if args.quick:
        last = "QUICK RUN: %s (%d of %d steps run, %d skipped%s; not a release proof)" % (
            verdict, len(ran), len(rows), len(skipped), ", %d reused" % len(reused) if args.reuse else "")
    elif args.reuse:
        last = "REUSE RUN: %s (%d checks, %d reused; not a release proof)" % (verdict, count, len(reused))
    elif args.ci_contracts:
        last = "CI CONTRACTS: %s (%d checks)" % (verdict, count)
    else:
        last = "RELEASE GATE: PASS (%d checks)" % count if first is None else "RELEASE GATE: " + verdict

    def failure(row):
        cause = _tail(row.log, 1) if row.log is not None else []
        return {"check": row.check.name, "command": display(row.check.cmd), "exit": row.exit,
                "cause": cause[0] if cause else row.note or "(no output)",
                "log": str(row.log) if row.log else None}

    if args.json:
        doc = {"result": "PASS" if first is None else "FAIL",
               "mode": "ci-contracts" if args.ci_contracts else
                       "+".join(m for m, on in (("quick", args.quick), ("reuse", args.reuse)) if on) or "release",
               "release_proof": not (args.quick or args.reuse or args.ci_contracts),
               "seconds": round(seconds, 2), "jobs": jobs, "logs": str(run_dir),
               "checks": [{"name": r.check.name, "status": r.status, "seconds": round(r.seconds, 2),
                           "exit": r.exit, "reused": r.status == "reused",
                           "log": str(r.log) if r.log else None} for r in rows],
               "failures": [failure(r) for r in failures],
               "summary": last}
        if reuse_note:
            doc["reuse_note"] = reuse_note
        print(json.dumps(doc, indent=2))
        _release_gate_lock(lock_holder)
        return first.exit if first else 0

    timed = sorted((r for r in rows if r.status in ("pass", "fail")), key=lambda r: -r.seconds)[:5]
    print("\n%d run, %d reused, %d skipped, %d not started in %.1f s (jobs %d); logs: %s" % (
        len(ran), len(reused), len(skipped), len(not_started), seconds, jobs, run_dir))
    if timed:
        print("slowest: " + ", ".join("%s %.1f s" % (r.check.name, r.seconds) for r in timed))
    if recorded:
        print("recorded %d PASS for --reuse" % recorded)
    if failures:
        print("failures:")
        for r in failures:
            f = failure(r)
            print("  - check: %s\n    command: %s\n    cause: %s\n    log: %s" % (
                f["check"], f["command"], f["cause"], f["log"]))
    else:
        print("failures: none")
    print(last, flush=True)
    _release_gate_lock(lock_holder)
    return first.exit if first else 0


if __name__ == "__main__":
    sys.exit(main())
