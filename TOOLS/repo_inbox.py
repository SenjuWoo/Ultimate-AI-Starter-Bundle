"""What is waiting on a project's GitHub repository, read in one call.

Before an agent works in a project with a GitHub remote it should know what is
open there: issues, pull requests, security alerts and a red default branch.
This reads all of it through the authenticated `gh` CLI and changes nothing.

    python TOOLS/repo_inbox.py                      # origin of the current folder, table
    python TOOLS/repo_inbox.py --root PROJECT --json
    python TOOLS/repo_inbox.py --repo owner/name --json --max 30

Exit codes: 0 nothing needs attention (also when there is no GitHub remote),
1 something needs attention, 2 could not determine (gh missing, not signed in,
network, timeout, unknown repository). The reason goes to stderr and `notes`.

Read-only by construction: the only gh calls are a GraphQL query, `run list`
and alert counts. No token is read, printed or stored; gh holds it. Issue and
pull-request bodies are never fetched, secret values are never fetched
(`hide_secret=true` and only a count leaves gh), and titles are untrusted text,
so control and format characters are stripped and the length is capped.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import unicodedata
from datetime import datetime, timezone

EXAMPLE = "python TOOLS/repo_inbox.py --repo owner/name --json"
TIMEOUT = 60
WRITE_LEVELS = {"ADMIN", "MAINTAIN", "WRITE"}
RED = {"failure", "timed_out", "startup_failure"}
REPO_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/[A-Za-z0-9._-]{1,100}$")
# https://[user[:token]@]github.com/owner/name[.git], ssh://git@github.com[:port]/owner/name,
# git@github.com:owner/name. Only owner/name is kept; credentials in a URL are never echoed.
REMOTE_RE = re.compile(
    r"^(?:(?:https?|ssh|git)://(?:[^@/]+@)?github\.com(?::\d+)?/|[^@/\s]+@github\.com:)"
    r"(?P<owner>[A-Za-z0-9-]+)/(?P<name>[A-Za-z0-9._-]+?)(?:\.git)?/?$", re.I)

QUERY = """
query($owner: String!, $name: String!, $n: Int!) {
  repository(owner: $owner, name: $name) {
    nameWithOwner viewerPermission defaultBranchRef { name }
    issues(states: OPEN, first: $n, orderBy: {field: UPDATED_AT, direction: DESC}) {
      totalCount
      nodes { number title url createdAt updatedAt authorAssociation
              author { login __typename } labels(first: 10) { nodes { name } } comments { totalCount } }
    }
    pullRequests(states: OPEN, first: $n, orderBy: {field: UPDATED_AT, direction: DESC}) {
      totalCount
      nodes { number title url isDraft mergeable baseRefName changedFiles authorAssociation
              author { login __typename }
              commits(last: 1) { nodes { commit { statusCheckRollup { state } } } } }
    }
  }
}
"""

ALERTS = {
    "dependabot": "dependabot/alerts?state=open&per_page=100",
    "code_scanning": "code-scanning/alerts?state=open&per_page=100",
    # hide_secret keeps the secret value out of the response; --jq length keeps
    # everything but a number inside gh.
    "secret_scanning": "secret-scanning/alerts?state=open&per_page=100&hide_secret=true",
}


class Undetermined(Exception):
    """The inbox cannot be read; the message says why and how to retry."""


def clean(text, limit=200):
    """Untrusted text: drop control/format characters (bidi overrides too), cap the length."""
    text = "".join(" " if ch in "\t\r\n" else ch for ch in str(text or ""))
    text = "".join(ch for ch in text if unicodedata.category(ch) not in ("Cc", "Cf", "Zl", "Zp", "Co", "Cs"))
    text = re.sub(r" {2,}", " ", text).strip()
    return text if len(text) <= limit else text[:limit - 3].rstrip() + "..."


def default_runner(argv, timeout=TIMEOUT, cwd=None):
    """(exit code, stdout bytes, stderr bytes). Raises FileNotFoundError / TimeoutExpired."""
    env = dict(os.environ, GH_PROMPT_DISABLED="1", NO_COLOR="1", GH_NO_UPDATE_NOTIFIER="1",
               GIT_TERMINAL_PROMPT="0")
    out = subprocess.run(argv, capture_output=True, timeout=timeout, cwd=cwd, env=env)
    return out.returncode, out.stdout, out.stderr


def _text(data):
    return (data or b"").decode("utf-8", "replace")


def parse_remote(url):
    """'owner/name' for a github.com remote, else None."""
    m = REMOTE_RE.match((url or "").strip())
    return "%s/%s" % (m.group("owner"), m.group("name")) if m else None


def origin_repo(root, runner):
    """(owner/name or None, note). Raises Undetermined only when git itself is missing."""
    try:
        code, out, err = runner(["git", "-C", root, "remote", "get-url", "origin"], timeout=15)
    except FileNotFoundError:
        raise Undetermined("git is not on PATH; pass the repository instead: " + EXAMPLE)
    except subprocess.TimeoutExpired:
        raise Undetermined("git remote get-url origin timed out in --root; pass --repo: " + EXAMPLE)
    if code != 0:
        return None, "no origin remote in --root (not a Git work tree, or no remote named origin)"
    repo = parse_remote(_text(out))
    if not repo:
        return None, "origin is not a github.com remote; nothing to read"
    return repo, ""


def _failure(err_text):
    low = err_text.lower()
    if "gh auth login" in low or "not logged" in low or "authentication" in low or "http 401" in low:
        return "gh is not signed in; run `gh auth login`, then: " + EXAMPLE
    if "could not resolve to a repository" in low or "http 404" in low or "not found" in low:
        return "repository not found or not visible to this gh account; check the name: " + EXAMPLE
    if "rate limit" in low:
        return "GitHub rate limit reached; retry later: " + EXAMPLE
    if any(w in low for w in ("connect", "network", "dial tcp", "timeout", "resolve host", "no such host", "tls")):
        return "network error reaching GitHub; retry when online: " + EXAMPLE
    return "gh failed (%s); retry: %s" % (clean(err_text, 160) or "no message", EXAMPLE)


def _gh(runner, args, timeout=TIMEOUT):
    try:
        return runner(["gh"] + args, timeout=timeout)
    except FileNotFoundError:
        raise Undetermined("gh CLI not found on PATH; install GitHub CLI and run `gh auth login`, then: " + EXAMPLE)
    except subprocess.TimeoutExpired:
        raise Undetermined("gh timed out after %ss; retry: %s" % (timeout, EXAMPLE))


def _http_status(code, out, err):
    if code == 0:
        return 200
    blob = _text(err) + " " + _text(out)
    for status in (403, 404, 401, 410):
        if re.search(r"HTTP %d\b|\"status\":\s*\"%d\"" % (status, status), blob):
            return status
    return 0


def alert_count(runner, repo, path):
    """int, 'unavailable' (403/404/410: off or not permitted) or 'unknown' (query failed)."""
    try:
        code, out, err = _gh(runner, ["api", "--paginate", "repos/%s/%s" % (repo, path), "--jq", "length"])
    except Undetermined:
        return "unknown"
    status = _http_status(code, out, err)
    if status in (403, 404, 410):
        return "unavailable"
    if code != 0:
        return "unknown"
    try:
        return sum(int(line) for line in _text(out).split() if line.strip())
    except ValueError:
        return "unknown"


def rollup(pr):
    nodes = ((pr.get("commits") or {}).get("nodes") or [])
    state = (((nodes[0] if nodes else {}).get("commit") or {}).get("statusCheckRollup") or {}).get("state")
    return {"SUCCESS": "success", "FAILURE": "failure", "ERROR": "failure",
            "PENDING": "pending", "EXPECTED": "pending"}.get(state or "", "none")


def _author(node):
    author = node.get("author") or {}
    return clean(author.get("login") or "ghost", 60), author.get("__typename") == "Bot"


def collect(repo, runner=default_runner, limit=30):
    """The inbox as a dict. Raises Undetermined when the repository cannot be read."""
    owner, name = repo.split("/", 1)
    # -f keeps owner and name strings (a repository named 2048 must not become an Int);
    # -F only for the number.
    code, out, err = _gh(runner, ["api", "graphql", "-f", "query=" + QUERY, "-f", "owner=" + owner,
                                  "-f", "name=" + name, "-F", "n=%d" % limit])
    if code != 0:
        raise Undetermined(_failure(_text(err) + " " + _text(out)))
    try:
        data = json.loads(_text(out))
        repo_data = data["data"]["repository"]
    except (ValueError, KeyError, TypeError):
        raise Undetermined(_failure(_text(out)))
    if not repo_data:
        raise Undetermined(_failure("could not resolve to a repository"))

    notes = []
    issues = []
    for node in (repo_data.get("issues") or {}).get("nodes") or []:
        login, bot = _author(node)
        issues.append({
            "number": node.get("number"), "title": clean(node.get("title")), "author": login, "bot": bot,
            "author_association": clean(node.get("authorAssociation"), 30),
            "labels": [clean(l.get("name"), 50) for l in ((node.get("labels") or {}).get("nodes") or [])],
            "created": node.get("createdAt"), "updated": node.get("updatedAt"),
            "comments": ((node.get("comments") or {}).get("totalCount") or 0), "url": node.get("url")})
    prs = []
    for node in (repo_data.get("pullRequests") or {}).get("nodes") or []:
        login, bot = _author(node)
        prs.append({
            "number": node.get("number"), "title": clean(node.get("title")), "author": login,
            "bot": bot, "author_association": clean(node.get("authorAssociation"), 30),
            "draft": bool(node.get("isDraft")), "mergeable": (node.get("mergeable") or "UNKNOWN").lower(),
            "checks": rollup(node), "base": clean(node.get("baseRefName"), 100),
            "changed_files": node.get("changedFiles"), "url": node.get("url")})
    totals = {"issues": (repo_data.get("issues") or {}).get("totalCount", len(issues)),
              "pull_requests": (repo_data.get("pullRequests") or {}).get("totalCount", len(prs))}
    for key, shown in (("issues", issues), ("pull_requests", prs)):
        if totals[key] > len(shown):
            notes.append("showing %d of %d open %s (raise --max to see more)"
                         % (len(shown), totals[key], key.replace("_", " ")))

    branch = ((repo_data.get("defaultBranchRef") or {}).get("name"))
    ci = {"branch": branch, "state": "none", "workflows": []}
    if branch:
        code, out, err = _gh(runner, ["run", "list", "-R", repo, "--branch", branch, "--limit", "100",
                                      "--json", "workflowName,status,conclusion,headSha,url,createdAt,event"])
        runs = None
        if code == 0:
            try:
                runs = json.loads(_text(out) or "[]")
            except ValueError:
                runs = None
        if runs is None:
            ci["state"] = "unknown"
            notes.append("default-branch CI could not be read: " + clean(_text(err), 160))
        else:
            seen = set()
            # A workflow that normally runs on tags only (release-published) keeps its
            # last manual dispatch on the default branch forever. When that dispatch is
            # older than the newest push run it says nothing about the branch now: it
            # is reported as stale, never red or pending.
            pushes = [str(r.get("createdAt") or "") for r in runs if r.get("event") == "push"]
            newest_push = max(pushes) if pushes else ""
            for run in runs:  # newest first
                wf = clean(run.get("workflowName"), 100)
                if wf in seen:
                    continue
                seen.add(wf)
                row = {"workflow": wf, "status": run.get("status"), "conclusion": run.get("conclusion") or None,
                       "sha": (run.get("headSha") or "")[:12], "created": run.get("createdAt"), "url": run.get("url"),
                       "event": clean(run.get("event"), 40) or None}
                if row["event"] == "workflow_dispatch" and newest_push and str(row["created"] or "") < newest_push:
                    row["stale"] = True
                ci["workflows"].append(row)
            live = [w for w in ci["workflows"] if not w.get("stale")]
            stale = [w["workflow"] for w in ci["workflows"] if w.get("stale")]
            if stale:
                notes.append("stale manual dispatch (older than the newest push run), not counted: " + ", ".join(stale))
            if any(w["conclusion"] in RED for w in live):
                ci["state"] = "red"
            elif any(w["status"] != "completed" for w in live):
                ci["state"] = "pending"
            elif live:
                ci["state"] = "green"
            elif stale:
                ci["state"] = "stale"
    else:
        notes.append("repository has no default branch yet")

    alerts = {key: alert_count(runner, repo, path) for key, path in ALERTS.items()}
    permission = repo_data.get("viewerPermission") or "UNKNOWN"
    can_act = permission in WRITE_LEVELS
    red = [w for w in ci["workflows"] if w["conclusion"] in RED and not w.get("stale")]
    attention = 0
    if can_act:
        attention = (totals["issues"] + totals["pull_requests"] + len(red)
                     + sum(v for v in alerts.values() if isinstance(v, int)))
    else:
        notes.append("viewer permission is %s: read only, never comment unasked; attention counts only "
                     "what a writer could act on" % permission)
    undetermined = [k for k, v in alerts.items() if v == "unknown"] + (["ci"] if ci["state"] == "unknown" else [])
    if undetermined:
        notes.append("could not determine: %s (unknown is not zero)" % ", ".join(undetermined))
    return {"repo": repo_data.get("nameWithOwner") or repo, "generated_utc": _now(),
            "viewer_permission": permission, "issues": issues, "pull_requests": prs, "totals": totals,
            "ci": ci, "alerts": alerts, "attention": attention, "notes": notes,
            "_undetermined": bool(undetermined)}


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def exit_code(result):
    """0 clear, 1 attention, 2 undetermined. Unknown never yields 0; unavailable never yields 1."""
    if result.get("attention"):
        return 1
    if result.get("_undetermined"):
        return 2
    return 0


def table(result):
    lines = ["repo: %s  permission: %s  attention: %s"
             % (result["repo"], result["viewer_permission"], result["attention"])]
    alerts = result.get("alerts") or {}
    if alerts:
        lines.append("alerts: " + "  ".join("%s=%s" % kv for kv in alerts.items()))
    ci = result.get("ci") or {}
    if ci:
        red = [w["workflow"] for w in ci.get("workflows", []) if w.get("conclusion") in RED and not w.get("stale")]
        stale = [w["workflow"] for w in ci.get("workflows", []) if w.get("stale")]
        lines.append("ci (%s): %s%s%s" % (ci.get("branch"), ci.get("state"), (" - red: " + ", ".join(red)) if red else "",
                                          (" - stale dispatch: " + ", ".join(stale)) if stale else ""))
    for pr in result.get("pull_requests") or []:
        lines.append("PR #%-5s %-8s %-11s %s%s  (%s)" % (pr["number"], pr["checks"], pr["mergeable"],
                                                        "[draft] " if pr["draft"] else "", pr["title"][:70],
                                                        pr["author"] + (" bot" if pr["bot"] else "")))
    for issue in result.get("issues") or []:
        lines.append("issue #%-4s %-12s %s  (%s, %d comments)" % (issue["number"], ",".join(issue["labels"])[:12],
                                                                  issue["title"][:70], issue["author"], issue["comments"]))
    for note in result.get("notes") or []:
        lines.append("note: " + note)
    return "\n".join(lines)


def run(argv=None, runner=default_runner):
    """(exit code, result dict, wants JSON). Separate from main() so tests need no process."""
    ap = argparse.ArgumentParser(description="Read what waits on a project's GitHub repository (read-only).",
                                 epilog="example: " + EXAMPLE)
    ap.add_argument("--root", default=".", help="project folder whose origin is read (default: current folder)")
    ap.add_argument("--repo", help="owner/name; skips reading origin")
    ap.add_argument("--json", action="store_true", help="JSON on stdout")
    ap.add_argument("--max", type=int, default=30, help="issues and pull requests listed, 1-100 (default 30)")
    args = ap.parse_args(argv)
    base = {"repo": None, "generated_utc": _now(), "viewer_permission": None, "issues": [],
            "pull_requests": [], "ci": {}, "alerts": {}, "attention": 0, "notes": []}
    try:
        if not 1 <= args.max <= 100:
            raise Undetermined("--max must be between 1 and 100, got %d; example: %s" % (args.max, EXAMPLE))
        if args.repo:
            repo = args.repo.strip().removesuffix(".git")
            if not REPO_RE.match(repo):
                raise Undetermined("--repo must be owner/name, got %r; example: %s" % (clean(args.repo, 80), EXAMPLE))
        else:
            if not os.path.isdir(args.root):
                raise Undetermined("--root is not a folder; example: python TOOLS/repo_inbox.py --root PROJECT --json")
            repo, note = origin_repo(os.path.abspath(args.root), runner)
            if not repo:
                base["notes"].append(note)
                return 0, base, args.json
        result = collect(repo, runner=runner, limit=args.max)
    except Undetermined as exc:
        base["notes"].append(str(exc))
        base["_undetermined"] = True
        return 2, base, args.json
    return exit_code(result), result, args.json


def main(argv=None, runner=default_runner):
    code, result, as_json = run(argv, runner)
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")  # a cp1252 console must not crash on a title
        except (AttributeError, ValueError):
            pass
    if code == 2:
        for note in result["notes"]:
            print("repo_inbox: " + note, file=sys.stderr)
    public = {k: v for k, v in result.items() if not k.startswith("_")}
    if as_json:
        print(json.dumps(public, indent=1, ensure_ascii=True))
    elif code == 2:
        pass  # the reason is already on stderr
    elif public["repo"] is None:
        print("no GitHub repository: " + "; ".join(public["notes"]))
    else:
        print(table(public))
    return code


if __name__ == "__main__":
    sys.exit(main())
