"""Domain skill families leave the listing, never the machine; a user's choice always wins.

Runs standalone (`python TESTS/test_skill_scope.py`) and under pytest.
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "TOOLS"))

import skill_scope as ss  # noqa: E402

POLICY = {
    "schema": 1,
    "protected": "(?i)adult|sexlab",
    "families": {
        "roblox": {"prefixes": ["roblox-"], "keep_described": ["roblox-game-development"]},
        "skyrim": {"prefixes": ["skyrim-"], "names": ["spid-authoring", "fictional-adult-modding"],
                   "keep_described": []},
    },
    "claude": {"name_only": ["roblox"]},
    "hermes": {"families": ["roblox", "skyrim"], "profiles": {"roblox": ["roblox"], "skyrim": ["skyrim"]}},
}


def skill(root, name, description="does one thing"):
    folder = os.path.join(root, name)
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "SKILL.md"), "w", encoding="utf-8") as handle:
        handle.write("---\nname: %s\ndescription: %s\n---\nbody\n" % (name, description))


class Box:
    def __init__(self, case):
        self.temp = tempfile.TemporaryDirectory()
        case.addCleanup(self.temp.cleanup)
        self.root = self.temp.name
        self.claude = os.path.join(self.root, "claude")
        self.local = os.path.join(self.root, "local")
        for name in ("roblox-game-development", "roblox-ui", "roblox-data-stores", "skyrim-nif",
                     "adult-roblox-thing", "code-review"):
            skill(os.path.join(self.claude, "skills"), name, "x" * 50)
        patcher = mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": self.claude, "LOCALAPPDATA": self.local})
        patcher.start()
        case.addCleanup(patcher.stop)

    def settings(self):
        with open(os.path.join(self.claude, "settings.json"), encoding="utf-8") as handle:
            return json.load(handle)

    def write_settings(self, data):
        os.makedirs(self.claude, exist_ok=True)
        with open(os.path.join(self.claude, "settings.json"), "w", encoding="utf-8") as handle:
            json.dump(data, handle)


def run(*args):
    with mock.patch.object(ss, "load_policy", lambda *a, **k: json.loads(json.dumps(POLICY))), \
            mock.patch.object(ss, "hermes_exe", lambda root: None):
        with contextlib.redirect_stdout(io.StringIO()):
            return ss.main(list(args) + ["--provider", "claude", "--json"])


class Claude(unittest.TestCase):
    def test_specialists_go_name_only_and_the_router_keeps_its_description(self):
        box = Box(self)
        box.write_settings({"theme": "dark", "skillOverrides": {"roblox-ui": "off"}})
        run("--fix")
        overrides = box.settings()["skillOverrides"]
        self.assertEqual(overrides["roblox-data-stores"], "name-only")
        self.assertNotIn("roblox-game-development", overrides)
        self.assertNotIn("adult-roblox-thing", overrides, "protected names are never touched")
        self.assertNotIn("skyrim-nif", overrides, "families outside the Claude policy stay described")
        self.assertEqual(overrides["roblox-ui"], "off", "the user's own value wins")
        self.assertEqual(box.settings()["theme"], "dark")
        backups = [n for n in os.listdir(box.claude) if n.startswith("settings.json.before-skill-scope-")]
        self.assertTrue(backups)

    def test_a_second_fix_with_nothing_to_change_writes_nothing(self):
        # A no-op install: settings.json and the receipt keep their bytes (the
        # receipt used to be rewritten with a fresh "updated" stamp every run).
        box = Box(self)
        box.write_settings({"theme": "dark"})
        run("--fix")
        paths = [os.path.join(box.claude, "settings.json"), ss.receipt_path()]
        before = [open(p, "rb").read() for p in paths]
        stamps = [os.stat(p).st_mtime_ns for p in paths]
        run("--fix")
        self.assertEqual([open(p, "rb").read() for p in paths], before)
        self.assertEqual([os.stat(p).st_mtime_ns for p in paths], stamps)

    def test_undo_removes_only_what_it_added_and_stays_off(self):
        box = Box(self)
        box.write_settings({"skillOverrides": {"code-review": "user-invocable-only"}})
        run("--fix")
        run("--undo")
        self.assertEqual(box.settings()["skillOverrides"], {"code-review": "user-invocable-only"})
        run("--fix")
        self.assertNotIn("roblox-data-stores", box.settings()["skillOverrides"], "--undo is remembered")
        run("--fix", "--force")
        self.assertEqual(box.settings()["skillOverrides"]["roblox-data-stores"], "name-only")

    def test_a_skill_that_leaves_the_family_is_given_back(self):
        box = Box(self)
        box.write_settings({})
        run("--fix")
        import shutil
        shutil.rmtree(os.path.join(box.claude, "skills", "roblox-ui"))
        run("--fix")
        self.assertNotIn("roblox-ui", box.settings()["skillOverrides"])


    def test_app_skills_are_scoped_without_a_folder(self):
        policy = dict(POLICY, families=dict(POLICY["families"], app={"host": True, "names": ["steward", "adult-x"], "keep_described": []}),
                      claude={"name_only": ["roblox", "app"]})
        box = Box(self)
        box.write_settings({})
        with mock.patch.dict(globals(), {"POLICY": policy}):
            run("--fix")
        overrides = box.settings()["skillOverrides"]
        self.assertEqual(overrides["steward"], "name-only")
        self.assertNotIn("adult-x", overrides)

    def test_renamed_and_unplaced_skills_are_reported(self):
        policy = json.loads(json.dumps(POLICY))
        policy["families"]["unity"] = {"names": ["ui", "sprites", "audio"], "keep_described": ["create-ui"]}
        gone, unplaced = ss.policy_gaps(policy, {"sprites", "audio", "create-ui", "create-xr", "roblox-ui", "mine", "adult-x"}, {"mine"})
        self.assertEqual(gone, ["ui (unity)"])
        self.assertEqual(unplaced, ["create-xr"])
        # A PC without that owner's skills is not told that all of them are gone.
        self.assertEqual(ss.policy_gaps(policy, {"mine"}, {"mine"}), ([], []))


class Hermes(unittest.TestCase):
    def test_each_profile_disables_the_families_that_are_not_its_own(self):
        with tempfile.TemporaryDirectory() as root:
            for profile in ("roblox", "skyrim", "web"):
                for name in ("roblox-ui", "skyrim-nif", "spid-authoring", "fictional-adult-modding", "web-dev"):
                    skill(os.path.join(root, "profiles", profile, "skills"), name)
            state = {os.path.join(root, "profiles", "web"): {"spid-authoring", "mine"}}
            plan = ss.hermes_plan(json.loads(json.dumps(POLICY)), {"hermes": {}}, root,
                                  lambda home: set(state.get(home, set())))
            rows = {row["profile"]: row for row in plan["profiles"]}
            self.assertEqual(rows["roblox"]["add"], ["skyrim-nif", "spid-authoring"])
            self.assertEqual(rows["skyrim"]["add"], ["roblox-ui"])
            self.assertEqual(rows["web"]["add"], ["roblox-ui", "skyrim-nif"], "already disabled is not re-added")
            for row in rows.values():
                self.assertNotIn("fictional-adult-modding", row["add"])
                self.assertNotIn("web-dev", row["add"])

    def test_hermes_trash_folder_is_not_a_profile(self):
        with tempfile.TemporaryDirectory() as root:
            for profile in (".deleted", "web"):
                skill(os.path.join(root, "profiles", profile, "skills"), "roblox-ui")
            plan = ss.hermes_plan(json.loads(json.dumps(POLICY)), {"hermes": {}}, root, lambda home: set())
            self.assertEqual([row["profile"] for row in plan["profiles"]], ["web"])

    def test_profile_scoped_home_resolves_to_the_root(self):
        with mock.patch.dict(os.environ, {"HERMES_HOME": os.path.join("C:\\", "h", "profiles", "skyrim")}):
            self.assertEqual(os.path.normcase(ss.hermes_root()), os.path.normcase(os.path.join("C:\\", "h")))


class Policy(unittest.TestCase):
    def test_shipped_policy_loads_and_protects_adult_skills(self):
        policy = ss.load_policy()
        installed = {"fictional-adult-modding", "skyrim-sexlab-to-ostim-modernization", "spid-authoring",
                     "adult-character-sheet", "roblox-ui", "replica-recon", "replica-diff"}
        skyrim = ss.members(policy, "skyrim", installed)
        self.assertIn("spid-authoring", skyrim)
        self.assertNotIn("fictional-adult-modding", skyrim)
        self.assertNotIn("skyrim-sexlab-to-ostim-modernization", skyrim)
        for family in policy["families"]:
            self.assertNotIn("adult-character-sheet", ss.members(policy, family, installed))
        self.assertIn("replica-recon", policy["families"]["replica"]["keep_described"])

    def test_installed_forge_pack_list_wins_over_the_fallback(self):
        """Skyrim Forge 6.15 moved seven skills to houseCARL and renamed oar-authoring;
        the Forge's PACK.json is the source, PACKS.json only the fallback."""
        with tempfile.TemporaryDirectory() as forge:
            pack = os.path.join(forge, "integrations", "skyrim-pack")
            os.makedirs(pack)
            with open(os.path.join(pack, "PACK.json"), "w", encoding="utf-8") as handle:
                json.dump({"skills": ["skyrim-brand-new"],
                           "housecarl": {"skills": {"names": ["open-animation-replacer"]}}}, handle)
            with mock.patch.dict(os.environ, {"SKYRIM_FORGE_ROOT": forge}):
                names = set(ss.load_policy()["families"]["skyrim"]["names"])
            self.assertEqual(names, {"skyrim-brand-new", "open-animation-replacer"})
            with open(os.path.join(pack, "PACK.json"), "w", encoding="utf-8") as handle:
                handle.write("{broken")
            with mock.patch.dict(os.environ, {"SKYRIM_FORGE_ROOT": forge}):
                fallback = set(ss.load_policy()["families"]["skyrim"]["names"])
        with mock.patch.dict(os.environ, {"SKYRIM_FORGE_ROOT": ""}):
            self.assertEqual(set(ss.load_policy()["families"]["skyrim"]["names"]), fallback)
        self.assertIn("open-animation-replacer", fallback)
        self.assertNotIn("oar-authoring", fallback)


class Robustness(unittest.TestCase):
    def test_unparseable_settings_are_refused_not_overwritten(self):
        """T09: --fix must not replace a settings.json it could not parse."""
        box = Box(self)
        os.makedirs(box.claude, exist_ok=True)
        path = os.path.join(box.claude, "settings.json")
        broken = '{"theme": "dark", "hooks": {,}'
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(broken)
        code = run("--fix")
        self.assertNotEqual(code, 0, "an unparseable settings.json must fail the run")
        with open(path, encoding="utf-8") as handle:
            self.assertEqual(handle.read(), broken, "the file must be left byte-for-byte")
        self.assertFalse([n for n in os.listdir(box.claude) if "before-skill-scope" in n])

    def test_hermes_receipt_records_profiles_changed_before_a_failure(self):
        """T09: if profile two fails, --undo must still know profile one changed."""
        box = Box(self)
        hroot = os.path.join(box.root, "hermes")
        for profile in ("alpha", "beta"):
            skill(os.path.join(hroot, "profiles", profile, "skills"), "roblox-ui")
        calls = []

        def fake_disabled(runtime, home, wanted=None):
            if wanted is None:
                return set()
            calls.append(home)
            if len(calls) == 2:
                raise RuntimeError("hermes crashed")
            return set()

        with (mock.patch.dict(os.environ, {"HERMES_HOME": hroot}),
              mock.patch.object(ss, "load_policy", lambda *a, **k: json.loads(json.dumps(POLICY))),
              mock.patch.object(ss, "hermes_exe", lambda root: "hermes.exe"),
              mock.patch.object(ss, "hermes_runtime", lambda exe: ["py"]),
              mock.patch.object(ss, "gateway_running", lambda exe: False),
              mock.patch.object(ss, "hermes_disabled", fake_disabled)):
            with contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaises(RuntimeError):
                    ss.main(["--fix", "--provider", "hermes", "--json"])
        with open(ss.receipt_path(), encoding="utf-8") as handle:
            receipt = json.load(handle)
        self.assertEqual(receipt["hermes"].get("alpha"), ["roblox-ui"])

    def test_gateway_running_honors_installer_env_flag(self):
        with (mock.patch.dict(os.environ, {"UABS_HERMES_GATEWAY_LIVE": "0"}),
              mock.patch.object(ss.subprocess, "run", side_effect=AssertionError("should not spawn hermes"))):
            self.assertFalse(ss.gateway_running("hermes.exe"))
        with (mock.patch.dict(os.environ, {"UABS_HERMES_GATEWAY_LIVE": "1"}),
              mock.patch.object(ss.subprocess, "run", side_effect=AssertionError("should not spawn hermes"))):
            self.assertTrue(ss.gateway_running("hermes.exe"))


class Codex(unittest.TestCase):
    def test_the_shipped_policy_disables_nothing_and_gives_back_what_an_older_one_did(self):
        """Codex refuses to call a disabled skill even by exact name."""
        policy = ss.load_policy()
        self.assertEqual(policy["codex"]["disabled"], [])
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as skills:
            skill(skills, "roblox-ui")
            cfg = os.path.join(home, "config.toml")
            with open(cfg, "w", encoding="utf-8") as handle:
                handle.write('model = "m"\n\n%s\n[[skills.config]]\nname = "roblox-ui"\nenabled = false\n%s\n' % (ss.CODEX_BEGIN, ss.CODEX_END))
            receipt = {"codex": {"managed": ["roblox-ui"]}}
            plan = ss.codex_plan(policy, receipt, home=home, roots=[skills])
            self.assertEqual((plan["desired"], plan["remove"]), ([], ["roblox-ui"]))
            ss.codex_apply(plan, receipt)
            with open(cfg, encoding="utf-8") as handle:
                self.assertEqual(handle.read(), 'model = "m"\n')

    def test_codex_writes_reversible_skills_config_and_keeps_user_entries(self):
        box = Box(self)
        codex_dir = os.path.join(box.root, "codex")
        agents_skills = os.path.join(box.root, ".agents", "skills")
        os.makedirs(codex_dir, exist_ok=True)
        for name in ("roblox-game-development", "roblox-ui", "skyrim-nif", "adult-roblox-thing", "systematic-debugging"):
            skill(agents_skills, name, "desc")
        cfg = os.path.join(codex_dir, "config.toml")
        initial = 'model = "gpt-5"\n\n[[skills.config]]\nname = "roblox-ui"\nenabled = true\n'
        with open(cfg, "w", encoding="utf-8") as handle:
            handle.write(initial)
        with (mock.patch.dict(os.environ, {"CODEX_HOME": codex_dir, "LOCALAPPDATA": box.local}),
              mock.patch.object(ss, "load_policy", lambda *a, **k: json.loads(json.dumps(dict(POLICY, codex={"disabled": ["roblox", "skyrim"]})))),
              mock.patch.object(ss, "codex_skills_roots", lambda: [agents_skills])):
            receipt = ss.read_receipt()
            plan = ss.codex_plan(ss.load_policy(), receipt)
            self.assertEqual(plan["desired"], ["skyrim-nif"])
            self.assertEqual(plan["user_overrides"], ["roblox-ui"])
            ss.codex_apply(plan, receipt)
            with open(cfg, encoding="utf-8") as handle:
                after = handle.read()
            self.assertIn(ss.CODEX_BEGIN, after)
            self.assertIn('name = "skyrim-nif"', after)
            self.assertNotIn("adult-roblox-thing", after)
            self.assertNotIn("roblox-game-development", after)
            self.assertNotIn("systematic-debugging", after)
            ss.codex_apply(plan, receipt, undo=True)
            with open(cfg, encoding="utf-8") as handle:
                undone = handle.read()
            self.assertNotIn(ss.CODEX_BEGIN, undone)
            self.assertIn('name = "roblox-ui"', undone)
            self.assertIn('model = "gpt-5"', undone)


if __name__ == "__main__":
    unittest.main()
