"""The Codex roster: every agent on the main model today, a sibling of the same generation when Codex lists one."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "TOOLS"))
sys.dont_write_bytecode = True

import build_provider_agents  # noqa: E402
import codex_models as cm  # noqa: E402

LEVELS = [{"effort": e} for e in ("low", "medium", "high", "xhigh", "max")]


def model(slug, visibility="list", protocol="v2", levels=LEVELS):
    return {"slug": slug, "visibility": visibility, "multi_agent_version": protocol, "supported_reasoning_levels": levels}


TODAY = [model("gpt-6.3-astra"), model("gpt-6.2-astra"), model("gpt-6.2-sol"), model("gpt-6.1-terra"), model("gpt-6-luna"),
         model("gpt-reserve", "hide", "v1"), model("codex-auto-review", "hide", "v1")]


def picked(*more, owner=None):
    result = cm.choose({"models": TODAY + list(more)}, owner or {})
    return {role: (row["model"], row["effort"]) for role, row in result["roles"].items()}, result["notes"]


class CodexModels(unittest.TestCase):
    def test_today_every_agent_is_the_main_model(self):
        roles, notes = picked()
        self.assertEqual(roles, {role: (cm.MAIN, effort) for role, effort in cm.BASE.items()})
        self.assertEqual(notes, [])
        shipped = {role: spec[:2] for role, spec in build_provider_agents.PLAN["Codex"].items()}
        self.assertEqual(shipped, roles)

    def test_siblings_of_the_generation_take_the_roles_they_fit(self):
        roles, _ = picked(model("gpt-6.3-sol"))
        self.assertEqual(roles["worker"], ("gpt-6.3-sol", "high"))
        self.assertEqual(roles["explorer"], ("gpt-6.3-sol", "medium"))
        self.assertEqual(roles["runner"], (cm.MAIN, "low"))
        roles, notes = picked(model("gpt-6.3-sol"), model("gpt-6.3-terra"), model("gpt-6.3-luna"))
        self.assertEqual({r: m for r, (m, _) in roles.items()}, {"worker": "gpt-6.3-sol", "verifier": cm.MAIN, "researcher": "gpt-6.3-terra",
                                                                 "explorer": "gpt-6.3-luna", "runner": "gpt-6.3-luna"})
        self.assertEqual(notes, [])
        # A later sibling replaces an earlier one; the number is compared as a number.
        self.assertEqual(picked(model("gpt-6.4-sol"), model("gpt-6.10-sol"), model("gpt-6.3-sol"))[0]["worker"][0], "gpt-6.10-sol")

    def test_what_is_never_chosen(self):
        for row in (model("gpt-6.2-sol"), model("gpt-6.3-sol", "hide"), model("gpt-6.3-sol", protocol="v1"), model("gpt-6.3-sol-preview")):
            self.assertEqual(picked(row)[0]["worker"][0], cm.MAIN, row)
        roles, notes = picked(model("gpt-6.4-astra"), model("gpt-6.3-nova"))
        self.assertEqual({m for m, _ in roles.values()}, {cm.MAIN})
        self.assertIn("gpt-6.4-astra is listed", notes[0])
        self.assertIn("gpt-6.3-nova", notes[1])

    def test_the_verifier_never_leaves_the_main_model_by_itself(self):
        every = [model("gpt-6.%d-%s" % (n, f)) for n in (3, 4) for f in ("sol", "terra", "luna")]
        self.assertEqual(picked(*every)[0]["verifier"], (cm.MAIN, "medium"))

    def test_effort_fits_the_model(self):
        self.assertEqual(picked(model("gpt-6.3-sol", levels=LEVELS[:2]))[0]["worker"], ("gpt-6.3-sol", "medium"))
        self.assertEqual(picked(model("gpt-6.3-sol", levels=LEVELS[3:]))[0]["worker"], ("gpt-6.3-sol", "xhigh"))
        for unreadable in ([], None, 3, {"low": 1}):
            self.assertEqual(picked(model("gpt-6.3-sol", levels=unreadable))[0]["worker"], ("gpt-6.3-sol", "high"))

    def test_the_owner_decides(self):
        sol = model("gpt-6.3-sol")
        self.assertEqual({m for m, _ in picked(sol, owner={"adopt": False})[0].values()}, {cm.MAIN})
        roles, _ = picked(sol, owner={"worker": cm.MAIN, "runner": {"model": "gpt-6-luna", "effort": "medium"}})
        self.assertEqual((roles["worker"][0], roles["runner"]), (cm.MAIN, ("gpt-6-luna", "medium")))
        roles, notes = picked(owner={"worker": "gpt-6.3-sol"})
        self.assertEqual(roles["worker"][0], cm.MAIN)
        self.assertIn("does not list", notes[0])

    def test_no_or_damaged_model_list_keeps_the_main_model(self):
        for cache in (None, {}, {"models": None}, {"models": ["x", {}, {"slug": 3}]}, [1]):
            result = cm.choose(cache)
            self.assertEqual({row["model"] for row in result["roles"].values()}, {cm.MAIN})
            self.assertTrue(result["notes"])

    def test_without_a_usable_list_no_agent_moves(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            (home / "agents").mkdir()
            for path in (ROOT / "BUNDLED-TOOLS" / "provider-agents" / "Codex").glob("*.toml"):
                (home / "agents" / path.name).write_bytes(path.read_bytes())
            sol = model("gpt-6.3-sol")
            self.assertTrue(cm.apply(home, {"models": TODAY + [sol]}, {})["changed"])
            moved = {p.name: p.read_bytes() for p in (home / "agents").iterdir()}
            (home / "models_cache.json").write_text('{"models": [{"slug": "gpt-6.3-a', encoding="utf-8")
            for cache in (None, {}, {"models": 5}, {"models": []}, {"models": [sol]}):  # None reads the cut-off file
                for owner in ({}, {"worker": "gpt-6.3-nosuch"}):
                    result = cm.apply(home, cache, owner)
                    self.assertEqual(result["changed"], [], (cache, owner))
                    self.assertTrue(result["notes"])
            self.assertEqual({p.name: p.read_bytes() for p in (home / "agents").iterdir()}, moved)
            self.assertEqual(cm.apply(home, {"models": [sol]}, {"verifier": "gpt-6.3-sol"})["changed"],
                             ["verifier: gpt-6.3-astra -> gpt-6.3-sol (medium)"], "a listed choice of the owner still applies")

    def test_files_move_there_and_back_and_the_users_own_is_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            (home / "agents").mkdir()
            source = ROOT / "BUNDLED-TOOLS" / "provider-agents" / "Codex"
            before = {p.name: p.read_bytes() for p in source.glob("*.toml")}
            before["explorer.toml"] = before["explorer.toml"].replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
            before["runner.toml"] = b'name = "runner"\nmodel = "my-own"\nmodel_reasoning_effort = "low"\n'
            for name, data in before.items():
                (home / "agents" / name).write_bytes(data)
            siblings = {"models": TODAY + [model("gpt-6.3-sol"), model("gpt-6.3-luna")]}
            changed = cm.apply(home, siblings, {})["changed"]
            self.assertEqual([line.split(":")[0] for line in changed], ["worker", "researcher", "explorer"])
            for name, data in before.items():
                now = (home / "agents" / name).read_bytes()
                differs = [(a, b) for a, b in zip(data.split(b"\n"), now.split(b"\n")) if a != b]
                self.assertEqual(len(data.split(b"\n")), len(now.split(b"\n")))
                self.assertLessEqual(len(differs), 2, name)
                self.assertTrue(all(a.startswith(b"model") for a, _ in differs), name)
            self.assertEqual((home / "agents" / "runner.toml").read_bytes(), before["runner.toml"])
            self.assertEqual(cm.apply(home, siblings, {})["changed"], [])
            cm.apply(home, {"models": TODAY}, {})
            self.assertEqual({p.name: p.read_bytes() for p in (home / "agents").iterdir()}, before)

    def test_command_line_check(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            (home / "agents").mkdir()
            (home / "agents" / "worker.toml").write_bytes((ROOT / "BUNDLED-TOOLS/provider-agents/Codex/worker.toml").read_bytes())
            (home / "models_cache.json").write_text(json.dumps({"models": TODAY + [model("gpt-6.3-sol")]}), encoding="utf-8")
            os.environ["UABS_CODEX_MODELS"] = str(home / "none.json")
            out = io.StringIO()
            try:
                with contextlib.redirect_stdout(out):
                    codes = [cm.main([flag, "--codex-home", folder]) for flag in ("--check", "--apply", "--check")]
            finally:
                del os.environ["UABS_CODEX_MODELS"]
            self.assertEqual(codes, [1, 0, 0])
            self.assertIn("changed  worker: gpt-6.3-astra -> gpt-6.3-sol (high)", out.getvalue())

    def test_the_daily_scan_applies_it_and_the_hint_says_so_for_two_days(self):
        import upstream_watch as uw
        moved = {"changed": ["worker: gpt-6.3-astra -> gpt-6.3-sol (high)"]}
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(cm, "apply", return_value=moved) as applied, \
                mock.patch.object(uw, "discover_forges", return_value=([], [])), mock.patch.object(uw, "find_bundle_root", return_value=None):
            cache = str(Path(folder) / "cache.json")
            uw.scan(offline=True, now=1000.0, path=cache)
            uw.scan(catalog=False, now=1000.0, path=cache)
            applied.assert_not_called()
            uw.scan(now=1000.0, path=cache)
            self.assertIn("gpt-6.3-sol", uw.hint_line(path=cache, now=1000.0 + 3600, cwd=folder))
            applied.side_effect = OSError("no Codex here")
            uw.scan(now=2000.0, path=cache)
            self.assertIn("gpt-6.3-sol", uw.hint_line(path=cache, now=2000.0, cwd=folder))
            self.assertIn("CODEX AGENTS moved", uw.report_text(uw.read_cache(cache), now=2000.0, path=cache))
            self.assertEqual(uw.hint_line(path=cache, now=1000.0 + 49 * 3600, max_age_hours=99, cwd=folder), "")


if __name__ == "__main__":
    unittest.main(verbosity=1)
