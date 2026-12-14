"""Read a project's PLAN.md and STATE.md and answer "what next" without a model.

Deterministic only: parses the task table, computes the dependency-ready next
task, finds cycles and duplicate IDs, compares the recorded SHA with the real
repository, and flags tasks claimed complete whose verification is not recorded.

Verification convention in the `Verify` column:
  `file:<path>` or a bare path -> the controller checks the file exists
  `cmd:<command>`              -> never executed; the task counts as unverified
                                  until `Evidence` records the result
An empty value, `-`, or a command with no recorded pass means unverified.

    python TOOLS/task_state.py next      [--root DIR]
    python TOOLS/task_state.py status    [--root DIR]
    python TOOLS/task_state.py resume    [--root DIR] [--fix]
    python TOOLS/task_state.py handoff   [--root DIR] [--json]

Exit codes: 0 ok, 1 the project needs repair (cycle, invalid dependency,
contradictory or unverified state), 2 no PLAN.md.
"""

import argparse
import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

STATUSES = {"pending", "active", "complete", "failed", "blocked", "superseded"}
# Only a completed task satisfies a dependency. A superseded task is retired, not
# done: its dependents must be repointed at whatever replaced it.
SATISFIES = {"complete"}
# Evidence is a record, not prose. `cmd:<command> @ <sha> exit=<n>` is the only
# form this tool can re-check. `verified@<sha>` only reports a claim.
RECORD = re.compile(r"(?i)^cmd:(?P<cmd>.+?)\s+@\s*(?P<sha>[0-9a-f]{7,40})\s+exit=(?P<code>\d+)$")
REPORTED = re.compile(r"(?i)^verified@(?P<sha>[0-9a-f]{7,40})$")
FAIL_WORDS = re.compile(r"(?i)(^|\W)(fail|failed|failure|not verified|unverified|broken)($|\W)")


class Task:
    __slots__ = ("tid", "text", "status", "deps", "verify", "evidence")

    def __init__(self, tid, text, status, deps, verify, evidence):
        self.tid, self.text, self.status = tid, text, status
        self.deps, self.verify, self.evidence = deps, verify, evidence


def _replace(src, dst, attempts=6):
    """os.replace with a short retry.

    On Windows a virus scanner or the search indexer can hold a just-written file
    open for a moment, and the rename then fails with PermissionError although
    nothing is wrong. Retrying keeps the write atomic; the last error still raises.
    """
    import time as _time
    for attempt in range(attempts):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if attempt == attempts - 1:
                raise
            _time.sleep(0.05 * (2 ** attempt))


def split_row(line):
    """Split a Markdown table row and decode its escaped cell delimiters."""
    line = line.strip().removeprefix("|")
    parts = re.split(r"(?<!\\)((?:\\\\)*)\|", line)
    cells = [prefix + slashes for prefix, slashes in zip(parts[::2], parts[1::2])]
    if parts[-1].strip() or not cells:
        cells.append(parts[-1])
    return [unwrap_code(re.sub(r"(?<!\\)((?:\\\\)*)\\\|", r"\1|", cell.strip()))
            for cell in cells]


def unwrap_code(value):
    """Remove a Markdown code span around the entire cell or target."""
    match = re.fullmatch(r"(`+)(?!`)(.*?)(?<!`)\1", value)
    if match:
        body = match.group(2)
        if all(len(run) != len(match.group(1)) for run in re.findall(r"`+", body)):
            return body.strip()
    return value


STATE_FIELD = re.compile(r"^([A-Z][A-Z ]+):\s*(.*)$")
GOAL_BOUNDARY = re.compile(
    r"^(?:[#>|<]|```|~~~|\[[^]]+\]:|[-+*]\s|\d+[.)]\s|"
    r"(?:[-*_]\s*){3,}$|[=-]+$|[A-Za-z][\w -]*:(?:\s|$))"
)
TABLE_RULE = re.compile(r"^[\s:|-]+$")


def wrapped_goal(lines, start, first):
    """Read adjacent prose lines, stopping at the next field or Markdown block."""
    parts = [first] if first else []
    for index in range(start + 1, len(lines)):
        line = lines[index]
        stripped = line.strip()
        if (not stripped or line.startswith(("    ", "\t")) or
                STATE_FIELD.match(stripped) or GOAL_BOUNDARY.match(stripped)):
            break
        following = lines[index + 1].strip() if index + 1 < len(lines) else ""
        if re.fullmatch(r"[=-]+", following) or ("|" in stripped and TABLE_RULE.fullmatch(following)):
            break
        parts.append(stripped)
    return " ".join(parts)


def parse_plan(path):
    """Return (goal, tasks, errors). Any markdown table with ID+Status columns counts."""
    rows = path.read_text(encoding="utf-8-sig").splitlines()
    goal = next((wrapped_goal(rows, index, line.partition(":")[2].strip())
                 for index, line in enumerate(rows) if line.lower().startswith("goal:")), "")
    errors, tasks = [], []
    i = 0
    while i < len(rows):
        line = rows[i]
        if line.strip().startswith("|") and i + 1 < len(rows) and re.match(r"^\s*\|[\s:|-]+\|\s*$", rows[i + 1]):
            header = [c.lower() for c in split_row(line)]
            if "id" in header and "status" in header:
                col = {name: header.index(name) for name in header}
                j = i + 2
                while j < len(rows) and rows[j].strip().startswith("|"):
                    cells = split_row(rows[j])
                    if len(cells) > len(header):
                        errors.append("row %d has extra cells - escape pipes inside cells" % (j + 1))
                    get = lambda n: cells[col[n]] if n in col and col[n] < len(cells) else ""
                    tid, status = get("id"), (get("status") or "pending").lower()
                    deps = [d.strip() for d in re.split(r"[,;]", get("depends on"))
                            if d.strip() not in ("", "-", "\u2013")]
                    if not tid:
                        errors.append("row %d has no task ID" % (j + 1))
                    else:
                        tasks.append(Task(tid, get("task"), status, deps, get("verify"), get("evidence")))
                        if status not in STATUSES:
                            errors.append("%s: unknown status %r" % (tid, status))
                    j += 1
                i = j
                continue
        i += 1
    ids = Counter(t.tid for t in tasks)
    for dup in sorted(tid for tid, count in ids.items() if count > 1):
        errors.append("duplicate task ID %s" % dup)
    for t in tasks:
        for dep in t.deps:
            if dep not in ids:
                errors.append("%s depends on unknown task %s" % (t.tid, dep))
    return goal, tasks, errors


def find_cycle(tasks):
    graph = {t.tid: t.deps for t in tasks}
    visited = set()
    for node in graph:
        if node in visited:
            continue
        active, stack = {node}, [(node, iter(graph[node]))]
        while stack:
            current, dependencies = stack[-1]
            dependency = next(dependencies, None)
            if dependency is None:
                active.remove(current)
                visited.add(current)
                stack.pop()
            elif dependency in active:
                cycle = [entry[0] for entry in stack]
                return cycle[cycle.index(dependency):] + [dependency]
            elif dependency in graph and dependency not in visited:
                active.add(dependency)
                stack.append((dependency, iter(graph[dependency])))
    return None


def plan_problems(tasks, errors):
    """One validation path: every command reports the same structural verdict."""
    problems = []
    cycle = find_cycle(tasks)
    if cycle:
        problems.append("dependency cycle: %s" % " -> ".join(cycle))
    problems.extend(errors)
    return problems


def parse_state(path):
    fields = {}
    if path.exists():
        lines = path.read_text(encoding="utf-8-sig").splitlines()
        for index, line in enumerate(lines):
            m = STATE_FIELD.match(line.strip())
            if m:
                key, value = m.group(1).strip(), m.group(2).strip()
                fields[key] = wrapped_goal(lines, index, value) if key == "GOAL" else value
    return fields


def git_sha(root):
    try:
        out = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"],
                             capture_output=True, text=True, timeout=10)
        return out.stdout.strip() if out.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


# Progress records, never product: a commit touching only these cannot change
# what a recorded command verified.
RECORD_FILES = {"plan.md", "state.md", "quality.md", "changelog.md", "workspace_ownership.md", "manifest.json"}


def records_only_since(root, sha):
    """True when `sha` is an ancestor of HEAD and every file changed since is a record."""
    if not re.fullmatch(r"[0-9a-f]{7,64}", sha, flags=re.I):
        return False
    try:
        anc = subprocess.run(["git", "-C", str(root), "merge-base", "--is-ancestor", sha, "HEAD"],
                             capture_output=True, text=True, timeout=10)
        if anc.returncode != 0:
            return False
        out = subprocess.run(["git", "-C", str(root), "diff", "--name-only", sha, "HEAD"],
                             capture_output=True, text=True, timeout=10)
        # `git diff` names paths from the repository top; the project may sit below it.
        pre = subprocess.run(["git", "-C", str(root), "rev-parse", "--show-prefix"],
                             capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return False
    if out.returncode != 0 or pre.returncode != 0:
        return False
    prefix = pre.stdout.strip().lower()
    # Only the project's own root-level records count; src/plan.md is source.
    allowed = {prefix + name for name in RECORD_FILES}
    changed = [line.strip() for line in out.stdout.splitlines() if line.strip()]
    return all(name.lower() in allowed for name in changed)


def verify_of(task):
    """(kind, value): file, cmd, ambiguous or none. Never a shell call.

    A bare value is a path only when it cannot be a command; anything with a
    space or a shell character must be declared, so nothing is guessed.
    """
    raw = (task.verify or "").strip()
    if raw in ("", "-", "–"):
        return "none", ""
    low = raw.lower()
    if low in ("cmd:", "file:"):
        return "none", ""
    if low.startswith("cmd:"):
        return "cmd", unwrap_code(raw[4:].strip())
    if low.startswith("file:"):
        return "file", unwrap_code(raw[5:].strip())
    if re.search(r"[\s|&;<>$`\"']", raw):
        return "ambiguous", raw
    return "file", raw


def _result_part(cell, kind, value):
    """The part of an evidence cell that states a result, without the command text.

    `cmd:python check.py --broken-links @ abc1234 exit=0` must not read as a
    failure because the command itself contains the word "broken".
    """
    record = RECORD.match(cell)
    if record:
        return "exit=%s" % record.group("code")
    if kind == "cmd" and value and cell.lower().startswith("cmd:"):
        rest = cell[4:].strip()
        if rest.startswith(value.strip()):
            return rest[len(value.strip()):]
    return cell


def evidence_state(task, root, head):
    """(verified, note). True only for a check this tool can repeat itself."""
    if task.status != "complete":
        return True, ""
    kind, value = verify_of(task)
    cell = (task.evidence or "").strip()
    if kind == "none":
        return False, "no verification recorded"
    if kind == "ambiguous":
        return False, "Verify is ambiguous (%s) - use file:<path> or cmd:<command>" % value
    if FAIL_WORDS.search(_result_part(cell, kind, value)):
        return False, "evidence records a failure (%s)" % cell[:60]
    if kind == "file":
        if not (root / value).exists():
            return False, "artifact missing (%s)" % value
        return True, "artifact exists; contents not checked"
    record = RECORD.match(cell)
    if record:
        if record.group("cmd").strip() != value.strip():
            return False, "evidence names a different command (%s)" % record.group("cmd").strip()[:50]
        if int(record.group("code")) != 0:
            return False, "recorded exit=%s" % record.group("code")
        sha = record.group("sha")
        if head and not head.startswith(sha):
            # Committing the PLAN.md row that records the evidence moves HEAD past
            # the evidence SHA by construction; demanding equality made every
            # committed record stale. Commits that touch only progress records
            # leave the verified source unchanged, so the evidence still holds.
            if not records_only_since(root, sha):
                return False, "stale evidence @%s (HEAD is %s)" % (sha[:12], head[:12])
            return True, "command exit=0 @%s (later commits touch only records)" % sha[:12]
        return True, "command exit=0 @%s" % sha[:12]
    if cell in ("", "-", "–"):
        return False, "no verification recorded"
    reported = REPORTED.match(cell)
    if reported:
        return False, "reported only (verified@%s) - rerun and record cmd:%s @ <sha> exit=0" % (
            reported.group("sha")[:12], value[:40])
    return False, "evidence is not a record (%s) - expected cmd:<command> @ <sha> exit=0" % (cell[:50] or "empty")


def actionable(tasks):
    done = {t.tid for t in tasks if t.status in SATISFIES}
    ready = [t for t in tasks if t.status in ("pending", "active")
             and all(d in done for d in t.deps)]
    ready.sort(key=lambda t: t.status != "active")  # an active task wins over a pending one
    blocked = [t for t in tasks if t.status in ("pending", "active")
               and any(d not in done for d in t.deps)]
    return ready, blocked


def superseded_deps(tasks):
    sup = {t.tid for t in tasks if t.status == "superseded"}
    return ["%s depends on superseded %s - repoint it or complete the replacement"
            % (t.tid, d) for t in tasks if t.status in ("pending", "active")
            for d in t.deps if d in sup]


def current_task_problem(tasks, state, next_task):
    current = state.get("CURRENT TASK")
    if not current:
        return None
    if not any(t.tid == current for t in tasks):
        return "STATE.md names a task that is not in PLAN.md: %s" % current
    if next_task and current != next_task.tid:
        return "STATE.md current task %s, plan says %s" % (current, next_task.tid)
    return None


def state_sha_problem(root, recorded, head):
    if not recorded or not head:
        return None
    if not re.fullmatch(r"[0-9a-fA-F]{7,%d}" % len(head), recorded):
        return "STATE.md SHA is not a valid commit hash or abbreviation"
    revision = recorded.lower()
    # The commit that records progress advances HEAD. Records-only commits
    # preserve the source verified at the earlier SHA.
    if head.startswith(revision) or records_only_since(root, revision):
        return None
    length = 12 if head.startswith(revision[:7]) else 7
    return "STATE.md SHA %s is behind %s" % (recorded[:length], head[:length])


def findings(root, tasks, problems, state=None, sha=None):
    """Collect diagnostics and the task IDs whose evidence did not pass."""
    diagnostics, unverified = [], set()
    for t in tasks:
        ok, note = evidence_state(t, root, sha or "")
        if not ok:
            unverified.add(t.tid)
            diagnostics.append("problem: %s complete but unverified - %s" % (t.tid, note))
    diagnostics.extend("problem: " + p for p in problems + superseded_deps(tasks))
    sha_problem = state_sha_problem(root, (state or {}).get("SHA"), sha)
    if sha_problem:
        diagnostics.append("problem: " + sha_problem)
    return diagnostics, unverified


def report(root, tasks, problems, state=None, sha=None):
    diagnostics, _ = findings(root, tasks, problems, state, sha)
    for diagnostic in diagnostics:
        print(diagnostic)
    return int(bool(diagnostics))


def load(root):
    plan = root / "PLAN.md"
    if not plan.exists():
        print("no PLAN.md in %s" % root)
        return None
    return parse_plan(plan)


def cmd_status(root):
    loaded = load(root)
    if not loaded:
        return 2
    goal, tasks, errors = loaded
    problems = plan_problems(tasks, errors)
    state = parse_state(root / "STATE.md")
    counts = {}
    for t in tasks:
        counts[t.status] = counts.get(t.status, 0) + 1
    print("goal: %s" % (goal or "(none recorded)"))
    print("tasks: %d  %s" % (len(tasks), "  ".join("%s=%d" % kv for kv in sorted(counts.items()))))
    ready, blocked = actionable(tasks)
    print("next: %s" % (ready[0].tid + " " + ready[0].text if ready else "(nothing actionable)"))
    print("blocked: %s" % (", ".join(t.tid for t in blocked) or "none"))
    if state.get("CURRENT TASK"):
        print("state current task: %s" % state["CURRENT TASK"])
    if state.get("NEXT ACTION"):
        print("state next action: %s" % state["NEXT ACTION"])
    # "Complete" is not "good": show the quality record beside the plan. It is
    # informational here and never changes this command's exit code.
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import quality_record
        print(quality_record.status_line(root))
    except Exception:
        pass
    return report(root, tasks, problems, state, git_sha(root))


def cmd_next(root):
    loaded = load(root)
    if not loaded:
        return 2
    _goal, tasks, errors = loaded
    problems = plan_problems(tasks, errors)
    ready, blocked = actionable(tasks)
    if ready:
        task = ready[0]
        kind, value = verify_of(task)
        print("%s  %s" % (task.tid, task.text))
        print("  status: %s" % task.status)
        print("  verify: %s%s" % (value or "(none recorded)",
                                  " [file]" if kind == "file" else " [run it]" if kind == "cmd" else ""))
        print("  evidence: %s" % (task.evidence or "(none recorded)"))
        if blocked:
            print("  waiting behind: %s" % ", ".join(t.tid for t in blocked))
    else:
        print("nothing actionable; %d blocked or unfinished" % len(blocked))
    return report(root, tasks, problems, parse_state(root / "STATE.md"), git_sha(root))


def desired_state(text, task, sha):
    """Return (new_text, changed_keys, missing_keys). Never touches unrelated lines."""
    changed, missing, updates = [], [], {}
    eol = "\r\n" if "\r\n" in text else "\n"   # keep the file's own line ending
    if task:
        updates["CURRENT TASK"] = task.tid
        updates["NEXT ACTION"] = (task.verify or task.text or "").strip() or "-"
    if sha:
        updates["SHA"] = sha[:12]
    for key, value in updates.items():
        # [^\r\n]* rather than .*$ so a CRLF line keeps its \r.
        pattern = re.compile(r"(?m)^%s:[^\r\n]*" % re.escape(key))
        if pattern.search(text):
            # Verification paths/commands are literal text, not regex replacement
            # templates: Windows backslashes can otherwise crash or become tabs.
            new = pattern.sub(lambda _match: "%s: %s" % (key, value), text, count=1)
            if new != text:
                changed.append(key)
            text = new
        else:
            text = text.rstrip("\r\n") + "%s%s: %s%s" % (eol, key, value, eol)
            changed.append(key)
            missing.append(key)
    return text, changed, missing


def cmd_resume(root, fix=False):
    """Reconcile STATE.md with the plan and the repository; --fix writes only real changes."""
    loaded = load(root)
    if not loaded:
        return 2
    _goal, tasks, errors = loaded
    structural = plan_problems(tasks, errors)
    problems = list(structural)
    state_path = root / "STATE.md"
    state = parse_state(state_path)
    sha = git_sha(root)
    ready, _blocked = actionable(tasks)
    next_task = ready[0] if ready else None

    task_problem = current_task_problem(tasks, state, next_task)
    if task_problem:
        problems.append(task_problem)

    if fix and structural:
        print("plan is invalid; STATE.md left untouched until it is repaired")
    elif fix:
        if not state_path.exists():
            print("no STATE.md to repair in %s" % root)
        else:
            raw = state_path.read_bytes()
            bom = raw.startswith(b"\xef\xbb\xbf")
            # Decode without newline translation so the file's EOL survives the repair.
            original = raw.decode("utf-8-sig")
            record_sha = sha
            recorded = state.get("SHA") or ""
            if (sha and recorded and not sha.startswith(recorded.lower()) and
                    state_sha_problem(root, recorded, sha) is None):
                # Only records changed since the recorded SHA (typically the commit of
                # this STATE.md): it is still current, so rewriting it would never converge.
                record_sha = ""
            updated, changed, missing = desired_state(original, next_task, record_sha)
            if updated != original:
                tmp = state_path.with_suffix(".md.tmp")
                tmp.write_bytes((b"\xef\xbb\xbf" if bom else b"") + updated.encode("utf-8"))
                _replace(tmp, state_path)
                print("STATE.md updated: %s" % ", ".join(changed))
                if missing:
                    print("STATE.md was missing: %s (added)" % ", ".join(missing))
            else:
                print("STATE.md already correct; nothing written")

    code = report(root, tasks, problems, state, sha)
    if next_task:
        print("resume at: %s %s" % (next_task.tid, next_task.text))
        print("verify with: %s" % (next_task.verify or "(none recorded)"))
    return code


def cmd_handoff(root):
    loaded = load(root)
    if not loaded:
        return 2
    goal, tasks, errors = loaded
    problems = plan_problems(tasks, errors)
    state = parse_state(root / "STATE.md")
    sha = git_sha(root)
    ready, blocked = actionable(tasks)
    task = ready[0] if ready else None
    print("## Handoff")
    print()
    print("Goal: %s" % (state.get("GOAL") or goal or "(not recorded)"))
    print("Repo: %s" % (sha[:12] if sha else "(not a git repository)"))
    if task:
        print("Next task: %s - %s" % (task.tid, task.text))
        print("Verify: %s" % (task.verify or "(none recorded)"))
    else:
        print("Next task: none actionable")
    if blocked:
        print("Blocked: %s" % ", ".join("%s (needs %s)" % (t.tid, ",".join(t.deps)) for t in blocked))
    for key in ("BLOCKERS", "LAST VERIFIED"):
        if state.get(key):
            print("%s: %s" % (key.title(), state[key]))
    return report(root, tasks, problems, state, sha)


def verified_dependencies(tasks, unverified):
    """A completed task only satisfies a dependency when its prerequisites do too."""
    available = {t.tid for t in tasks if t.status in SATISFIES} - unverified
    dependents = {}
    for task in tasks:
        if task.tid in available:
            for dependency in task.deps:
                dependents.setdefault(dependency, []).append(task.tid)
    unavailable = [t.tid for t in tasks if t.tid not in available]
    while unavailable:
        for dependent in dependents.get(unavailable.pop(), ()):
            if dependent in available:
                available.remove(dependent)
                unavailable.append(dependent)
    return available


def compact_json(value):
    return json.dumps(value, ensure_ascii=True, separators=(",", ":"))


def handoff_data(root):
    """Build one bounded record from the two progress files and Git HEAD."""
    plan, state_path = root / "PLAN.md", root / "STATE.md"
    truncated = []

    # Payload caps total 3,328 bytes. The fixed fields, counts and CRLF fit
    # within the remaining space in the 4,096-byte wire format.
    def bounded(value, limit, field, *, whole=False):
        # Charge the exact serialized size. One non-BMP code point costs 12 bytes.
        if len(value) <= limit and len(compact_json(value)) <= limit:
            return value
        truncated.append(field)
        if whole:
            return None
        low, high = 0, min(len(value), limit)
        while low < high:
            mid = (low + high + 1) // 2
            if len(compact_json(value[:mid])) <= limit:
                low = mid
            else:
                high = mid - 1
        return value[:low]

    sha = git_sha(root)
    state, goal, tasks, ready, blocked = {}, "", [], [], []
    if not plan.is_file():
        code, verdict, diagnostics = 2, "missing_plan", ["no PLAN.md"]
    else:
        try:
            goal, tasks, errors = parse_plan(plan)
            state = parse_state(state_path)
        except (OSError, UnicodeError) as exc:
            code, verdict = 1, "repair"
            diagnostics = ["cannot read PLAN.md or STATE.md (%s)" % type(exc).__name__]
        else:
            structural = plan_problems(tasks, errors)
            problems = list(structural)
            if state.get("CURRENT TASK"):
                scheduled, _ = actionable(tasks)
                task_problem = current_task_problem(tasks, state, scheduled[0] if scheduled else None)
                if task_problem:
                    problems.append(task_problem)
            diagnostics, unverified = findings(root, tasks, problems, state, sha)
            dependencies = verified_dependencies(tasks, unverified) if not structural else set()
            for task in tasks:
                if task.status in ("pending", "active"):
                    if not structural and all(d in dependencies for d in task.deps):
                        ready.append(task)
                    else:
                        blocked.append(task)
                elif task.status == "blocked":
                    blocked.append(task)
            ready.sort(key=lambda task: task.status != "active")
            code, verdict = (1, "repair") if diagnostics else (0, "ok")

    next_task = None
    if ready:
        task = ready[0]
        task_id = bounded(task.tid, 128, "next.id", whole=True)
        if task_id is not None:
            kind, value = verify_of(task)
            next_task = {"id": task_id, "text": bounded(task.text, 576, "next.text"),
                         "status": task.status,
                         "verify": {"kind": kind, "value": bounded(
                             value, 832, "next.verify.value", whole=True) if value else None}}
    blocked_ids = [bounded(task.tid, 96, "blocked", whole=True) for task in blocked[:4]]
    diagnostic_sample = [bounded(msg, 176, "diagnostics") for msg in diagnostics[:4]]
    if len(blocked) > len(blocked_ids):
        truncated.append("blocked")
    if len(diagnostics) > len(diagnostic_sample):
        truncated.append("diagnostics")
    return code, {
        "schema": 1,
        "head": sha or None,
        "verdict": verdict,
        "goal": bounded(state.get("GOAL") or goal, 384, "goal"),
        "next": next_task,
        "counts": {"tasks": len(tasks), "ready": len(ready), "blocked": len(blocked)},
        "blocked": [tid for tid in blocked_ids if tid is not None],
        "blockers": bounded(state.get("BLOCKERS", ""), 192, "blockers"),
        "last_verified": bounded(state.get("LAST VERIFIED", ""), 128, "last_verified"),
        "diagnostics": diagnostic_sample,
        "diagnostics_omitted": len(diagnostics) - len(diagnostic_sample),
        "source": {"plan": "PLAN.md" if plan.is_file() else None,
                   "state": "STATE.md" if state_path.is_file() else None,
                   "goal": "STATE.md" if state.get("GOAL") else "PLAN.md" if goal else None},
        "truncated": sorted(set(truncated)),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="read PLAN.md and STATE.md without a model")
    ap.add_argument("command", choices=["next", "status", "resume", "handoff"])
    ap.add_argument("--root", default=".", help="project root (default: current directory)")
    ap.add_argument("--fix", action="store_true", help="resume: write STATE.md fields when they differ")
    ap.add_argument("--json", action="store_true", help="handoff: bounded JSON with typed verification")
    args = ap.parse_args(argv)
    if args.json and args.command != "handoff":
        ap.error("--json requires handoff")
    root = Path(args.root).resolve()
    if args.json:
        code, data = handoff_data(root)
        print(compact_json(data))
        return code
    if args.command == "resume":
        return cmd_resume(root, fix=args.fix)
    return {"next": cmd_next, "status": cmd_status, "handoff": cmd_handoff}[args.command](root)


if __name__ == "__main__":
    sys.exit(main())
