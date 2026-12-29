#!/usr/bin/env python3
"""Codex config defaults: repair, fill-if-absent, validation gate and undo."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "TOOLS"))

import codex_config_defaults as ccd  # noqa: E402

LIVE = """model = "gpt-x"
model_reasoning_effort = "xhigh"

[features]
memories = true

[agents]
max_depth = 1
max_threads = 6

[mcp_servers.toolbox]
command = "uabs-toolbox"
"""


# A provider Codex compacts for on this PC, so compact_prompt has a use.
LOCAL = 'model_provider = "lmstudio"\n' + LIVE


def accept(_binary, _text):
    return True, ""


def reject_agents(_binary, text):
    if "default_subagent_reasoning_effort" in text:
        return False, "unknown field `default_subagent_reasoning_effort`"
    return True, ""


class PlanTests(unittest.TestCase):
    def test_fills_only_absent_keys_and_keeps_every_existing_value(self) -> None:
        result = ccd.plan(LIVE, ["codex"], run=accept)
        self.assertIsNone(result["error"])
        self.assertEqual(result["fill"], ["features.omit_skill_descriptions", "agents.default_subagent_reasoning_effort"])
        doc = tomllib.loads(result["new_text"])
        self.assertEqual(doc["model"], "gpt-x")
        self.assertEqual(doc["model_reasoning_effort"], "xhigh")
        self.assertEqual(doc["features"], {"memories": True, "omit_skill_descriptions": False})
        self.assertEqual(doc["agents"], {"max_depth": 1, "max_threads": 6,
                                         "default_subagent_reasoning_effort": "medium"})
        self.assertNotIn("compact_prompt", doc, "an OpenAI login never reads it")
        self.assertEqual(doc["mcp_servers"]["toolbox"]["command"], "uabs-toolbox")

    def test_compact_prompt_only_for_a_provider_that_compacts_here(self) -> None:
        self.assertEqual(tomllib.loads(ccd.plan(LOCAL, ["codex"], run=accept)["new_text"])["compact_prompt"], ccd.COMPACT_PROMPT)
        azure = 'model_provider = "work"\n[model_providers.work]\nname = "Azure"\nbase_url = "https://x.openai.azure.com/openai"\n'
        for text in (LIVE, 'model_provider = "openai"\n' + LIVE, azure):
            self.assertNotIn("compact_prompt", ccd.plan(text, ["codex"], run=accept)["fill"])

    def test_a_codex_key_saved_inside_the_block_survives_fix_and_undo(self) -> None:
        old = ccd.add_top_level(LIVE, ["compact_prompt = " + ccd.toml_string(ccd.COMPACT_PROMPT)])
        old = old.replace(ccd.BLOCK_END, 'sandbox_mode = "workspace-write"\n' + ccd.BLOCK_END)
        fixed = ccd.plan(old, ["codex"], run=accept)
        self.assertEqual(len(fixed["retired"]), 1)
        for text in (fixed["new_text"], ccd.strip_managed(old), ccd.strip_managed(old.replace("\n", "\r\n"))):
            doc = tomllib.loads(text)
            self.assertEqual(doc["sandbox_mode"], "workspace-write")
            self.assertNotIn("compact_prompt", doc)
            self.assertNotIn(ccd.BLOCK_BEGIN, text)
        mine = old.replace("Write a handoff", "Write MY handoff")
        self.assertIn("MY handoff", tomllib.loads(ccd.strip_managed(mine))["compact_prompt"])

    def test_a_table_written_inline_is_left_alone(self) -> None:
        text = 'features = { memories = true }\n'
        result = ccd.plan(text, ["codex"], run=accept)
        self.assertIsNone(result["error"])
        self.assertEqual(tomllib.loads(result["new_text"])["features"], {"memories": True})
        self.assertTrue(any(item.startswith("features.omit_skill_descriptions") for item in result["skipped"]))

    def test_second_run_is_a_no_op(self) -> None:
        for text in (LIVE, LOCAL):
            once = ccd.plan(text, ["codex"], run=accept)["new_text"]
            again = ccd.plan(once, ["codex"], run=accept)
            self.assertEqual((again["fill"], again["retired"]), ([], []))
            self.assertEqual(again["new_text"], once)

    def test_user_values_are_never_replaced(self) -> None:
        text = 'model_provider = "lmstudio"\ncompact_prompt = "mine"\n[features]\nomit_skill_descriptions = true\n[agents]\ndefault_subagent_reasoning_effort = "high"\n'
        result = ccd.plan(text, ["codex"], run=accept)
        self.assertEqual(result["fill"], [])
        self.assertEqual(result["new_text"], text)

    def test_compact_prompt_file_counts_as_set(self) -> None:
        text = 'model_provider = "lmstudio"\nexperimental_compact_prompt_file = "C:/x/prompt.md"\n'
        result = ccd.plan(text, ["codex"], run=reject_agents)
        self.assertNotIn("compact_prompt", result["fill"])

    def test_rejected_key_is_skipped_not_written(self) -> None:
        result = ccd.plan(LIVE, ["codex"], run=reject_agents)
        self.assertEqual(result["fill"], ["features.omit_skill_descriptions"])
        self.assertNotIn("default_subagent_reasoning_effort", result["new_text"])
        self.assertTrue(any("default_subagent_reasoning_effort" in item for item in result["skipped"]))

    def test_no_binary_means_no_fill(self) -> None:
        result = ccd.plan(LIVE, [], run=accept)
        self.assertEqual(result["fill"], [])
        self.assertEqual(result["new_text"], LIVE)

    def test_repairs_the_old_template_personality_only(self) -> None:
        text = 'model = "m"\npersonality = "efficient"\nmodel_verbosity = "low"\n'
        result = ccd.plan(text, [], run=accept)
        self.assertEqual(len(result["repair"]), 1)
        self.assertEqual(result["new_text"], 'model = "m"\nmodel_verbosity = "low"\n')
        kept = 'personality = "pragmatic"\n'
        self.assertEqual(ccd.plan(kept, [], run=accept)["new_text"], kept)

    def test_agents_table_is_created_when_absent(self) -> None:
        result = ccd.plan('model = "m"\n', ["codex"], run=accept)
        doc = tomllib.loads(result["new_text"])
        self.assertEqual(doc["agents"], {"default_subagent_reasoning_effort": "medium"})
        self.assertEqual(doc["model"], "m")

    def test_top_level_block_lands_before_the_first_table(self) -> None:
        text = 'model_provider = "lmstudio"\n[features]\nmemories = true\n'
        doc = tomllib.loads(ccd.plan(text, ["codex"], run=accept)["new_text"])
        self.assertIn("compact_prompt", doc)
        self.assertNotIn("compact_prompt", doc["features"])

    def test_crlf_is_preserved(self) -> None:
        text = LIVE.replace("\n", "\r\n")
        new_text = ccd.plan(text, ["codex"], run=accept)["new_text"]
        self.assertNotIn("\n", new_text.replace("\r\n", ""))
        tomllib.loads(new_text)

    def test_invalid_toml_is_left_alone(self) -> None:
        result = ccd.plan("model = \n[broken", ["codex"], run=accept)
        self.assertIsNotNone(result["error"])
        self.assertEqual(result["new_text"], "model = \n[broken")

    def test_final_config_rejected_writes_nothing(self) -> None:
        def run(_binary, text):
            return (False, "boom") if "omit_skill_descriptions" in text and "model =" in text else (True, "")
        result = ccd.plan(LIVE, ["codex"], run=run)
        self.assertIsNotNone(result["error"])
        self.assertEqual(result["new_text"], LIVE)

    def test_undo_removes_exactly_what_was_added(self) -> None:
        for source in (LIVE, LOCAL, 'model = "m"\n', LIVE.replace("\n", "\r\n")):
            filled = ccd.plan(source, ["codex"], run=accept)["new_text"]
            self.assertNotEqual(filled, source)
            self.assertEqual(tomllib.loads(ccd.strip_managed(filled)), tomllib.loads(source))

    def test_undo_keeps_a_table_the_user_started_using(self) -> None:
        filled = ccd.plan('model = "m"\n', ["codex"], run=accept)["new_text"] + "max_depth = 2\n"
        doc = tomllib.loads(ccd.strip_managed(filled))
        self.assertEqual(doc["agents"], {"max_depth": 2})

    def test_opt_out_blocks_fills_but_not_the_repair(self) -> None:
        text = 'personality = "efficient"\n'
        result = ccd.plan(text, ["codex"], run=accept, opted_out=True)
        self.assertEqual(result["fill"], [])
        self.assertEqual(result["new_text"], "")


class CliTests(unittest.TestCase):
    def run_cli(self, home: str, state: str, *argv: str) -> int:
        with mock.patch.dict(os.environ, {"LOCALAPPDATA": state}), \
                mock.patch.object(ccd, "probe", accept), mock.patch("builtins.print"):
            return ccd.main(["--home", home, "--codex", "codex-fake", *argv])

    def test_fix_backs_up_then_undo_restores_and_stays_off(self) -> None:
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as state:
            config = Path(home) / "config.toml"
            config.write_bytes(LOCAL.encode("utf-8"))
            self.assertEqual(self.run_cli(home, state), 0)
            self.assertEqual(config.read_bytes(), LOCAL.encode("utf-8"), "a report must not write")
            self.assertEqual(self.run_cli(home, state, "--fix"), 0)
            self.assertIn("compact_prompt", config.read_text(encoding="utf-8"))
            self.assertEqual(len(list(Path(home).glob("config.toml.before-codex-defaults-*.bak"))), 1)
            self.assertEqual(self.run_cli(home, state, "--undo"), 0)
            self.assertEqual(tomllib.loads(config.read_text(encoding="utf-8")), tomllib.loads(LOCAL))
            self.assertEqual(self.run_cli(home, state, "--fix"), 0)
            self.assertNotIn("compact_prompt", config.read_text(encoding="utf-8"), "--undo must stay off")
            self.assertEqual(self.run_cli(home, state, "--fix", "--force"), 0)
            self.assertIn("compact_prompt", config.read_text(encoding="utf-8"))

    def test_each_codex_home_keeps_its_own_record(self) -> None:
        with tempfile.TemporaryDirectory() as one, tempfile.TemporaryDirectory() as two, tempfile.TemporaryDirectory() as state:
            for home in (one, two):
                (Path(home) / "config.toml").write_bytes(LIVE.encode("utf-8"))
            old = {"schema": 1, "config": str(Path(one) / "config.toml"), "opted_out": True, "added": []}
            receipt = Path(state) / "Ultimate-AI-Starter-Bundle" / "codex-config-defaults.json"
            receipt.parent.mkdir()
            receipt.write_text(json.dumps(old), encoding="utf-8")
            for home in (one, two):
                self.assertEqual(self.run_cli(home, state, "--fix"), 0)
            self.assertEqual((Path(one) / "config.toml").read_bytes(), LIVE.encode("utf-8"), "an older opt-out was forgotten")
            self.assertIn("omit_skill_descriptions", (Path(two) / "config.toml").read_text(encoding="utf-8"))
            with mock.patch.dict(os.environ, {"LOCALAPPDATA": state}):
                self.assertTrue(ccd.read_receipt(old["config"])["opted_out"])
                self.assertFalse(ccd.read_receipt(str(Path(two) / "config.toml"))["opted_out"])

    def test_missing_config_is_not_an_error(self) -> None:
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as state:
            self.assertEqual(self.run_cli(home, state, "--fix"), 0)
            self.assertFalse((Path(home) / "config.toml").exists())


class TemplateTests(unittest.TestCase):
    def test_starter_template_has_no_rejected_key(self) -> None:
        template = ROOT / "1-TAILORED-PROVIDER-TREES" / "Codex" / "COPY-TO-PROVIDER-HOME" / "config.toml"
        text = template.read_text(encoding="utf-8")
        self.assertIsNone(ccd.BAD_PERSONALITY.search(text))
        self.assertNotIn("personality", tomllib.loads(text))

    @unittest.skipUnless(ccd.find_codex_binaries(), "no Codex binary on this machine")
    def test_installed_codex_loads_the_template_and_the_filled_template(self) -> None:
        template = ROOT / "1-TAILORED-PROVIDER-TREES" / "Codex" / "COPY-TO-PROVIDER-HOME" / "config.toml"
        text = template.read_text(encoding="utf-8")
        binaries = ccd.find_codex_binaries()
        ok, why = ccd.accepted_by_all(binaries, text)
        self.assertTrue(ok, why)
        result = ccd.plan(text, binaries)
        self.assertIsNone(result["error"])
        ok, why = ccd.accepted_by_all(binaries, result["new_text"])
        self.assertTrue(ok, why)


if __name__ == "__main__":
    unittest.main()
