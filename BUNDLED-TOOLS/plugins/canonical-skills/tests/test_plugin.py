"""canonical-skills plugin: registration gating + first-turn bootstrap behaviour.

Stdlib unittest, no network. Load the plugin module by path and patch its
config/home seams; the hook logic under test is register() + pre_llm_call.
"""
import importlib.util
import pathlib
import tempfile
import unittest

PLUGIN = pathlib.Path(__file__).resolve().parent.parent / "__init__.py"


def load_plugin():
    spec = importlib.util.spec_from_file_location("canonical_skills_plugin", PLUGIN)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class FakeCtx:
    def __init__(self):
        self.hooks = {}

    def register_hook(self, name, fn):
        self.hooks[name] = fn


FIXTURE = """---
name: using-superpowers
description: fixture
---
# Using superpowers

Do the thing.

## Platform Adaptation

Hermes: use these tools. Claude Code: use those. Pi: ...

## Loading

Load skills by name.

---
## Bundle note

Installer note, not guidance.
"""


class PluginTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_plugin()
        self.tmp = tempfile.TemporaryDirectory()
        home = pathlib.Path(self.tmp.name)
        skill_dir = home / "skills" / "using-superpowers"
        skill_dir.mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text(FIXTURE, encoding="utf-8")
        self.mod._home = lambda: str(home)

    def tearDown(self):
        self.tmp.cleanup()

    def register(self, enabled=False):
        self.mod._superpowers_enabled = lambda: enabled
        ctx = FakeCtx()
        self.mod.register(ctx)
        return ctx

    def test_a_superpowers_enabled_registers_nothing(self):
        ctx = self.register(enabled=True)
        self.assertEqual(ctx.hooks, {})

    def test_b_subagent_platform_returns_none(self):
        ctx = self.register()
        hook = ctx.hooks["pre_llm_call"]
        self.assertIsNone(hook(conversation_history=[], is_first_turn=True, platform="subagent"))

    def test_c_first_turn_returns_bootstrap(self):
        ctx = self.register()
        out = ctx.hooks["pre_llm_call"](conversation_history=[], is_first_turn=True, platform="cli")
        self.assertIsNotNone(out)
        self.assertIn("canonical-skills bootstrap for hermes", out["context"])

    def test_d_later_turn_without_marker_returns_bootstrap(self):
        ctx = self.register()
        history = [{"role": "user", "content": "hello"}]
        out = ctx.hooks["pre_llm_call"](conversation_history=history, is_first_turn=False, platform="cli")
        self.assertIsNotNone(out)
        self.assertIn("canonical-skills bootstrap for hermes", out["context"])

    def test_e_history_with_marker_returns_none(self):
        ctx = self.register()
        history = [{"role": "user", "content": "canonical-skills bootstrap for hermes"}]
        out = ctx.hooks["pre_llm_call"](conversation_history=history, is_first_turn=False, platform="cli")
        self.assertIsNone(out)

    def test_f_bootstrap_strips_platform_adaptation_and_bundle_note(self):
        skill_md = str(pathlib.Path(self.tmp.name) / "skills" / "using-superpowers" / "SKILL.md")
        built = self.mod._build_bootstrap(skill_md)
        self.assertNotIn("Platform Adaptation", built)
        self.assertNotIn("Bundle note", built)
        self.assertIn("Do the thing.", built)


if __name__ == "__main__":
    unittest.main()
