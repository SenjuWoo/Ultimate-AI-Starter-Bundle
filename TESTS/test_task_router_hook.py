"""The prompt-time hook names the owner skill and waiting work, nothing else, over real I/O.

These tests run the hook the way a provider does: JSON on stdin, JSON (or nothing) on
stdout. They also prove wiring preserves unrelated settings and is idempotent.
"""

import atexit
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / "TOOLS" / "hooks" / "task_router_hook.py"
# The checkout is a GitHub work tree and the real watch cache may be old, so a run in the
# real environment would stamp the inbox hint and start a scan that rewrites lessons in
# every owner's inbox. These runs use a folder outside any work tree and a state root of
# their own, whose watch cache is current and empty.
ISOLATED = tempfile.mkdtemp(prefix="uabs-router-")
STATE = Path(ISOLATED) / "Ultimate-AI-Starter-Bundle"
WATCH = STATE / "state" / "upstream-watch.json"
CLAUDE = Path(ISOLATED) / "claude"
atexit.register(shutil.rmtree, ISOLATED, True)
WATCH.parent.mkdir(parents=True)
WATCH.write_text(json.dumps({"schema": 1, "scanned_at": time.time(), "rows": []}), encoding="utf-8")
for _name in ("rimworld-forge", "game-dev-starter", "game-modding", "gta-forge", "marvelrivals-forge"):
    (CLAUDE / "skills" / _name).mkdir(parents=True)
    (CLAUDE / "skills" / _name / "SKILL.md").write_text("---\nname: %s\n---\n" % _name, encoding="ascii")


def isolated_env():
    env = os.environ.copy()
    env.update(LOCALAPPDATA=ISOLATED, CLAUDE_CONFIG_DIR=str(CLAUDE), HERMES_HOME=str(CLAUDE),
               UABS_NO_SPAWN="1", UABS_GATEWAY_GUARD_REPAIR="0")
    return env


def said(output):
    data = json.loads(output) if output else {}
    return (data.get("hookSpecificOutput") or {}).get("additionalContext", "") or data.get("context", "")


def run_hook(prompt, fmt="claude", env=None, session=None, cwd=None):
    # A fresh session id per call unless a test names one: a line is said once per session.
    payload = json.dumps({"prompt": prompt, "session_id": session or uuid.uuid4().hex, "cwd": cwd or ISOLATED})
    out = subprocess.run([sys.executable, str(HOOK), "hook", "--format", fmt],
                         input=payload, capture_output=True, text=True, timeout=60,
                         env=env or isolated_env(), cwd=ISOLATED)
    return out.stdout.strip(), out.returncode


class HookTests(unittest.TestCase):
    LOUD = "make a RimWorld mod that adds a gun"

    def test_the_owner_skill_of_a_named_game_is_said(self):
        for fmt in ("claude", "hermes"):
            out, code = run_hook(self.LOUD, fmt=fmt)
            self.assertEqual(code, 0)
            self.assertEqual(said(out), "Skill that owns this request: rimworld-forge. "
                                        "Load it before working if it is not loaded yet.")
        self.assertIn("context", json.loads(out), "Hermes reads a context field")

    def test_a_skill_that_is_not_installed_is_never_named(self):
        self.assertEqual(run_hook("make a Fallout 4 settlement mod"), ("", 0))

    def test_the_project_folder_names_the_owner(self):
        folder = Path(ISOLATED) / "Marvel-Rivals skins"
        folder.mkdir()
        self.assertIn("owns this project: marvelrivals-forge", said(run_hook("fix the texture", cwd=str(folder))[0]))
        # A plan that mentions another game does not change whose project this is.
        self.assertIn("rimworld-forge", said(run_hook(self.LOUD, cwd=str(folder))[0]))
        godot = Path(ISOLATED) / "platformer"
        godot.mkdir()
        (godot / "project.godot").touch()
        self.assertIn("game-dev-starter", said(run_hook("the jump feels floaty", cwd=str(godot))[0]))

    def test_no_workflow_or_methodology_is_suggested(self):
        for prompt in ("summarize this paragraph for me", "add oauth login with tests before merge",
                       "python inv.py crashes. Find the root cause, fix it, and prove the fix works.",
                       "audit the whole release pipeline for security problems across all phases and publish",
                       "bake the lightmaps for the whole level", "reduce AI token usage in the prompts",
                       "review and merge the open pull requests, then answer the open issues"):
            self.assertEqual(run_hook(prompt), ("", 0), prompt)

    def test_the_same_owner_is_said_once_per_session(self):
        self.assertNotEqual(run_hook(self.LOUD, session="same-session")[0], "")
        self.assertEqual(run_hook("another RimWorld mod, with a hat", session="same-session")[0], "")
        self.assertIn("gta-forge", run_hook("now a GTA V script", session="same-session")[0],
                      "a second owner is news in the same session")
        self.assertNotEqual(run_hook(self.LOUD, session="another-session")[0], "")

    def test_hermes_multimodal_keeps_only_request_text(self):
        payload = {"cwd": ISOLATED, "user_message": [
            {"type": "image", "text": "a Minecraft screenshot"},
            {"type": "tool_result", "text": "GTA V"},
            {"type": "text", "text": "# Files mentioned by the user:\nskyrim.pdf\n# My request:\n"},
            {"type": "text", "text": "fix the crash in my RimWorld mod"}]}
        out = subprocess.run([sys.executable, str(HOOK), "hook", "--format", "hermes"], input=json.dumps(payload),
                             capture_output=True, text=True, timeout=60, env=isolated_env(), cwd=ISOLATED, check=True)
        self.assertIn("owns this request: rimworld-forge.", said(out.stdout))

    def test_bom_prefixed_payload_is_read(self):
        """T12: a UTF-8 BOM before the JSON must not silence the hook."""
        raw = b"\xef\xbb\xbf" + json.dumps({"prompt": self.LOUD, "session_id": "bom"}).encode("utf-8")
        out = subprocess.run([sys.executable, str(HOOK), "hook", "--format", "claude"],
                             input=raw, capture_output=True, timeout=60, env=isolated_env(), cwd=ISOLATED)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertNotEqual(out.stdout.strip(), b"")

    def test_host_traffic_is_not_a_request(self):
        """A finished background task or a local command echo is not a person asking."""
        self.assertNotEqual(run_hook(self.LOUD)[0], "", "the control prompt must speak or this test proves nothing")
        for wrapper in ("[SYSTEM NOTIFICATION - NOT USER INPUT] %s",
                        "This session is being continued from a previous conversation. %s",
                        "<task-notification><summary>%s</summary></task-notification>",
                        "  <local-command-stdout>%s</local-command-stdout>",
                        "<ci-monitor-event>%s</ci-monitor-event>"):
            self.assertEqual(run_hook(wrapper % self.LOUD), ("", 0), wrapper)
        # A person quoting such a tag mid-sentence is still a person.
        self.assertNotEqual(run_hook(self.LOUD + " (the log said <task-notification>)")[0], "")

    def test_a_story_about_a_game_stays_quiet(self):
        for fmt in ("hermes", "claude"):
            self.assertEqual(run_hook("Write a story about a RimWorld colonist", fmt=fmt), ("", 0))

    def test_waiting_project_work_is_said_with_the_first_request_only(self):
        repo = Path(ISOLATED) / "repo"
        (repo / ".git").mkdir(parents=True)
        (repo / ".git" / "config").write_text('[remote "origin"]\n\turl = https://github.com/o/r.git\n', encoding="ascii")
        WATCH.write_text(json.dumps({"schema": 1, "scanned_at": time.time(), "rows": [
            {"owner": "r", "id": "lib", "tested": "1.0", "latest": "2.0", "status": "pending", "owner_root": str(repo)}]}),
            encoding="utf-8")
        try:
            first = said(run_hook("fix the parser", session="waiting", cwd=str(repo))[0])
            self.assertIn("run `uabs inbox --json` once for o/r", first)
            self.assertIn("Run `uabs upstream report`.", first)
            self.assertNotIn("%", first, "a cmd-style variable does not expand in the other shells")
            self.assertEqual(run_hook("fix the lexer", session="waiting", cwd=str(repo)), ("", 0))
        finally:
            WATCH.write_text(json.dumps({"schema": 1, "scanned_at": time.time(), "rows": []}), encoding="utf-8")

    def test_no_run_started_a_scan(self):
        WATCH.unlink()  # no cache at all is the state that starts one
        try:
            run_hook("fix the parser")
        finally:
            WATCH.write_text(json.dumps({"schema": 1, "scanned_at": time.time(), "rows": []}), encoding="utf-8")
        self.assertFalse(Path(str(WATCH) + ".scan-started").exists(), "a test started a scan of the real machine")

    def test_wiring_preserves_foreign_sibling_and_invalid_settings(self):
        sys.path.insert(0, str(ROOT / "TOOLS" / "hooks"))
        import ponytail_auto as pa
        with tempfile.TemporaryDirectory() as tmp:
            settings = Path(tmp) / "settings.json"
            settings.write_text(json.dumps({"hooks": {"UserPromptSubmit": [{
                "matcher": "keep", "hooks": [
                    {"type": "command", "command": '"python" "%s" hook --format claude' % HOOK},
                    {"type": "command", "command": "foreign-check"}]}]}}), encoding="utf-8")
            pa.wire_claude_script(HOOK, settings=settings)
            groups = json.loads(settings.read_text())["hooks"]["UserPromptSubmit"]
            self.assertEqual(groups[0]["matcher"], "keep")
            self.assertEqual(groups[0]["hooks"][0]["command"], "foreign-check")
            before = settings.stat().st_mtime_ns
            pa.wire_claude_script(HOOK, settings=settings)
            self.assertEqual(settings.stat().st_mtime_ns, before)
            self.assertEqual(len(list(Path(tmp).glob("*.bak-*"))), 1)
            settings.write_text('{"broken":', encoding="utf-8")
            with self.assertRaises(ValueError):
                pa.wire_claude_script(HOOK, settings=settings)
            self.assertEqual(settings.read_text(), '{"broken":')

    def test_same_basename_personal_hook_is_not_owned(self):
        sys.path.insert(0, str(ROOT / "TOOLS" / "hooks"))
        import ponytail_auto as pa
        with tempfile.TemporaryDirectory() as tmp:
            settings = Path(tmp) / "settings.json"
            command = '"python" "%s" hook --format claude' % (Path(tmp) / HOOK.name)
            settings.write_text(json.dumps({"hooks": {"UserPromptSubmit": [{"hooks": [
                {"type": "command", "command": command}]}]}}), encoding="utf-8")
            pa.wire_claude_script(HOOK, settings=settings)
            self.assertIn(command, [h["command"] for g in json.loads(settings.read_text())["hooks"]["UserPromptSubmit"] for h in g["hooks"]])

    def test_wiring_preserves_foreign_hooks_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = Path(tmp) / "settings.json"
            settings.write_text(json.dumps({
                "model": "keep-me",
                "hooks": {"UserPromptSubmit": [{"hooks": [{"type": "command", "command": "other"}]}]},
            }), encoding="utf-8")
            env = os.environ.copy()
            env["CLAUDE_CONFIG_DIR"] = tmp
            for _ in range(2):
                out = subprocess.run([sys.executable, str(HOOK), "wire", "claude"],
                                     capture_output=True, text=True, env=env, timeout=60)
                self.assertEqual(out.returncode, 0, out.stderr)
            data = json.loads(settings.read_text(encoding="utf-8"))
            self.assertEqual(data["model"], "keep-me")
            text = json.dumps(data["hooks"]["UserPromptSubmit"])
            self.assertIn("other", text, "an unrelated hook must survive")
            self.assertEqual(text.count("task_router_hook.py"), 1, "wire must not duplicate itself")

    def test_a_direct_start_replaces_the_shell_line_and_is_removed_again(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = Path(tmp) / "settings.json"
            env = dict(os.environ, CLAUDE_CONFIG_DIR=tmp, UABS_HOOK_PYTHON="C:/py 3/python.exe")

            def wire(direct, *extra):
                env["UABS_CLAUDE_DIRECT_HOOKS"] = direct
                subprocess.run([sys.executable, str(HOOK), "wire", "claude", *extra], check=True,
                               capture_output=True, env=env, timeout=60)
                hooks = json.loads(settings.read_text(encoding="utf-8")).get("hooks", {})
                return [h for g in hooks.get("UserPromptSubmit", []) for h in g["hooks"]]

            shell = wire("0")
            self.assertEqual((len(shell), "args" in shell[0]), (1, False))
            self.assertTrue(shell[0]["command"].startswith('"C:/py 3/python.exe" "'))
            direct = wire("1")
            self.assertEqual(direct, [{"type": "command", "command": "C:/py 3/python.exe", "timeout": 15,
                                       "args": [str(HOOK), "hook", "--format", "claude"]}])
            self.assertEqual(wire("1", "--remove"), [])

    def test_hermes_wiring_preserves_foreign_hooks_and_approves(self):
        try:
            import ruamel.yaml  # noqa: F401
        except ImportError:
            self.skipTest("ruamel.yaml not available")
        sys.path.insert(0, str(ROOT / "TOOLS" / "hooks"))
        import ponytail_auto as pa
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "config.yaml"
            cfg.write_text("model:" + chr(10) + "  default: keep" + chr(10) + "hooks:" + chr(10)
                           + "  pre_llm_call:" + chr(10) + "    - command: other-tool" + chr(10),
                           encoding="utf-8")
            for _ in range(2):
                actions = pa.wire_hermes_script(HOOK, enable=True, config=cfg)
                self.assertTrue(actions)
            text = cfg.read_text(encoding="utf-8")
            self.assertIn("keep", text)
            self.assertIn("other-tool", text, "an unrelated hook must survive")
            self.assertEqual(text.count("task_router_hook.py"), 1, "wiring must be idempotent")
            approvals = json.loads((Path(tmp) / "shell-hooks-allowlist.json").read_text(encoding="utf-8"))
            self.assertTrue(any("task_router_hook.py" in a.get("command", "")
                                for a in approvals["approvals"]),
                            "the hook must be approved or Hermes will refuse to run it")
            import time
            approval = next(a for a in approvals["approvals"] if "task_router_hook.py" in a["command"])
            self.assertEqual(approval["script_mtime_at_approval"], time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(HOOK.stat().st_mtime)))
            allowlist = Path(tmp) / "shell-hooks-allowlist.json"
            before = (cfg.stat().st_mtime_ns, allowlist.stat().st_mtime_ns)
            pa.wire_hermes_script(HOOK, config=cfg)
            self.assertEqual(before, (cfg.stat().st_mtime_ns, allowlist.stat().st_mtime_ns))

    def test_self_check_passes(self):
        out = subprocess.run([sys.executable, str(HOOK), "self-check"],
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("PASS", out.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
