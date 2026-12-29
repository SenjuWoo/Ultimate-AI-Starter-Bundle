"""Apps and owner forges must answer by name, and fixing that must be safe.

Every test works on a temporary folder and a JSON stand-in for the registry
PATH, so the real PATH is never read or written.

Runs standalone (`python TESTS/test_app_paths.py`) and under pytest.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "TOOLS"))

import app_paths  # noqa: E402
import companion_registry as reg  # noqa: E402
import uabs_launch  # noqa: E402

BLENDER = ({"id": "blender", "command": "blender", "exe": ("blender.exe",), "env": "BLENDER_EXE",
            "portable": ("blender*/blender.exe",)},)
GODOT = ({"id": "godot", "command": "godot", "exe": ("Godot*_console.exe", "Godot*.exe"),
          "portable": ("godot*/Godot*.exe",)},)


def touch(path, text=""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)
    return path


class Box:
    """One temporary machine: a tools folder, a bin folder on PATH and a PATH store."""

    def __init__(self, case):
        self.temp = tempfile.TemporaryDirectory()
        case.addCleanup(self.temp.cleanup)
        self.root = os.path.realpath(self.temp.name)
        self.tools = os.path.join(self.root, "tools")
        self.bin = os.path.join(self.root, "user bin")
        self.shims = os.path.join(self.root, "state", "bin")
        self.backups = os.path.join(self.root, "state", "backups")
        os.makedirs(self.tools)
        os.makedirs(self.bin)
        self.store_file = os.path.join(self.root, "path.json")
        self.owner_roots = None
        self.epic_listing = None
        self.write_store(self.bin)

    def write_store(self, user, env=None):
        with open(self.store_file, "w", encoding="utf-8") as handle:
            json.dump({"user": user, "machine": "", "env": env or {}}, handle)

    def store(self):
        return app_paths.FileStore(self.store_file)

    def machine(self):
        return app_paths.Machine(isolated=True, search_roots=[self.tools], owner_roots=self.owner_roots,
                                 epic_listing=self.epic_listing)

    def survey(self, apps=BLENDER, registry=None, statuses=None):
        return app_paths.survey(self.store(), self.machine(), self.shims, versions=False, apps=apps,
                                registry=registry or {"companions": {}}, statuses=statuses or {})

    def fix(self, apps=BLENDER, prune=False, registry=None, statuses=None):
        report = self.survey(apps, registry, statuses)
        lines = app_paths.apply(report, self.store(), self.shims, self.backups, prune_dead=prune)
        return report, lines, self.survey(apps, registry, statuses)


class InstalledButNotOnPath(unittest.TestCase):
    def test_the_real_folder_is_added_and_the_old_path_is_saved(self):
        box = Box(self)
        exe = touch(os.path.join(box.tools, "blender-5", "blender.exe"))
        before = box.survey()
        self.assertEqual(before["apps"][0]["status"], "not-on-path")
        self.assertEqual(before["apps"][0]["source"], "portable")
        _, lines, after = box.fix()
        self.assertEqual(after["apps"][0]["status"], "ok")
        self.assertTrue(app_paths.same(after["apps"][0]["resolves_to"], exe))
        self.assertIn(os.path.dirname(exe), app_paths.split_path(box.store().user))
        self.assertEqual(app_paths.split_path(box.store().user)[0], box.bin, "existing entries keep their order")
        saved = [f for f in os.listdir(box.backups) if f.startswith("user-path-")]
        self.assertEqual(len(saved), 1)
        with open(os.path.join(box.backups, saved[0]), encoding="utf-8") as handle:
            self.assertEqual(json.load(handle)["user_path"], box.bin)
        self.assertEqual(after["pending"], 0, "a second run has nothing to do")
        self.assertTrue(any("added to user PATH" in line for line in lines))

    def test_the_program_variable_is_set_once_and_a_valid_one_is_kept(self):
        box = Box(self)
        found = touch(os.path.join(box.tools, "blender-5", "blender.exe"))
        box.fix()
        self.assertTrue(app_paths.same(box.store().env("BLENDER_EXE"), found))
        # The owner points the variable at another copy: it is kept, and the
        # report still names what the bare command starts.
        chosen = touch(os.path.join(box.root, "mine", "blender.exe"))
        box.write_store(box.store().user, {"BLENDER_EXE": chosen})
        report = box.survey()
        self.assertTrue(app_paths.same(report["apps"][0]["path"], found))
        self.assertTrue(any(app_paths.same(other, chosen) for other in report["apps"][0]["others"]))
        self.assertFalse([a for a in report["actions"] if a["kind"] == "env-set"])
        self.assertEqual(report["pending"], 0)

    def test_nothing_installed_means_nothing_to_do(self):
        box = Box(self)
        report = box.survey()
        self.assertEqual(report["apps"][0]["status"], "missing")
        self.assertEqual(report["pending"], 0)


class ShadowedByAWrapper(unittest.TestCase):
    def test_a_profile_wrapper_named_like_the_app_is_moved_aside(self):
        box = Box(self)
        exe = touch(os.path.join(box.tools, "blender-5", "blender.exe"))
        wrapper = touch(os.path.join(box.bin, "blender.bat"), "@echo off\r\nhermes -p blender %*\r\n")
        before = box.survey()
        self.assertEqual(before["apps"][0]["status"], "shadowed")
        self.assertEqual(before["apps"][0]["shadow"]["profile"], "blender")
        _, lines, after = box.fix()
        self.assertFalse(os.path.exists(wrapper))
        self.assertTrue(os.path.isfile(os.path.join(box.bin, "hermes-blender.bat")), "the profile keeps a launcher")
        self.assertEqual(after["apps"][0]["status"], "ok")
        self.assertTrue(app_paths.same(after["apps"][0]["resolves_to"], exe))
        self.assertTrue(any("hermes -p blender" in line for line in lines))

    def test_a_profile_wrapper_does_not_hold_the_name_before_the_app_is_installed(self):
        box = Box(self)
        wrapper = touch(os.path.join(box.bin, "blender.bat"), "@echo off\r\nhermes -p blender %*\r\n")
        before = box.survey()
        self.assertEqual(before["apps"][0]["status"], "missing")
        self.assertEqual(before["apps"][0]["shadow"]["profile"], "blender")
        self.assertEqual([a["kind"] for a in before["actions"]], ["rename-wrapper"])
        _, lines, after = box.fix()
        self.assertFalse(os.path.exists(wrapper))
        self.assertTrue(os.path.isfile(os.path.join(box.bin, "hermes-blender.bat")))
        self.assertEqual(after["pending"], 0)
        self.assertTrue(any("hermes -p blender" in line for line in lines))

    def test_a_wrapper_that_is_not_a_profile_launcher_is_reported_and_left_alone(self):
        box = Box(self)
        touch(os.path.join(box.tools, "blender-5", "blender.exe"))
        wrapper = touch(os.path.join(box.bin, "blender.cmd"), "@echo off\r\necho my own script\r\n")
        _, _, after = box.fix()
        self.assertTrue(os.path.isfile(wrapper))
        self.assertEqual(after["apps"][0]["status"], "shadowed")
        self.assertIsNone(after["apps"][0]["shadow"]["profile"])

    def test_wrapper_detection_reads_the_command_not_the_name(self):
        box = Box(self)
        self.assertEqual(app_paths.hermes_wrapper(touch(os.path.join(box.bin, "a.bat"), "@echo off\nhermes -p web %*\n")), "web")
        self.assertIsNone(app_paths.hermes_wrapper(touch(os.path.join(box.bin, "b.bat"), "hermes chat\n")))
        self.assertIsNone(app_paths.hermes_wrapper(touch(os.path.join(box.bin, "c.exe"), "hermes -p web %*\n")))


class VersionedProgramName(unittest.TestCase):
    def test_it_gets_a_launcher_because_its_folder_would_not_give_the_name(self):
        box = Box(self)
        touch(os.path.join(box.tools, "godot-4", "Godot_v4.5-stable_win64.exe"))
        console = touch(os.path.join(box.tools, "godot-4", "Godot_v4.5-stable_win64_console.exe"))
        _, _, after = box.fix(GODOT)
        table = uabs_launch.load(box.shims)[1]
        self.assertTrue(app_paths.same(table["godot"]["path"], console), "the console build is the CLI one")
        self.assertEqual(table["godot"]["kind"], "exe")
        for name in ("godot.cmd", "godot", "uabs_launch.py", "launchers.json"):
            self.assertTrue(os.path.isfile(os.path.join(box.shims, name)), name)
        self.assertIn(box.shims, app_paths.split_path(box.store().user))
        self.assertNotIn(os.path.dirname(console), app_paths.split_path(box.store().user))
        self.assertEqual(after["apps"][0]["status"], "ok")
        self.assertEqual(after["pending"], 0)


class DeveloperTools(unittest.TestCase):
    """2026-12-29: cl, msbuild and Git's bash did not answer by name, and `bash` led to an empty WSL."""

    def test_vsdev_runs_a_command_inside_the_developer_environment(self):
        [app] = [app for app in app_paths.APPS if app["id"] == "vsdev"]
        with tempfile.TemporaryDirectory(prefix="vs dev ") as folder:
            bat = touch(os.path.join(folder, "VsDevCmd.bat"), "@echo off\r\nset \"INCLUDE=%*\"\r\n")
            entry = app_paths.app_entry(app, bat)
            line = uabs_launch.command_for(entry, ["cl", "/Fe:a b.exe", "x&y.c"])
            self.assertIn('"/Fe:a b.exe" "x&y.c"', line)
            app_paths.write_launchers(folder, {"vsdev": entry})
            self.assertEqual(app_paths.cmd_shim("vsdev", entry), app_paths.CMD_SHIM.format(name="vsdev"))
            launch = [sys.executable, os.path.join(folder, "uabs_launch.py"), "vsdev"]
            self.assertEqual(subprocess.run(launch, capture_output=True, timeout=60).returncode, 2, "no command named")
            if os.name == "nt":
                probe = "import os, sys; print(os.environ['INCLUDE'], sys.argv[1:]); sys.exit(5)"
                done = subprocess.run(launch + [sys.executable, "-c", probe, "a b"], capture_output=True, text=True, timeout=60)
                self.assertEqual((done.returncode, done.stdout.strip()),
                                 (5, "-no_logo -arch=amd64 -host_arch=amd64 ['a b']"), done.stderr)

    def test_git_bash_leaves_slash_options_alone_for_compilers_only(self):
        """`cl /nologo` arrived as C:/Program Files/Git/nologo."""
        plain, slashed = ({"path": "x", "kind": "exe"}, {"path": "x", "kind": "exe", "slash_options": True})
        self.assertNotIn("MSYS2_ARG_CONV_EXCL", app_paths.sh_shim("blender", plain))
        self.assertIn("export MSYS2_ARG_CONV_EXCL\nexec ", app_paths.sh_shim("vsdev", slashed))
        marked = {app["id"] for app in app_paths.APPS if app.get("slash_options")}
        self.assertEqual(marked, {"msbuild", "vsdev"})

    def test_git_bash_is_never_taken_from_path_where_wsl_answers_first(self):
        [app] = [app for app in app_paths.APPS if app["id"] == "gitbash"]
        box = Box(self)
        touch(os.path.join(box.bin, "bash.exe"))
        self.assertEqual(box.survey((app,))["apps"][0]["status"], "missing")
        self.assertTrue(all("System32" not in pattern for pattern in app["globs"]))


class ShippedGodotPath(unittest.TestCase):
    """The engine-godot profile is gated on GODOT_PATH; app_paths sets it like BLENDER_EXE."""

    def shipped(self):
        return tuple(app for app in app_paths.APPS if app["id"] == "godot")

    def test_it_declares_godot_path_and_sets_it_to_the_console_build(self):
        apps = self.shipped()
        self.assertEqual(len(apps), 1, "the shipped table declares one Godot app")
        self.assertEqual(apps[0].get("env"), "GODOT_PATH")
        box = Box(self)
        touch(os.path.join(box.tools, "godot-4", "Godot_v4.5-stable_win64.exe"))
        console = touch(os.path.join(box.tools, "godot-4", "Godot_v4.5-stable_win64_console.exe"))
        before = box.survey(apps)
        self.assertTrue(any(a["kind"] == "env-set" and a["name"] == "GODOT_PATH" for a in before["actions"]))
        box.fix(apps)
        self.assertTrue(app_paths.same(box.store().env("GODOT_PATH"), console),
                        "GODOT_PATH points at the console executable godot-mcp shells out to")

    def test_an_existing_godot_path_is_kept(self):
        apps = self.shipped()
        box = Box(self)
        touch(os.path.join(box.tools, "godot-4", "Godot_v4.5-stable_win64_console.exe"))
        chosen = touch(os.path.join(box.root, "mine", "Godot.exe"))
        box.write_store(box.store().user, {"GODOT_PATH": chosen})
        report = box.survey(apps)
        self.assertFalse([a for a in report["actions"] if a["kind"] == "env-set"])


class ShippedUnrealEngine(unittest.TestCase):
    """Epic's launcher file names the engines; the newest gets a launcher, its folder never joins PATH."""

    def shipped(self):
        return tuple(app for app in app_paths.APPS if app["id"] == "unreal")

    def engine(self, box, folder, version):
        root = os.path.join(box.root, folder)
        exe = touch(os.path.join(root, "Engine", "Binaries", "Win64", "UnrealEditor-Cmd.exe"))
        touch(os.path.join(root, "Engine", "Build", "Build.version"), json.dumps(
            dict(zip(("MajorVersion", "MinorVersion", "PatchVersion"), version))))
        return root, exe

    def listing(self, box, *roots):
        box.epic_listing = touch(os.path.join(box.root, "epic", "LauncherInstalled.dat"), json.dumps(
            {"InstallationList": [{"InstallLocation": root, "AppName": "UE"} for root in roots]}))

    def test_the_newest_listed_engine_answers_by_name_through_a_launcher(self):
        apps = self.shipped()
        self.assertEqual(len(apps), 1, "the shipped table declares Unreal Engine")
        box = Box(self)
        old_root, old = self.engine(box, "zz old/UE_5.9", (5, 9, 2))
        new_root, new = self.engine(box, "engines/UE_5.10", (5, 10, 0))
        # The launcher also lists games, and an engine whose folder is gone.
        self.listing(box, old_root, new_root, new_root, os.path.join(box.root, "Fortnite"))
        _, _, report = box.fix(apps)
        row = report["apps"][0]
        self.assertTrue(app_paths.same(row["path"], new))
        self.assertEqual((row["version"], row["status"], row["source"]), ("5.10.0", "ok", "installed"))
        self.assertEqual(len(row["others"]), 1)
        self.assertTrue(app_paths.same(row["others"][0], old))
        self.assertEqual(report["pending"], 0)
        self.assertTrue(app_paths.same(uabs_launch.load(box.shims)[1]["UnrealEditor-Cmd"]["path"], new))
        self.assertNotIn(os.path.dirname(new), app_paths.split_path(box.store().user), "only the launcher folder joins PATH")
        self.assertEqual(box.store().vars, {}, "no variable is written")

    def test_uabs_unreal_root_is_the_only_root_when_set(self):
        box = Box(self)
        listed, _ = self.engine(box, "UE_5.10", (5, 10, 0))
        source_build, exe = self.engine(box, "source build", (5, 9, 0))
        self.listing(box, listed)
        box.write_store(box.bin, {"UABS_UNREAL_ROOT": source_build})
        row = box.survey(self.shipped())["apps"][0]
        self.assertTrue(app_paths.same(row["path"], exe))
        self.assertEqual((row["version"], row["source"], row["others"]), ("5.9.0", "environment", []))

    def test_no_launcher_file_or_a_damaged_one_means_missing(self):
        box = Box(self)
        self.assertEqual(box.survey(self.shipped())["apps"][0]["status"], "missing")
        for text in ("", "{", "[]", '{"InstallationList": [null, {"InstallLocation": 3}]}'):
            box.epic_listing = touch(os.path.join(box.root, "epic", "LauncherInstalled.dat"), text)
            self.assertEqual(box.survey(self.shipped())["apps"][0]["status"], "missing", text)


class ProgramInsideAnOwner(unittest.TestCase):
    """WolvenKit's CLI lives in the Reverse THIS kit; Cyberpunk Forge reads WOLVENKIT_CLI."""

    def shipped(self):
        return tuple(app for app in app_paths.APPS if app["id"] == "wolvenkit-cli")

    def test_the_owner_copy_gets_its_variable_and_a_name(self):
        box = Box(self)
        kit = os.path.join(box.root, "reverse this kit")
        exe = touch(os.path.join(kit, "sandbox", "tools", "wolvenkit-cli", "WolvenKit.CLI.exe"))
        box.owner_roots = {"reverse-this": kit}
        apps = self.shipped()
        self.assertEqual(len(apps), 1, "the shipped table declares the WolvenKit CLI")
        before = box.survey(apps)
        self.assertEqual(before["apps"][0]["source"], "owner")
        self.assertTrue(any(a["kind"] == "env-set" and a["name"] == "WOLVENKIT_CLI" for a in before["actions"]))
        _, _, after = box.fix(apps)
        self.assertTrue(app_paths.same(box.store().env("WOLVENKIT_CLI"), exe))
        self.assertTrue(app_paths.same(uabs_launch.load(box.shims)[1]["wolvenkit-cli"]["path"], exe))
        self.assertEqual(after["apps"][0]["status"], "ok")
        self.assertEqual(after["pending"], 0)

    def test_no_owner_pointer_means_missing_not_a_guess(self):
        box = Box(self)
        touch(os.path.join(box.root, "elsewhere", "sandbox", "tools", "wolvenkit-cli", "WolvenKit.CLI.exe"))
        box.owner_roots = {}
        report = box.survey(self.shipped())
        self.assertEqual(report["apps"][0]["status"], "missing")
        self.assertEqual(report["pending"], 0)


def _registry(launcher="forge.cmd", name="demo-forge"):
    return {"schema": 1, "owner_allowlist": ["github.com/SenjuWoo/"], "companions": {"demo": {
        "title": "Demo", "repo": "https://github.com/SenjuWoo/demo", "install": {"kind": "source_only"},
        "markers": [launcher], "platforms": ["windows"], "launch": [{"name": name, "launcher": launcher}]}}}


class ForgeLaunchers(unittest.TestCase):
    def test_an_installed_owner_gets_its_name_and_loses_it_when_it_is_gone(self):
        box = Box(self)
        root = os.path.join(box.tools, "Demo forge!")
        launcher = touch(os.path.join(root, "forge.cmd"), "@exit /b 0\r\n")
        statuses = {"demo": {"state": "INSTALLED_UNVERIFIED", "path": root}}
        before = box.survey((), _registry(), statuses)
        self.assertEqual(before["forges"][0]["status"], "needs-launcher")
        _, _, after = box.fix((), registry=_registry(), statuses=statuses)
        self.assertEqual(after["forges"][0]["status"], "ok")
        self.assertTrue(app_paths.same(uabs_launch.load(box.shims)[1]["demo-forge"]["path"], launcher))
        with open(os.path.join(box.shims, "demo-forge.cmd"), encoding="ascii") as handle:
            shim = handle.read()
        self.assertIn("DisableDelayedExpansion", shim)
        # A plain ASCII path is started directly; the table stays the fallback.
        self.assertIn('if not exist "%s" goto uabs_table' % launcher, shim)
        self.assertIn('uabs_launch.py" demo-forge %*', shim)
        # The owner is uninstalled: its command goes away with it.
        box.fix((), registry=_registry(), statuses={"demo": {"state": "NOT_FOUND", "path": None}})
        self.assertFalse(os.path.exists(os.path.join(box.shims, "demo-forge.cmd")))
        self.assertEqual(uabs_launch.load(box.shims)[1], {})

    def test_a_name_something_else_already_answers_is_not_overwritten(self):
        box = Box(self)
        root = os.path.join(box.tools, "Demo")
        touch(os.path.join(root, "forge.cmd"), "@exit /b 0\r\n")
        own = touch(os.path.join(box.bin, "demo-forge.cmd"), "@exit /b 0\r\n")
        touch(os.path.join(box.bin, "demo-forge"), "#!/bin/sh\nexit 0\n")
        report = box.survey((), _registry(), {"demo": {"state": "INSTALLED_UNVERIFIED", "path": root}})
        self.assertEqual(report["forges"][0]["status"], "provided")
        self.assertTrue(app_paths.same(report["forges"][0]["provided_by"], own))
        self.assertEqual(report["launchers"], {})

    def test_an_owner_cmd_alone_still_gets_a_git_bash_command(self):
        box = Box(self)
        root = os.path.join(box.tools, "Demo")
        launcher = touch(os.path.join(root, "forge.cmd"), "@exit /b 0\r\n")
        own = touch(os.path.join(box.bin, "demo-forge.cmd"), "@exit /b 0\r\n")
        statuses = {"demo": {"state": "INSTALLED_UNVERIFIED", "path": root}}
        _, _, after = box.fix((), registry=_registry(), statuses=statuses)
        row = after["forges"][0]
        self.assertEqual(row["status"], "ok")
        self.assertTrue(app_paths.same(row["provided_by"], own))
        self.assertTrue(os.path.isfile(os.path.join(box.shims, "demo-forge")))
        self.assertTrue(app_paths.same(uabs_launch.load(box.shims)[1]["demo-forge"]["path"], launcher))

    def test_a_python_launcher_runs_under_the_owners_own_environment(self):
        box = Box(self)
        root = os.path.join(box.tools, "Demo")
        touch(os.path.join(root, "cli.py"))
        venv = touch(os.path.join(root, ".venv", "Scripts", "python.exe"))
        rows = app_paths.forge_launchers(box.machine(), _registry("cli.py"),
                                         {"demo": {"state": "INSTALLED_UNVERIFIED", "path": root}})
        self.assertTrue(app_paths.same(rows[0]["python"], venv))

    def test_registry_rejects_a_launcher_that_leaves_the_owner_or_is_not_a_command_name(self):
        for bad in ({"name": "demo forge", "launcher": "forge.cmd"}, {"name": "demo", "launcher": "../forge.cmd"},
                    {"name": "demo", "launcher": "notes.txt"}, {"name": "demo"}):
            data = _registry()
            data["companions"]["demo"]["launch"] = [bad]
            with self.assertRaises(reg.RegistryError, msg=str(bad)):
                reg.validate(data)
        twice = _registry()
        twice["companions"]["demo"]["launch"] *= 2
        with self.assertRaises(reg.RegistryError):
            reg.validate(twice)

    def test_shipped_registry_launch_names_are_valid_and_unique(self):
        data = reg.load()
        names = [item["name"] for entry in data["companions"].values() for item in entry.get("launch") or []]
        self.assertTrue(names)
        self.assertEqual(len(names), len(set(names)))
        taken = {app["command"] for app in app_paths.APPS}
        self.assertFalse(taken & set(names), "a forge name must not be an app's command")


class PruneDeadEntries(unittest.TestCase):
    def test_gone_and_repeated_folders_are_dropped_only_when_asked(self):
        box = Box(self)
        gone = os.path.join(box.root, "removed-sdk", "bin")
        lazy = os.path.join(os.path.expanduser("~"), ".dotnet", "tools-test-%d" % os.getpid())
        box.write_store(";".join([box.bin, gone, box.bin + os.sep]))
        report = box.survey(())
        self.assertEqual(report["path"]["dead"], [gone])
        self.assertEqual(len(report["path"]["duplicates"]), 1)
        app_paths.apply(report, box.store(), box.shims, box.backups, prune_dead=False)
        self.assertIn(gone, box.store().user, "without the switch PATH is left as found")
        lines = app_paths.apply(report, box.store(), box.shims, box.backups, prune_dead=True)
        self.assertEqual(app_paths.split_path(box.store().user), [box.bin])
        self.assertTrue(any("removed from user PATH" in line for line in lines))
        self.assertFalse(app_paths._is_dead(os.path.join(os.path.expanduser("~"), ".dotnet", "tools")),
                         "a folder a tool creates on first use is not dead")
        self.assertFalse(os.path.exists(lazy))

    @unittest.skipUnless(os.name == "nt", "Windows paths")
    def test_a_variable_that_points_nowhere_is_named_and_left_alone(self):
        box = Box(self)
        box.write_store(box.bin)
        gone = os.path.join(box.root, "removed-engine")
        for name, value in (("OLD_ENGINE", gone), ("GOOD", box.bin), ("LEVEL", "3"), ("LIST", gone + ";" + gone)):
            box.store().set_env(name, value)
        report = box.survey(())
        self.assertEqual(report["path"]["variables_dead"], {"OLD_ENGINE": gone})
        self.assertIn('SetEnvironmentVariable("OLD_ENGINE", $null, "User")', app_paths.render(report))
        self.assertEqual(report["pending"], 0, "a variable the bundle does not own became a pending change")

    def test_an_old_tool_cache_that_only_looks_like_a_lazy_folder_is_dead(self):
        box = Box(self)
        stale = os.path.join(box.root, "old-forge", "cache", ".dotnet", "tools")
        self.assertTrue(app_paths._is_dead(stale))


class AddonsLeftBehind(unittest.TestCase):
    def _blender(self, box, version):
        exe = touch(os.path.join(box.root, "Blender", "blender.exe"))
        os.makedirs(os.path.join(box.root, "Blender", version))
        return exe

    def test_addons_in_an_older_profile_are_named_with_both_folders(self):
        box = Box(self)
        exe = self._blender(box, "5.3")
        profiles = os.path.join(box.root, "profiles")
        touch(os.path.join(profiles, "5.2", "scripts", "addons", "bridge.py"))
        touch(os.path.join(profiles, "5.2", "scripts", "addons", "Importer", "__init__.py"))
        touch(os.path.join(profiles, "5.2", "scripts", "addons", "__pycache__", "bridge.pyc"))
        touch(os.path.join(profiles, "5.1", "scripts", "addons", "ancient.py"))
        os.makedirs(os.path.join(profiles, "5.3", "config"))
        gap = app_paths.addon_gap(exe, profiles)
        self.assertEqual((gap["current"], gap["previous"]), ("5.3", "5.2"))
        self.assertEqual(gap["missing"], ["Importer", "bridge"], "the newest older profile is the source")
        self.assertTrue(gap["from"].endswith(os.path.join("5.2", "scripts", "addons")))
        self.assertTrue(gap["to"].endswith(os.path.join("5.3", "scripts", "addons")))

    def test_no_gap_when_the_current_profile_has_them_or_nothing_is_older(self):
        box = Box(self)
        exe = self._blender(box, "5.3")
        profiles = os.path.join(box.root, "profiles")
        self.assertIsNone(app_paths.addon_gap(exe, profiles), "no profiles at all")
        touch(os.path.join(profiles, "5.2", "scripts", "addons", "bridge.py"))
        touch(os.path.join(profiles, "5.3", "scripts", "addons", "bridge.py"))
        self.assertIsNone(app_paths.addon_gap(exe, profiles))
        touch(os.path.join(profiles, "5.4", "scripts", "addons", "newer.py"))
        self.assertIsNone(app_paths.addon_gap(exe, profiles), "a newer profile is not a source")
        touch(os.path.join(profiles, "5.2", "scripts", "addons", "exporter.py"))
        self.assertEqual(app_paths.addon_gap(exe, profiles)["missing"], ["exporter"])

    def test_versions_compare_as_numbers(self):
        box = Box(self)
        exe = self._blender(box, "5.10")
        profiles = os.path.join(box.root, "profiles")
        touch(os.path.join(profiles, "5.9", "scripts", "addons", "bridge.py"))
        self.assertEqual(app_paths.addon_gap(exe, profiles)["previous"], "5.9")


class CommandLine(unittest.TestCase):
    def test_check_fails_until_fixed(self):
        box = Box(self)
        touch(os.path.join(box.tools, "blender-5", "blender.exe"))
        common = ["--path-store", box.store_file, "--shim-dir", box.shims, "--isolated",
                  "--search-root", box.tools, "--no-version", "--json"]
        run = lambda *extra: subprocess.run([sys.executable, os.path.join(ROOT, "TOOLS", "app_paths.py")] + common + list(extra),
                                            capture_output=True, text=True)
        first = run("--check")
        self.assertEqual(first.returncode, 1, first.stdout + first.stderr)
        fixed = run("--fix")
        self.assertEqual(fixed.returncode, 0, fixed.stdout + fixed.stderr)
        self.assertTrue(json.loads(fixed.stdout)["applied"])
        self.assertEqual(run("--check").returncode, 0)


class Launcher(unittest.TestCase):
    def test_arguments_cmd_would_act_on_are_quoted(self):
        self.assertEqual(uabs_launch.quote("plain"), "plain")
        self.assertEqual(uabs_launch.quote("a b"), '"a b"')
        self.assertEqual(uabs_launch.quote("x&y"), '"x&y"')
        self.assertEqual(uabs_launch.quote(""), '""')
        self.assertEqual(uabs_launch.quote('say "hi"'), '"say \\"hi\\""')
        self.assertEqual(uabs_launch.quote("C:\\dir with space\\"), '"C:\\dir with space\\\\"')

    def test_each_kind_starts_the_right_process(self):
        cmd = uabs_launch.command_for({"path": "C:\\My Tools!\\forge.cmd"}, ["doctor", "a b"])
        self.assertIsInstance(cmd, str)
        self.assertIn('/d /v:off /s /c ""C:\\My Tools!\\forge.cmd" doctor "a b""', cmd)
        ps1 = uabs_launch.command_for({"path": "C:\\t\\run.ps1"}, ["--out", "x"])
        self.assertEqual(ps1[1:], ["-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "C:\\t\\run.ps1", "--out", "x"])
        self.assertEqual(uabs_launch.command_for({"path": "C:\\t\\cli.py"}, ["x"]), [sys.executable, "C:\\t\\cli.py", "x"])
        self.assertEqual(uabs_launch.command_for({"path": "C:\\t\\app.exe", "kind": "exe"}, []), ["C:\\t\\app.exe"])

    def test_a_missing_target_says_how_to_repair_it(self):
        with tempfile.TemporaryDirectory() as temp:
            with open(os.path.join(temp, "launchers.json"), "w", encoding="utf-8") as handle:
                json.dump({"launchers": {"gone": {"path": os.path.join(temp, "nope.cmd")}}, "repair": "REPAIR-HINT"}, handle)
            import shutil
            shutil.copyfile(os.path.join(ROOT, "TOOLS", "uabs_launch.py"), os.path.join(temp, "uabs_launch.py"))
            run = lambda name: subprocess.run([sys.executable, os.path.join(temp, "uabs_launch.py"), name],
                                              capture_output=True, text=True)
            gone = run("gone")
            self.assertEqual(gone.returncode, 127)
            self.assertIn("REPAIR-HINT", gone.stderr)
            self.assertEqual(run("unknown").returncode, 127)

    @unittest.skipUnless(os.name == "nt", "cmd launchers are a Windows path")
    def test_a_written_launcher_passes_arguments_through_an_awkward_folder(self):
        box = Box(self)
        root = os.path.join(box.tools, "Demo forge! (x86)")
        # The exit code proves each argument arrived whole; console text is not compared.
        touch(os.path.join(root, "forge.cmd"),
              "@echo off\r\nsetlocal DisableDelayedExpansion\r\n"
              "if not \"%~1\"==\"a b\" exit /b 11\r\n"
              "if not \"%~2\"==\"x&y\" exit /b 12\r\n"
              "if not \"%~3\"==\"!z\" exit /b 13\r\n"
              "exit /b 7\r\n")
        box.fix((), registry=_registry(), statuses={"demo": {"state": "INSTALLED_UNVERIFIED", "path": root}})
        env = dict(os.environ, UABS_PYTHON=sys.executable)
        line = uabs_launch.command_for({"path": os.path.join(box.shims, "demo-forge.cmd")}, ["a b", "x&y", "!z"])
        self.assertEqual(subprocess.run(line, env=env, capture_output=True).returncode, 7)


ARGV_PY = "import json, sys\nprint(json.dumps(sys.argv[1:]))\nsys.exit(5)\n"
ARGV_PS1 = "foreach ($a in $args) { [Console]::Out.WriteLine($a) }\nexit 5\n"
# Text a caller types after the command: spaces, & ( ) ! %, an embedded quote.
ARGS_TEXT = '"a b" "x&y" "(p)" "q)" !z "!w" 50% "%UABS_T50_UNDEFINED%" "say ""hi"""'
OLD_CMD_SHIM = ("@echo off\r\n"
                "setlocal EnableExtensions DisableDelayedExpansion\r\n"
                "set \"UABS_PY=%UABS_PYTHON%\"\r\n"
                "if not defined UABS_PY set \"UABS_PY=python\"\r\n"
                "\"%UABS_PY%\" -I \"%~dp0uabs_launch.py\" {name} %*\r\n"
                "exit /b %ERRORLEVEL%\r\n")


def cmd_line(line):
    """Run one command line the way a prompt does: cmd parses it once."""
    full = '"%s" /d /v:off /s /c "%s"' % (os.environ.get("COMSPEC") or "cmd.exe", line)
    env = dict(os.environ, UABS_PYTHON=sys.executable)
    for name in ("UABS_T50_UNDEFINED", "UABS_PY"):
        env.pop(name, None)
    return subprocess.run(full, env=env, capture_output=True, timeout=120)


@unittest.skipUnless(os.name == "nt", "cmd shims are a Windows path")
class DirectShims(unittest.TestCase):
    """T50: the .cmd shim starts the target itself; the oracle is the target run
    directly with the same command line, not the older table form."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = os.path.join(os.path.realpath(temp.name), "tools !x (y)")
        self.shims = os.path.join(self.root, "shim bin")
        self.argv_py = touch(os.path.join(self.root, "owner", "argv.py"), ARGV_PY)
        self.cmd = touch(os.path.join(self.root, "owner", "forge.cmd"),
                         '@echo off\r\n"%s" -I "%s" %%*\r\n' % (sys.executable, self.argv_py))
        self.ps1 = touch(os.path.join(self.root, "owner", "forge.ps1"), ARGV_PS1)
        self.launchers = {
            "t-cmd": {"path": self.cmd},
            "t-exe": {"path": sys.executable, "kind": "exe"},
            "t-ps1": {"path": self.ps1},
            "t-py": {"path": self.argv_py},
            "t-py-own": {"path": self.argv_py, "python": sys.executable},
        }
        app_paths.write_launchers(self.shims, self.launchers)

    def shim(self, name):
        return '"%s"' % os.path.join(self.shims, name + ".cmd")

    def test_each_kind_matches_running_its_target_directly(self):
        exe_args = '-I "%s" ' % self.argv_py
        cases = {
            "t-cmd": ('"%s" ' % self.cmd, ""),
            "t-exe": ('"%s" ' % sys.executable, exe_args),
            "t-ps1": ('powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%s" ' % self.ps1, ""),
            "t-py": ('"%s" "%s" ' % (sys.executable, self.argv_py), ""),
            "t-py-own": ('"%s" "%s" ' % (sys.executable, self.argv_py), ""),
        }
        for name, (direct, prefix) in cases.items():
            with open(os.path.join(self.shims, name + ".cmd"), encoding="ascii") as handle:
                self.assertNotIn("uabs_launch.py\" " + name + " %*\r\nexit", handle.read().split(":uabs_table")[0],
                                 name + " should start its target directly")
            want = cmd_line(direct + prefix + ARGS_TEXT)
            got = cmd_line(self.shim(name) + " " + prefix + ARGS_TEXT)
            self.assertEqual(want.returncode, 5, (name, want))
            self.assertEqual((got.returncode, got.stdout), (want.returncode, want.stdout), name)
        argv = json.loads(cmd_line(self.shim("t-cmd") + " " + ARGS_TEXT).stdout)
        self.assertEqual(argv, ["a b", "x&y", "(p)", "q)", "!z", "!w", "50%", "%UABS_T50_UNDEFINED%", 'say "hi"'])

    def test_a_cmd_target_keeps_its_own_exit_code_and_the_caller_environment(self):
        touch(self.cmd, '@echo off\r\nif defined UABS_PY exit /b 9\r\nexit /b 42\r\n')
        self.assertEqual(cmd_line(self.shim("t-cmd")).returncode, 42, "the shim's variables leaked into the target")

    def test_a_bang_in_the_target_path_survives_a_caller_with_delayed_expansion_on(self):
        """`cmd /v:on`, or a batch file with EnableDelayedExpansion that calls the name."""
        touch(self.cmd, '@echo off\r\nexit /b 42\r\n')
        plain = os.path.join(os.path.dirname(self.root), "plain bin")
        app_paths.write_launchers(plain, {"t-cmd": {"path": self.cmd}})
        shim = os.path.join(plain, "t-cmd.cmd")
        env = dict(os.environ, UABS_PYTHON=sys.executable)
        comspec = os.environ.get("COMSPEC") or "cmd.exe"
        done = subprocess.run('"%s" /d /v:on /s /c ""%s""' % (comspec, shim), env=env, capture_output=True, timeout=120)
        self.assertEqual((done.returncode, done.stderr), (42, b""), done)
        caller = touch(os.path.join(plain, "caller.cmd"),
                       '@echo off\r\nsetlocal EnableDelayedExpansion\r\ncall "%s"\r\nexit /b %%ERRORLEVEL%%\r\n' % shim)
        done = subprocess.run('"%s" /d /s /c ""%s""' % (comspec, caller), env=env, capture_output=True, timeout=120)
        self.assertEqual((done.returncode, done.stderr), (42, b""), done)

    def test_a_missing_target_falls_back_to_the_table_and_its_repair_hint(self):
        os.remove(self.cmd)
        done = cmd_line(self.shim("t-cmd") + " doctor")
        self.assertEqual(done.returncode, 127, done)
        self.assertIn(b"Repair the table with", done.stderr)

    def test_a_path_the_batch_file_cannot_hold_keeps_the_table_form(self):
        for path in ("C:\\tools\\50%\\forge.cmd", "C:\\tools\\caf\u00e9\\forge.cmd"):
            self.assertEqual(app_paths.cmd_shim("demo", {"path": path}), app_paths.CMD_SHIM.format(name="demo"))
        shim = app_paths.cmd_shim("demo", {"path": "C:\\t\\run.ps1", "shell": "C:\\100%\\pwsh.exe"})
        self.assertEqual(shim, app_paths.CMD_SHIM.format(name="demo"))
        direct = app_paths.cmd_shim("demo", {"path": "C:\\a (x) !b\\forge.cmd"})
        self.assertNotIn("(\r\n", direct, "no parenthesised block an argument could close")
        self.assertIn("DisableDelayedExpansion", direct)
        self.assertNotIn("call ", direct.lower(), "a batch target is not called: its arguments would be parsed twice")

    def test_an_old_format_shim_is_reported_incomplete_and_rewritten_once(self):
        self.assertTrue(app_paths.shims_complete(self.shims, self.launchers))
        with open(os.path.join(self.shims, "t-cmd.cmd"), "w", encoding="ascii", newline="") as handle:
            handle.write(OLD_CMD_SHIM.format(name="t-cmd"))
        self.assertFalse(app_paths.shims_complete(self.shims, self.launchers))
        app_paths.write_launchers(self.shims, self.launchers)
        self.assertTrue(app_paths.shims_complete(self.shims, self.launchers))
        moved = dict(self.launchers, **{"t-cmd": {"path": self.cmd + ".moved.cmd"}})
        self.assertFalse(app_paths.shims_complete(self.shims, moved), "a shim for the old target is stale")


class ShimWrites(unittest.TestCase):
    """Lessons 2026-12-15: a forge's Install.ps1 ran --fix and every one of ~31
    shims was rewritten ("launchers written" for all of them) although nothing
    changed; shims had no exit after the hand-off; launchers could not tell an
    agent start from a human one."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = os.path.realpath(temp.name)
        self.shims = os.path.join(self.root, "bin")
        self.a = touch(os.path.join(self.root, "a", "forge.cmd"), "@exit /b 0\r\n")
        self.b = touch(os.path.join(self.root, "b", "forge.cmd"), "@exit /b 0\r\n")
        self.launchers = {"a-forge": {"path": self.a, "owner": "a"}, "b-forge": {"path": self.b, "owner": "b"}}

    def stamp(self, name):
        return os.stat(os.path.join(self.shims, name)).st_mtime_ns

    def test_a_batch_hand_off_ends_in_exit_and_marks_the_agent(self):
        shim = app_paths.cmd_shim("a-forge", {"path": self.a})
        hand_off, table = shim.split(":uabs_table")
        self.assertTrue(hand_off.endswith('"%s" %%*\r\nexit /b %%ERRORLEVEL%%\r\n' % self.a), hand_off)
        self.assertNotIn("call ", shim.lower())
        for text in (shim, app_paths.CMD_SHIM.format(name="x")):
            self.assertIn('if not defined UABS_AGENT set "UABS_AGENT=1"', text)
        self.assertIn('${UABS_AGENT:=1}', app_paths.SH_SHIM.format(name="x"))
        self.assertLess(shim.index("UABS_AGENT"), shim.index("goto uabs_table"), "set before either path runs")

    def test_only_changed_shims_are_written_and_reported(self):
        self.assertEqual(app_paths.write_launchers(self.shims, self.launchers), ["a-forge", "b-forge"])
        before = {n: self.stamp(n) for n in ("a-forge.cmd", "b-forge.cmd", "a-forge", "uabs_launch.py", uabs_launch.TABLE)}
        import time
        time.sleep(0.05)
        self.assertEqual(app_paths.write_launchers(self.shims, self.launchers), [], "nothing changed, nothing written")
        self.assertEqual({n: self.stamp(n) for n in before}, before)
        moved = dict(self.launchers, **{"b-forge": {"path": self.b + ".new.cmd", "owner": "b"}})
        self.assertEqual(app_paths.write_launchers(self.shims, moved), ["b-forge"])
        self.assertEqual(self.stamp("a-forge.cmd"), before["a-forge.cmd"], "an unchanged shim is not rewritten")
        self.assertTrue(app_paths.shims_complete(self.shims, moved))
        self.assertEqual(app_paths.write_launchers(self.shims, {"a-forge": self.launchers["a-forge"]}, remove=["b-forge"]),
                         ["b-forge"])
        self.assertFalse(os.path.exists(os.path.join(self.shims, "b-forge.cmd")))

    def test_an_owner_run_touches_only_that_owner(self):
        app_paths.write_launchers(self.shims, self.launchers)
        before_b = self.stamp("b-forge.cmd")
        # The survey would rewrite b (moved) and drop nothing; an `--owner a` run must not.
        wanted = {"a-forge": {"path": self.a + ".v2.cmd", "owner": "a"},
                  "b-forge": {"path": self.b + ".moved.cmd", "owner": "b"}}
        report = {"launchers": wanted,
                  "actions": [{"kind": "launchers", "remove": [], "launchers": wanted},
                              {"kind": "path-add", "dir": self.shims},
                              {"kind": "path-add", "dir": os.path.join(self.root, "blender")},
                              {"kind": "env-set", "name": "BLENDER_EXE", "value": "x"}],
                  "forges": [{"id": "a", "name": "a-forge"}, {"id": "b", "name": "b-forge"}], "pending": 4}
        scoped = app_paths.scope_to_owner(report, "a", self.shims)
        kinds = sorted(a["kind"] for a in scoped["actions"])
        self.assertEqual(kinds, ["launchers", "path-add"], scoped["actions"])
        self.assertTrue(app_paths.same([a for a in scoped["actions"] if a["kind"] == "path-add"][0]["dir"], self.shims))
        table = scoped["actions"][kinds.index("launchers")]["launchers"]
        self.assertEqual(table["b-forge"]["path"], self.b, "another owner's entry is kept as it is")
        self.assertEqual(table["a-forge"]["path"], self.a + ".v2.cmd")
        self.assertEqual([r["id"] for r in scoped["forges"]], ["a"])
        changed = app_paths.write_launchers(self.shims, table)
        self.assertEqual(changed, ["a-forge"])
        self.assertEqual(self.stamp("b-forge.cmd"), before_b)

    @unittest.skipUnless(os.name == "nt", "cmd shims are a Windows path")
    def test_the_target_sees_uabs_agent_and_a_caller_label_is_kept(self):
        touch(self.a, '@echo off\r\nif "%UABS_AGENT%"=="1" exit /b 31\r\nif defined UABS_AGENT exit /b 32\r\nexit /b 30\r\n')
        app_paths.write_launchers(self.shims, self.launchers)
        shim = '"%s"' % os.path.join(self.shims, "a-forge.cmd")
        comspec = os.environ.get("COMSPEC") or "cmd.exe"
        env = dict(os.environ, UABS_PYTHON=sys.executable)
        env.pop("UABS_AGENT", None)
        done = subprocess.run('"%s" /d /s /c "%s"' % (comspec, shim), env=env, capture_output=True, timeout=120)
        self.assertEqual(done.returncode, 31, done)
        env["UABS_AGENT"] = "Claude Code"
        done = subprocess.run('"%s" /d /s /c "%s"' % (comspec, shim), env=env, capture_output=True, timeout=120)
        self.assertEqual(done.returncode, 32, done)

    def test_owner_cli_run_leaves_other_owners_and_apps_alone(self):
        box = Box(self)
        touch(os.path.join(box.tools, "blender-5", "blender.exe"))
        common = ["--path-store", box.store_file, "--shim-dir", box.shims, "--isolated",
                  "--search-root", box.tools, "--no-version", "--json"]
        run = lambda *extra: subprocess.run([sys.executable, os.path.join(ROOT, "TOOLS", "app_paths.py")] + common + list(extra),
                                            capture_output=True, text=True, timeout=120)
        done = run("--fix", "--owner", "no-such-forge")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        with open(box.store_file, encoding="utf-8") as handle:
            self.assertNotIn("blender-5", handle.read(), "an owner run changed an app's PATH entry")
        self.assertEqual(json.loads(done.stdout)["applied"], [])
        self.assertFalse(os.path.exists(box.shims), "no command folder for an owner with no commands")


class AuditRegressions(unittest.TestCase):
    """T15: deterministic best pick, a real PATH read-back, alias rename that restores."""

    def test_best_orders_versions_as_numbers_and_ignores_input_order(self):
        godot = [os.path.join("t", "Godot_v4.9-stable_win64.exe"),
                 os.path.join("t", "Godot_v4.10-stable_win64.exe")]
        blender = [os.path.join("p", "Blender 4.9", "blender.exe"),
                   os.path.join("p", "Blender 4.10", "blender.exe"),
                   os.path.join("p", "Blender 4.2", "blender.exe")]
        for paths, want in ((godot, godot[1]), (blender, blender[1])):
            for order in (paths, list(reversed(paths))):
                self.assertEqual(app_paths._best(order), want, order)
        console = [os.path.join("t", "Godot_v4.10_win64.exe"), os.path.join("t", "Godot_v4.9_console.exe")]
        self.assertEqual(app_paths._best(console), console[1], "a console build still wins for CLI use")

    def test_a_path_write_that_does_not_land_is_detected_and_restored(self):
        box = Box(self)
        touch(os.path.join(box.tools, "blender-5", "blender.exe"))
        report = box.survey()
        store = box.store()
        store._flush = lambda: None          # the write silently goes nowhere
        with self.assertRaises(OSError):
            app_paths.apply(report, store, box.shims, box.backups)
        with open(box.store_file, encoding="utf-8") as handle:
            self.assertEqual(json.load(handle)["user"], box.bin)

    def test_alias_rename_failure_puts_the_original_alias_back(self):
        box = Box(self)
        wrapper = touch(os.path.join(box.bin, "blender.bat"), "@echo off\r\nhermes -p blender %*\r\n")
        calls = []

        def fake_run(cmd, **kwargs):
            calls.append(list(cmd))
            code = 1 if "--name" in cmd else 0
            return subprocess.CompletedProcess(cmd, code, "", "")

        real = app_paths.subprocess.run
        app_paths.subprocess.run = fake_run
        try:
            app_paths.rename_wrapper({"path": wrapper, "profile": "blender"}, hermes="hermes.exe")
        finally:
            app_paths.subprocess.run = real
        self.assertIn(["hermes.exe", "profile", "alias", "blender"], calls, calls)

    def test_dead_launch_constants_are_gone(self):
        self.assertFalse(hasattr(app_paths, "LAUNCH_NAME"))
        self.assertFalse(hasattr(app_paths, "LAUNCH_EXT"))


if __name__ == "__main__":
    unittest.main(verbosity=1)
