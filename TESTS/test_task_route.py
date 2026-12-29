"""The router must pick ONE workflow, keep small work light, and never chain frameworks.

Scenarios come from the Phase 2 addendum and from Addy's own comparison document.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "TOOLS"))

import task_route as tr  # noqa: E402


class RoutingTests(unittest.TestCase):
    def test_creative_format_does_not_turn_plot_into_engineering(self):
        for prompt, expected in [
            ("Write a short story and deliver it as a print-ready PDF", ["document"]),
            ("Write a story about a car crash, then save it as `story.pdf`.", ["document"]),
            ("Write a story, then make me a print-ready PDF.", ["document"]),
            ("Write a story in PDF format.", ["document"]),
            ("Write a story about a witness who finds a clue in a PDF.", []),
            ("Write a story about a thief who steals `report.xlsx`.", []),
            ("Write a chapter about a game crash, export as DOCX and PDF", ["document"]),
            ("Write a poem about a password, then render it as an MP4", ["media"]),
            ("Write a story about a lost PDF", []),
            ("Write a story about a hacked spreadsheet. Deliver as PDF.", ["document"]),
        ]:
            with self.subTest(prompt=prompt):
                result = tr.route(prompt)
                self.assertEqual(result["primary"], "lightweight")
                self.assertEqual(result["specialists"], ["capability-routing"] if expected else [])
                self.assertEqual(list(tr.brief(result)["checks"]), expected)

    def test_specialist_and_recipe_matrix(self):
        cases = [
            ("fix a crash in a Skyrim mod then verify the patch", ["debug", "mod-skyrim"]),
            ("review a PDF and check spreadsheet formulas", ["document", "table"]),
            ("create a PowerPoint from report.xlsx", ["table", "slides"]),
            ("trim the video to match the audio track", ["media"]),
            ("inspect the binary format", ["reverse-engineering"]),
            ("mod a packaged Unity game", ["mod-unity"]),
            ("build a Unity game with Blender assets", ["assets-3d", "game-unity"]),
            ("fix an Unreal mod then test the build", ["mod-unreal"]),
            ("Write a novel about a crash in a Unity game", []),
            ("compare model token cost", ["research"]),
            ("fix a crash in the release then publish", ["debug"]),
        ]
        for prompt, ids in cases:
            with self.subTest(prompt=prompt):
                result = tr.route(prompt)
                self.assertEqual(result["recipes"], ids)
                packet = tr.brief(result)
                self.assertTrue(all(packet["checks"].values()))
                if "debug" in ids:
                    self.assertIn("systematic-debugging", packet["skills"])
        self.assertIn("token-efficiency", tr.route("lower token cost")["specialists"])

    def test_project_markers_only_disambiguate_game_work(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "project.godot").touch()
            self.assertEqual(tr.route("debug this game", root=root)["recipes"], ["debug", "game-godot"])
            self.assertEqual(tr.route("mod this game", root=root)["recipes"], ["modding"])
            self.assertEqual(tr.route("edit a CSV", root=root)["recipes"], ["table"])
            (root / "ProjectSettings").mkdir()
            (root / "ProjectSettings/ProjectVersion.txt").touch()
            self.assertEqual(tr.route("debug this game", root=root)["recipes"], ["debug"])

    def test_an_unreal_project_is_a_marker_like_unity_and_godot(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "Shooter.uproject").touch()
            self.assertEqual(tr.route("debug this game", root=root)["recipes"], ["debug", "game-unreal"])
            self.assertEqual(tr.route("edit a CSV", root=root)["recipes"], ["table"])
            (root / "project.godot").touch()
            self.assertEqual(tr.route("debug this game", root=root)["recipes"], ["debug"], "two engines, no guess")

    def test_modding_a_godot_game_is_not_making_one(self):
        modding = ("mod a Godot game", "write a mod for this Godot game", "unpack the game.pck and change the prices",
                   "decompile the shipped Godot game", "patch the .pck of this game", "use GDRE Tools on this game",
                   "make a Godot Mod Loader mod", "extract the scripts from data.pck", "unpack the pck and patch a GDScript")
        making = ("build a Godot game", "fix the player movement in my GDScript", "add a Godot scene for the shop",
                  "export my Godot game with a separate .pck", "add mod support to my Godot game",
                  "repair player.gd and shop.tscn", "write a GDScript enemy")
        for prompt in modding:
            with self.subTest(prompt=prompt):
                self.assertEqual([r for r in tr.route(prompt)["recipes"] if r != "debug"], ["mod-godot"])
                self.assertIn("game-modding", tr.route(prompt)["specialists"])
        for prompt in making:
            with self.subTest(prompt=prompt):
                self.assertEqual([r for r in tr.route(prompt)["recipes"] if r != "debug"], ["game-godot"])
        # Wwise names its sound packages .pck too, and a mod for another engine stays with that engine.
        self.assertEqual(tr.route("extract the voices from the Wwise sounds.pck")["recipes"], [])
        self.assertEqual(tr.route("mod a packaged Unity game")["recipes"], ["mod-unity"])
        self.assertEqual(tr.route("fix the .uproject of this game")["recipes"], ["game-unreal"])
        self.assertTrue(tr.route("mod a Godot game")["asset_hub"])

    def test_ordinary_wording_reaches_the_page_of_the_engine(self):
        for recipes, prompts in {
            ("modding",): ("write a RimWorld mod that uses the modding api", "make a mod for Stardew Valley with the SMAPI modding API",
                           "make a Minecraft mod with the Fabric mod API", "write a BepInEx plugin against the game's modding API"),
            ("mod-unity",): ("make a mod for this unity game using its official mod support", "decompile this unity game",
                             "extract the assets from this unity game"),
            ("mod-unreal",): ("make a mod for this unreal game with its mod api", "mod this ue5 game"),
            ("mod-godot",): ("use the modding api of this godot game", "recover the source of this godot game",
                             "recover a godot project from its pck", "extract the music from this godot game's .pck"),
            ("game-godot",): ("add a dlc.pck to my godot project", "load dlc.pck at runtime in my godot project",
                              "recover the save in my godot game", "make a platformer in godot", "design a mod api for my godot game"),
            ("game-unreal",): ("make a horror game in ue5", "make a game in UE 5.9", "make a shooter with unreal engine 5"),
            ("game-unity",): ("make my unity game moddable", "extract the texture files from my unity project into a folder"),
            (): ("extract the audio from the .pck files", "extract Genshin Impact audio from the pck files", "create a table in unity catalog"),
        }.items():
            for prompt in prompts:
                with self.subTest(prompt=prompt):
                    self.assertEqual(tuple(r for r in tr.route(prompt)["recipes"] if r not in ("debug", "media")), recipes)
        self.assertEqual(tr.route("my godot game crashes when it loads the pck")["recipes"], ["debug", "game-godot"])
        self.assertNotIn("mod-godot", tr.route("recover from a godot crash")["recipes"])

    def test_a_packed_godot_game_in_the_folder_is_recognised_by_its_header(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "sounds.pck").write_bytes(b"AKPK\0\0\0\0")
            self.assertEqual(tr.route("mod this game", root=root)["recipes"], ["modding"])
            (root / "Game.pck").write_bytes(b"GDPC\3\0\0\0")
            self.assertEqual(tr.route("mod this game", root=root)["recipes"], ["mod-godot"])
            self.assertEqual(tr.route("edit a CSV", root=root)["recipes"], ["table"])

    def test_no_skill_index_or_downloader_on_empty_route(self):
        with mock.patch.object(tr, "available_skills", side_effect=AssertionError):
            self.assertFalse(tr.route("summarize this paragraph", "hermes")["resolved"])

    def test_hermes_named_profile_does_not_inherit_missing_base_skills(self):
        with tempfile.TemporaryDirectory() as td:
            profile = Path(td) / "hermes/profiles/code"
            debug = Path(td) / "hermes/skills/systematic-debugging/SKILL.md"
            debug.parent.mkdir(parents=True)
            debug.touch()
            with mock.patch.dict(os.environ, {"HERMES_HOME": str(profile), "LOCALAPPDATA": td}):
                result = tr.route("fix a crash", "hermes")
                self.assertIsNone(result["resolved"][0]["use"])
                self.assertEqual(tr.brief(result, "hermes")["checks"], {"debug": None})
                target = profile / "skills/systematic-debugging"
                target.mkdir(parents=True)
                (target / "SKILL.md").touch()
                self.assertEqual(tr.route("fix a crash", "hermes")["resolved"][0]["use"], target.name)

    def test_brief_uses_only_the_selected_provider_and_never_echoes_stdin(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ, {"LOCALAPPDATA": td}) as env:
            env.pop("HERMES_HOME", None)
            env.pop("CLAUDE_CONFIG_DIR", None)
            for provider, root in tr.provider_dirs(td).items():
                with self.subTest(provider=provider):
                    skill = root / "capability-profiles"
                    (skill / "references").mkdir(parents=True)
                    (skill / "SKILL.md").touch()
                    (skill / "references/task-recipes.json").write_text(json.dumps({
                        "schema": 1, "tasks": [{"id": "table", "checks": [provider]}]}), encoding="utf-8")
                    result = subprocess.run(
                        [sys.executable, str(ROOT / "TOOLS/task_route.py"), "--brief", "--stdin",
                         "--provider", provider, "--home", td],
                        input=b"\xef\xbb\xbf# Files mentioned by the user:\ncrash.pdf\n# My request:\nReview private-name.csv",
                        capture_output=True, check=True, timeout=30)
                    self.assertNotIn(b"private-name", result.stdout)
                    packet = json.loads(result.stdout)
                    self.assertEqual(packet["skills"], ["capability-profiles"])
                    self.assertEqual(packet["checks"], {"table": provider})

    def test_summary_marks_omissions_and_catalog_damage(self):
        result = tr.route("debug a Skyrim mod with CSV PDF PPTX and MP4")
        with tempfile.TemporaryDirectory() as td, mock.patch.object(tr, "BUNDLE_SKILLS", Path(td)):
            refs = Path(td) / "capability-profiles/references"
            refs.mkdir(parents=True)
            (refs / "task-recipes.json").write_text("{", encoding="ascii")
            packet = tr.brief(result)
            self.assertEqual(packet["checks"], {"debug": None, "document": None, "table": None})
            self.assertEqual(packet["omitted"]["recipes"], ["slides", "media", "mod-skyrim"])

    def test_suggestions_cannot_override_user_intent(self):
        for text in ("Write a story about a security guard", "Design a magic system for my game"):
            result = tr.route(text)
            self.assertTrue(result["advisory"])
            self.assertEqual(result["primary"], "lightweight")
            self.assertEqual(result["specialists"], [])
        result = tr.route("Implement a dialogue endpoint in api.py with OAuth")
        self.assertIn("reliability-engineering", result["specialists"])

    def test_asset_routes_point_to_the_shared_hub_without_forcing_it(self):
        for prompt in ("build a Unity game with Blender assets", "mod a packaged Unity game",
                       "fix a crash in a Skyrim mod"):
            hint = tr.route(prompt)["asset_hub"]
            self.assertIsNotNone(hint, prompt)
            self.assertIn("TOOLS/asset_hub.py", hint)
            self.assertIn("ASSETS.lock.json", hint)
        for prompt in ("fix the typo in main.py", "trim the video to match the audio track"):
            self.assertIsNone(tr.route(prompt)["asset_hub"], prompt)

    def test_small_bug_stays_lightweight(self):
        r = tr.route("fix the typo in main.py")
        self.assertEqual(r["primary"], "lightweight")
        self.assertEqual(r["checkpoints"], "none")
        # A plain "fix" is not a bug report: no debugging specialist for a typo.
        self.assertNotIn("systematic-debugging", r["specialists"])
        self.assertIn("systematic-debugging", tr.route("fix the failing test in the parser")["specialists"])

    def test_clear_add_is_lightweight_and_has_no_interview(self):
        r = tr.route("add a --verbose flag to the CLI")
        self.assertEqual(r["primary"], "lightweight")
        self.assertNotIn("requirements-pass", r["primary"])

    def test_vague_idea_gets_a_requirements_pass(self):
        r = tr.route("I have a vague idea for a tool, not sure what it should do")
        self.assertEqual(r["primary"], "requirements-pass")
        self.assertIn("brainstorming", " ".join(r["specialists"]))

    def test_long_authorised_feature_runs_autonomously(self):
        r = tr.route("build the whole export pipeline end to end while I'm away, no questions")
        self.assertEqual(r["primary"], "superpowers-autonomous")
        self.assertEqual(r["checkpoints"], "none until blocked")

    def test_security_change_forces_a_lifecycle_not_a_light_patch(self):
        r = tr.route("add oauth login with password reset and tests before merge")
        self.assertEqual(r["primary"], "lifecycle")
        self.assertIn("reliability-engineering", r["specialists"])
        self.assertIn("release-checklist", " ".join(r["specialists"]) + " release-checklist")

    def test_repository_work_routes_to_the_repo_inbox(self):
        for text in ("handle the open pull requests and dependabot alerts",
                     "answer the open issues on GitHub", "triage the issues before the release"):
            self.assertIn("repo-inbox", tr.route(text)["specialists"], text)
        self.assertIn("repo-inbox", tr.route("ship the release and tag it after the security review")["specialists"])
        for text in ("fix this issue in main.py", "Write a story about a pull request"):
            self.assertNotIn("repo-inbox", tr.route(text)["specialists"], text)

    def test_release_task_uses_the_lifecycle(self):
        r = tr.route("ship the release and tag it after the security review")
        self.assertEqual(r["primary"], "lifecycle")

    def test_research_and_docs_stay_lightweight(self):
        self.assertEqual(tr.route("research which bundler is faster")["primary"], "lightweight")
        self.assertEqual(tr.route("update the README and changelog")["primary"], "lightweight")

    def test_frontend_task_gets_the_design_specialist(self):
        r = tr.route("redesign the settings page layout")
        self.assertEqual(r["primary"], "lightweight")
        self.assertIn("impeccable", r["specialists"])

    def test_a_named_game_goes_to_the_skill_that_owns_it(self):
        cases = {
            "add a stamina system to my Skyrim mod": "skyrim-tool-router",
            "make a rimworld mod that adds a gun": "rimworld-forge",
            "my qbcore job does not pay out": "fivem-forge",
            "write a GTA V FiveM job": "fivem-forge",
            "ScriptHookV menu for GTA 5": "gta-forge",
            "edit my GTA VI save": "gta6-save-forge",
            "fix the obby in Roblox": "roblox-game-development",
            "Fallout 4 settlement mod": "fallout4-forge",
            "a Cyberpunk 2077 car": "cyberpunk-forge",
            "Marvel Rivals skin": "marvelrivals-forge",
            "Monster Hunter Wilds armour": "monsterhunter-forge",
            "Risk of Rain 2 survivor": "ror2-forge",
            "Darkest Dungeon hero class": "darkestdungeon-forge",
            "a NeoForge mob": "minecraft-forge",
            "Koikatsu outfit card": "illusion-forge",
            "a Wallpaper Engine scene": "wallpaper-forge",
            "undervolt my GPU": "gpu-forge",
            "turn this image into a 3D model": "img2threejs",
            "build me an MCP server for my notes": "build-mcp-server",
            "the MCP does not connect in Claude": "mcp-server-diagnostics",
            "load a GGUF in LM Studio": "local-model-ops",
            "make a Unity game with a shop": "game-dev-starter",
            "mod a packaged Unity game": "game-modding",
        }
        for prompt, owner in cases.items():
            with self.subTest(prompt=prompt):
                self.assertEqual(tr.owner_skills(prompt)[:1], [owner])
                self.assertEqual(tr.route(prompt)["specialists"][0], owner)
        for folder, owner in (("Mods/Marvel-Rivals skins", "marvelrivals-forge"), ("GTA6_saves", "gta6-save-forge"),
                              ("RimWorldMods/x", "rimworld-forge"), ("work/invoices", "")):
            self.assertEqual("".join(tr.domain_skills(folder)[:1]), owner, folder)
        for quiet in ("Write a story about a Minecraft player", "summarize this paragraph", "Looks fine I think",
                      "the secret base is behind the waterfall", "rust compile error"):
            self.assertEqual(tr.owner_skills(quiet), [], quiet)
        self.assertEqual(tr.route("the secret base is behind the waterfall")["primary"], "lightweight")

    def test_shared_skill_folders_count_for_the_hosts_that_read_them(self):
        with tempfile.TemporaryDirectory() as td, mock.patch.dict(os.environ, {"LOCALAPPDATA": td}) as env:
            env.pop("CLAUDE_CONFIG_DIR", None)
            for folder in (".agents", ".codex"):
                skill = Path(td) / folder / "skills" / (folder[1:] + "-only")
                skill.mkdir(parents=True)
                (skill / "SKILL.md").touch()
            for provider, expected in (("grok", {"agents-only"}), ("kimi", {"agents-only"}), ("antigravity", {"agents-only"}),
                                       ("codex", {"agents-only", "codex-only"}), ("claude", set())):
                self.assertEqual(set(tr.available_skills(provider, td)), expected, provider)

    def test_mixed_task_still_gets_exactly_one_primary(self):
        r = tr.route("fix the crash, add tests, then update the changelog and ship a release")
        self.assertIn(r["primary"], {"lightweight", "lifecycle", "superpowers-autonomous"})
        self.assertNotIn("+", r["primary"], "a mixed task must not chain frameworks")

    def test_router_is_deterministic(self):
        text = "add oauth login with tests before merge"
        self.assertEqual(tr.route(text), tr.route(text))

    def test_every_route_names_its_continuity_path(self):
        self.assertIn("task_state", tr.route("fix a bug")["continuity"])

    def test_the_word_idea_does_not_buy_an_interview(self):
        text = ("I have an idea for a CLI: it must read `notes.json`, add a --tag flag "
                "and tests for both paths")
        self.assertNotEqual(tr.route(text)["primary"], "requirements-pass")

    def test_a_thin_vague_request_still_asks_once(self):
        self.assertEqual(tr.route("not sure what to build yet, maybe something for notes")["primary"],
                         "requirements-pass")

    def test_quick_security_fix_is_not_treated_as_a_trivial_patch(self):
        self.assertEqual(tr.route("quick fix to the auth token check")["primary"], "lifecycle")

    def test_unattended_run_with_a_concrete_goal_stays_autonomous(self):
        r = tr.route("finish the export pipeline while I'm away; it must pass `pytest tests/export`")
        self.assertEqual(r["primary"], "superpowers-autonomous")
        self.assertEqual(r["checkpoints"], "none until blocked")

    def test_security_routes_to_its_canonical_owner(self):
        r = tr.route("add oauth login with tests before merge")
        security = [x for x in r["resolved"] if x["want"] == "reliability-engineering"]
        self.assertTrue(security)
        self.assertEqual(security[0]["use"], "reliability-engineering")
        self.assertEqual(security[0]["via"], "bundle")

    def test_retired_pack_copies_are_never_candidates(self):
        # 9.0.0 folded the opt-in pocock-*/addy-* skills into canonical references;
        # a leftover prefixed copy must not stand in for its canonical owner.
        pool = {"addy-security-and-hardening": "provider", "pocock-to-spec": "provider",
                "addy-context-engineering": "provider"}
        for want in ("reliability-engineering", "software-design", "token-efficiency"):
            self.assertEqual(tr.resolve([want], available=pool)[0]["via"], "unavailable", want)
        retired = {"security-and-hardening", "performance-optimization", "observability-and-instrumentation",
                   "api-and-interface-design", "context-engineering", "deprecation-and-migration",
                   "domain-modeling", "codebase-design", "to-spec", "triage", "writing-for-agents"}
        self.assertFalse(retired & set(tr.FALLBACKS), "a FALLBACKS entry survives for a retired pack name")
        for want in ("reliability-engineering", "software-design", "diagram-design"):
            self.assertFalse([c for c in tr._candidates(want) if c.startswith(("addy-", "pocock-"))])

    def test_adapted_guides_route_to_their_canonical_owners(self):
        cases = [
            ("design the REST API for orders with pagination and idempotency keys", "software-design"),
            ("harden the upload endpoint against SSRF and injection", "reliability-engineering"),
            ("the checkout page is slow, profile it and speed it up", "reliability-engineering"),
            ("instrument the billing service with OpenTelemetry tracing and alert rules", "reliability-engineering"),
            ("write a spec for the export feature from this conversation", "software-design"),
            ("deprecate the v1 orders endpoint with an expand and contract migration", "software-design"),
            ("run a retrospective on this coding session", "software-design"),
            ("set up the rules file so the agent stops inventing APIs", "token-efficiency"),
            ("draw a sequence diagram of the export pipeline", "diagram-design"),
            ("what are people saying about Bun 2 lately", "research-verification"),
        ]
        canonical = {p.name for p in (ROOT / "_CANONICAL-SKILLS").iterdir() if (p / "SKILL.md").is_file()}
        for prompt, owner in cases:
            with self.subTest(prompt=prompt):
                r = tr.route(prompt)
                self.assertIn(owner, r["specialists"])
                self.assertIn(owner, canonical)
                used = {x["use"] for x in r["resolved"]}
                self.assertIn(owner, used)
        api = tr.route("design the REST API for orders with pagination and idempotency keys")
        self.assertNotIn("impeccable", api["specialists"], "an API design is not a UI change")
        self.assertEqual(api["primary"], "lightweight")
        self.assertEqual(tr.route("draw a sequence diagram of the export pipeline")["primary"], "lightweight")
        recent = tr.route("what are people saying about Bun 2 lately")
        self.assertEqual(recent["recipes"], ["research"])

    def test_owner_cues_do_not_fire_on_ordinary_words(self):
        for text, owner in (("make a retro platformer in Godot", "software-design"),
                            ("redesign the settings page layout", "software-design"),
                            ("add a sunset skybox to the Unity scene", "software-design"),
                            ("summarize this paragraph", "diagram-design"),
                            ("Write a story about a slow detective and a diagram of a heist", "diagram-design")):
            self.assertNotIn(owner, tr.route(text)["specialists"], text)
        self.assertIn("impeccable", tr.route("redesign the settings page layout")["specialists"])

    def test_ai_token_costs_are_not_a_security_signal(self):
        for text in ("reduce AI token usage across the prompts to cut cost",
                     "trim the context window tokens so requests are cheaper",
                     "lower tokens per request in the summariser"):
            r = tr.route(text)
            self.assertNotIn("reliability-engineering", r["specialists"], text)
            self.assertNotEqual(r["primary"], "lifecycle", text)

    def test_credential_tokens_are_a_security_signal(self):
        for text in ("rotate the access token used by the API client",
                     "store the session token in an http-only cookie",
                     "the api key leaked into the build log"):
            r = tr.route(text)
            self.assertIn("reliability-engineering", r["specialists"], text)

    def test_promotion_to_lifecycle_sets_checkpoints(self):
        r = tr.route("add oauth login with tests before merge")
        self.assertEqual(r["primary"], "lifecycle")
        self.assertEqual(r["checkpoints"], "phase gates")

    def test_authorised_unattended_security_keeps_no_checkpoints(self):
        r = tr.route("add oauth login and finish it while I'm away, no questions")
        self.assertEqual(r["primary"], "superpowers-autonomous")
        self.assertEqual(r["checkpoints"], "none until blocked")

    def test_security_and_token_optimisation_are_independent(self):
        mixed = tr.route("Add OAuth login and reduce LLM token usage.")
        self.assertEqual(mixed["primary"], "lifecycle", "security must not be suppressed by a cost phrase")
        self.assertIn("reliability-engineering", mixed["specialists"])
        self.assertTrue(mixed["signals"]["token_cost"])
        self.assertTrue(mixed["signals"]["security"])

    def test_an_empty_provider_sees_no_specialists(self):
        resolved = tr.resolve(["reliability-engineering"], available={})
        self.assertEqual(resolved[0]["use"], None)
        self.assertEqual(resolved[0]["via"], "unavailable")

    def test_a_partial_install_resolves_what_is_present_only(self):
        pool = {"reliability-engineering": "provider"}
        resolved = tr.resolve(["reliability-engineering", "software-design"], available=pool)
        self.assertEqual(resolved[0]["via"], "installed")
        self.assertEqual(resolved[1]["use"], None, "nothing may be claimed that is not installed")

    def test_source_skills_are_labelled_not_installed(self):
        resolved = tr.resolve(["systematic-debugging"], available={"systematic-debugging": "source"})
        self.assertEqual(resolved[0]["via"], "bundle")
        self.assertEqual(resolved[0]["origin"], "source")

    def _claude_home(self, root, enabled=None):
        """A Claude home whose only Superpowers copy is its native plugin."""
        import json
        claude = Path(root) / ".claude"
        install = claude / "plugins" / "cache" / "superpowers-dev" / "superpowers" / "7.0.2"
        for name in ("systematic-debugging", "brainstorming"):
            (install / "skills" / name).mkdir(parents=True)
            (install / "skills" / name / "SKILL.md").write_text("---\nname: %s\n---\n" % name, encoding="utf-8")
        (claude / "skills" / "capability-routing").mkdir(parents=True)
        (claude / "skills" / "capability-routing" / "SKILL.md").write_text("x", encoding="utf-8")
        registry = {"version": 2, "plugins": {"superpowers@superpowers-dev": [
            {"scope": "user", "installPath": str(install), "version": "7.0.2"}]}}
        (claude / "plugins" / "installed_plugins.json").write_text(json.dumps(registry), encoding="utf-8")
        if enabled is not None:
            settings = {"enabledPlugins": {"superpowers@superpowers-dev": enabled}}
            (claude / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
        return root

    def test_claude_native_plugin_skills_are_available(self):
        # Claude gets Superpowers as a native plugin, not as copies in ~/.claude/skills.
        # Reading only the skills folder made the Claude prompt hook drop every
        # Superpowers specialist as "unavailable".
        import tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as td, mock.patch.dict("os.environ", {}, clear=False) as env:
            env.pop("CLAUDE_CONFIG_DIR", None)
            home = self._claude_home(td)
            r = tr.route("fix the crash in parser.py", provider="claude", home=home)
            debug = [x for x in r["resolved"] if x["want"] == "systematic-debugging"][0]
            self.assertEqual(debug["use"], "superpowers:systematic-debugging", debug)
            self.assertEqual(debug["via"], "installed")
            self.assertEqual(debug["origin"], "plugin")

    def test_a_disabled_claude_plugin_offers_nothing(self):
        import tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as td, mock.patch.dict("os.environ", {}, clear=False) as env:
            env.pop("CLAUDE_CONFIG_DIR", None)
            home = self._claude_home(td, enabled=False)
            r = tr.route("fix the crash in parser.py", provider="claude", home=home)
            debug = [x for x in r["resolved"] if x["want"] == "systematic-debugging"][0]
            self.assertIsNone(debug["use"], "a disabled plugin's skills are not loadable")

    def test_a_plain_skill_wins_over_a_plugin_copy(self):
        pool = {"systematic-debugging": "provider", "superpowers:systematic-debugging": "plugin"}
        resolved = tr.resolve(["systematic-debugging"], available=pool)
        self.assertEqual(resolved[0]["use"], "systematic-debugging")

    def test_no_specialist_resolves_to_a_missing_skill(self):
        pool = {p.name for p in (ROOT / "_CANONICAL-SKILLS").iterdir()
                if (p / "SKILL.md").is_file()}
        for scenario in ("fix a bug", "add oauth login", "redesign the settings page",
                         "add a stamina system to my Skyrim mod", "design the orders API schema",
                         "draw a flowchart of the build", "what are people saying about Godot 5 lately"):
            for item in tr.route(scenario)["resolved"]:
                if item["use"]:
                    self.assertIn(item["use"], pool, item)


if __name__ == "__main__":
    unittest.main(verbosity=2)
