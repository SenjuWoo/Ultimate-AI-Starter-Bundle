"""Ponytail Auto must decide outside the model, and the decision must reach it.

Every case here is deterministic: no model call, no network. The point of the
suite is that a creative or ambiguous request stays OFF, a narrow fix becomes
LITE, only an explicit request can produce ULTRA, and the text emitted for a
mode is the text that mode promises.
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "TOOLS" / "hooks"))

import ponytail_auto as pa  # noqa: E402


class DecisionTests(unittest.TestCase):
    def setUp(self):
        self._state = pa.STATE
        self._dir = tempfile.TemporaryDirectory()
        pa.STATE = Path(self._dir.name) / "ponytail-auto.json"
        pa.STATE_DIR = Path(self._dir.name)
        # The selected mode is the single authority now, so these classification
        # cases run under AUTO and restore the real setting afterwards.
        self._mode_state = pa.MODE_STATE
        pa.MODE_STATE = Path(self._dir.name) / "ponytail-mode" / "state.json"
        pa.MODE_STATE.parent.mkdir(parents=True, exist_ok=True)
        pa.MODE_STATE.write_text('{"mode": "auto"}', encoding="utf-8")
        self.cwd = Path(self._dir.name)
        (self.cwd / "STATE.md").write_text("GOAL: x\n", encoding="utf-8")  # an existing project

    def tearDown(self):
        pa.STATE = self._state
        if hasattr(self, "_mode_state"):
            pa.MODE_STATE = self._mode_state
        self._dir.cleanup()

    def decide(self, prompt, **kwargs):
        return pa.resolve(prompt, cwd=self.cwd, global_config={}, **kwargs)

    def test_creative_and_ambiguous_requests_stay_off(self):
        for prompt in (
            "write me a short story about a lighthouse keeper",
            "design a landing page for the app",
            "brainstorm names for this tool",
            "what do you think about Rust vs Go?",
            "how would you structure a game engine?",
            "fix it",
            "make it better",
            "",
        ):
            self.assertEqual(self.decide(prompt)["mode"], "off", prompt)

    def test_narrow_fix_is_lite(self):
        for prompt in (
            "fix the typo in README.md line 12",
            "the build fails with Traceback (most recent call last) in tools/build.py",
            "rename Foo to Bar in src/lib.rs",
            "bug: crash when the cache path has brackets (#4821)",
        ):
            self.assertEqual(self.decide(prompt)["mode"], "lite", prompt)

    def test_simplification_and_defined_maintenance_are_full(self):
        for prompt in (
            "simplify this module",
            "remove the duplication between the two loaders",
            "bump version to 3.4.0 and update the changelog",
            "regenerate the manifest after the docs change",
        ):
            self.assertEqual(self.decide(prompt)["mode"], "full", prompt)

    def test_ultra_only_by_explicit_request(self):
        self.assertEqual(self.decide("/ponytail ultra")["mode"], "ultra")
        self.assertEqual(self.decide("ponytail ultra, please")["mode"], "ultra")
        # A simplification request is not an ULTRA request.
        self.assertEqual(self.decide("simplify everything aggressively")["mode"], "full")

    def test_explicit_off_wins_and_clears_the_session(self):
        self.assertEqual(pa.resolve("fix the typo in a.md", session_id="s1", cwd=self.cwd,
                                    global_config={})["mode"], "lite")
        self.assertEqual(pa.resolve("stop ponytail", session_id="s1", cwd=self.cwd,
                                    global_config={})["mode"], "off")
        self.assertEqual(pa.resolve("now fix the typo in b.md", session_id="s1", cwd=self.cwd,
                                    global_config={})["mode"], "off")

    def test_a_choice_sticks_for_the_session(self):
        self.assertEqual(pa.resolve("/ponytail full", session_id="s2", cwd=self.cwd,
                                    global_config={})["mode"], "full")
        self.assertEqual(pa.resolve("and the tests?", session_id="s2", cwd=self.cwd,
                                    global_config={})["source"], "session")

    def test_a_new_project_never_gets_lean_mode_automatically(self):
        new = self.cwd / "fresh-idea"
        new.mkdir()
        (self.cwd / "STATE.md").unlink()
        decision = pa.resolve("simplify this module", cwd=new, global_config={})
        self.assertEqual(decision["mode"], "off", decision)
        (new / ".git" / "refs" / "heads").mkdir(parents=True)
        (new / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
        self.assertEqual(pa.resolve("simplify this module", cwd=new, global_config={})["mode"], "off",
                         "an empty repository has nothing to maintain yet")
        (new / ".git" / "refs" / "heads" / "main").write_text("0" * 40 + "\n", encoding="utf-8")
        self.assertEqual(pa.resolve("simplify this module", cwd=new, global_config={})["mode"], "full")
        self.assertEqual(pa.resolve("/ponytail lite", cwd=self.cwd / "x", global_config={})["mode"], "lite",
                         "an explicit request still works anywhere")

    def test_project_file_overrides_classification(self):
        (self.cwd / ".ponytail.json").write_text(json.dumps({"mode": "lite"}), encoding="utf-8")
        self.assertEqual(self.decide("simplify this module")["mode"], "lite")
        (self.cwd / ".ponytail.json").write_text(json.dumps({"auto": False}), encoding="utf-8")
        self.assertEqual(self.decide("fix the typo in README.md")["mode"], "off")

    def test_a_ceiling_caps_automatic_modes(self):
        decision = pa.resolve("simplify this module", cwd=self.cwd, global_config={"max": "lite"})
        self.assertEqual(decision["mode"], "lite")
        # An explicit request is the operator's, not the classifier's, and is not capped.
        self.assertEqual(pa.resolve("/ponytail ultra", cwd=self.cwd,
                                    global_config={"max": "lite"})["mode"], "ultra")


class EmissionTests(unittest.TestCase):
    def setUp(self):
        self._state = pa.STATE
        self._dir = tempfile.TemporaryDirectory()
        pa.STATE = Path(self._dir.name) / "ponytail-auto.json"
        pa.STATE_DIR = Path(self._dir.name)
        # The selected mode is the single authority now, so these classification
        # cases run under AUTO and restore the real setting afterwards.
        self._mode_state = pa.MODE_STATE
        pa.MODE_STATE = Path(self._dir.name) / "ponytail-mode" / "state.json"
        pa.MODE_STATE.parent.mkdir(parents=True, exist_ok=True)
        pa.MODE_STATE.write_text('{"mode": "auto"}', encoding="utf-8")

    def tearDown(self):
        pa.STATE = self._state
        if hasattr(self, "_mode_state"):
            pa.MODE_STATE = self._mode_state
        self._dir.cleanup()

    def test_the_text_sent_matches_the_selected_mode(self):
        lite = json.loads(pa.emit(json.dumps({"prompt": "fix the typo in README.md line 12"})))
        self.assertTrue(lite["context"].startswith("PONYTAIL MODE: LITE"))
        self.assertIn("name the smaller alternative", lite["context"])

        full = json.loads(pa.emit(json.dumps({"prompt": "simplify this module"})))
        self.assertTrue(full["context"].startswith("PONYTAIL MODE: FULL"))
        self.assertIn("Never cut validation", full["context"])
        self.assertNotIn("question the request", full["context"])

    def test_an_off_decision_sends_nothing(self):
        self.assertEqual(pa.emit(json.dumps({"prompt": "write a poem about rain"})), "")

    def test_the_claude_shape_wraps_the_same_text(self):
        payload = json.loads(pa.emit(json.dumps({"prompt": "simplify this module"}), fmt="claude"))
        context = payload["hookSpecificOutput"]["additionalContext"]
        self.assertEqual(context, pa.instruction("full"))

    def test_a_broken_payload_cannot_block_a_turn(self):
        self.assertEqual(pa.emit("not json"), "")
        self.assertEqual(pa.emit(""), "")


class WireTests(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        base = Path(self._dir.name)
        self.cfg = base / "config.yaml"
        self.cfg.write_text("model: keep-me\nhooks:\n  pre_tool_call:\n    - command: owner-hook\n", encoding="utf-8")
        self._env = os.environ.get("PONYTAIL_HERMES_CONFIG")
        os.environ["PONYTAIL_HERMES_CONFIG"] = str(self.cfg)
        self._state = pa.STATE
        pa.STATE = base / "ponytail-auto.json"

    def tearDown(self):
        if self._env is None:
            os.environ.pop("PONYTAIL_HERMES_CONFIG", None)
        else:
            os.environ["PONYTAIL_HERMES_CONFIG"] = self._env
        pa.STATE = self._state
        if hasattr(self, "_mode_state"):
            pa.MODE_STATE = self._mode_state
        self._dir.cleanup()

    def test_wiring_is_idempotent_and_preserves_the_owner_config(self):
        pa.wire_hermes(enable=True)
        first = self.cfg.read_text(encoding="utf-8")
        self.assertIn("ponytail_auto.py", first)
        self.assertIn("owner-hook", first)
        self.assertIn("model: keep-me", first)
        pa.wire_hermes(enable=True)
        self.assertEqual(first, self.cfg.read_text(encoding="utf-8"))
        allow = json.loads((Path(self._dir.name) / "shell-hooks-allowlist.json").read_text(encoding="utf-8"))
        self.assertTrue(any(a["event"] == "pre_llm_call" for a in allow["approvals"]))

    def test_if_auto_wires_claude_only_in_auto(self):
        # Outside AUTO the hook decides nothing; Claude would still pay a Python
        # start per prompt, so `wire --if-auto` removes it (9.1.0).
        claude = Path(self._dir.name) / "claude"
        claude.mkdir()
        self._mode_state = pa.MODE_STATE
        pa.MODE_STATE = Path(self._dir.name) / "mode" / "state.json"
        pa.MODE_STATE.parent.mkdir(parents=True)
        old = os.environ.get("CLAUDE_CONFIG_DIR")
        os.environ["CLAUDE_CONFIG_DIR"] = str(claude)
        try:
            pa.MODE_STATE.write_text('{"mode": "auto"}', encoding="utf-8")
            self.assertEqual(pa.main(["wire", "claude", "--if-auto"]), 0)
            self.assertIn("ponytail_auto.py", (claude / "settings.json").read_text(encoding="utf-8"))
            pa.MODE_STATE.write_text('{"mode": "off"}', encoding="utf-8")
            self.assertEqual(pa.main(["wire", "claude", "--if-auto"]), 0)
            self.assertNotIn("ponytail_auto.py", (claude / "settings.json").read_text(encoding="utf-8"))
        finally:
            if old is None:
                os.environ.pop("CLAUDE_CONFIG_DIR", None)
            else:
                os.environ["CLAUDE_CONFIG_DIR"] = old

    def test_removal_leaves_the_other_hooks_untouched(self):
        pa.wire_hermes(enable=True)
        pa.wire_hermes(enable=False)
        text = self.cfg.read_text(encoding="utf-8")
        self.assertNotIn("ponytail_auto.py", text)
        self.assertIn("owner-hook", text)

    def test_wiring_keeps_the_config_line_endings(self):
        """T29: an LF config stays LF and a CRLF config stays CRLF (no doubled CR)."""
        body = b"model: keep-me\nhooks:\n  pre_tool_call:\n    - command: owner-hook\n"
        allow = Path(self._dir.name) / "shell-hooks-allowlist.json"
        for eol in (b"\n", b"\r\n"):
            with self.subTest(eol=eol):
                self.cfg.write_bytes(body.replace(b"\n", eol))
                allow.write_bytes(b'{\n  "approvals": []\n}\n'.replace(b"\n", eol))
                pa.wire_hermes(enable=True)
                for path in (self.cfg, allow):
                    data = path.read_bytes()
                    self.assertNotIn(b"\r\r", data, path.name)
                    if eol == b"\n":
                        self.assertNotIn(b"\r", data, path.name)
                    else:
                        self.assertEqual(data.count(b"\n"), data.count(b"\r\n"), path.name)
                pa.wire_hermes(enable=False)


class HookProcessTests(unittest.TestCase):
    """T12/T13: the hook as a host runs it - real stdin, real state file."""

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.local = Path(self._dir.name)
        self.bundle = self.local / "Ultimate-AI-Starter-Bundle"
        (self.bundle / "ponytail-mode").mkdir(parents=True)
        (self.bundle / "ponytail-mode" / "state.json").write_text('{"mode": "auto"}', encoding="utf-8")
        self.state = self.bundle / "ponytail-auto.json"

    def tearDown(self):
        self._dir.cleanup()

    def hook(self, raw: bytes):
        import subprocess
        env = dict(os.environ, LOCALAPPDATA=str(self.local))
        return subprocess.run([sys.executable, str(ROOT / "TOOLS" / "hooks" / "ponytail_auto.py"), "hook"],
                              input=raw, capture_output=True, timeout=60, env=env, cwd=str(self.local))

    def test_bom_payload_is_read(self):
        raw = b"\xef\xbb\xbf" + json.dumps({"prompt": "ponytail lite", "session_id": "s"}).encode("utf-8")
        done = self.hook(raw)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn(b"PONYTAIL MODE: LITE", done.stdout)

    def test_a_bad_session_timestamp_cannot_fail_the_hook(self):
        self.state.write_text(json.dumps({"sessions": {"s": {"mode": "lite", "ts": "yesterday"},
                                                       "t": {"mode": "full", "ts": None}}}), encoding="utf-8")
        done = self.hook(json.dumps({"prompt": "fix the typo in README.md line 12",
                                     "session_id": "s"}).encode("utf-8"))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stderr, b"")

    def test_an_unreadable_state_file_is_not_clobbered(self):
        broken = b'{"max": "lite", "auto": true, "sessions": {'
        self.state.write_bytes(broken)
        done = self.hook(json.dumps({"prompt": "ponytail full", "session_id": "s"}).encode("utf-8"))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.state.read_bytes(), broken, "global keys were dropped by a session write")


if __name__ == "__main__":
    unittest.main(verbosity=2)
