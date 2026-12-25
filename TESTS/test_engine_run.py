"""`uabs engine`: the verdict comes from what the engine printed, not from its exit code. No engine is started:
the outputs below are recorded from Godot 4.8, Unity 6000.7 and Unreal 5.9."""
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "TOOLS"))
import engine_run as er  # noqa: E402

GODOT_BAD_TYPE = """Godot Engine v4.8.stable.official.6b1d9928d - https://godotengine.org

SCRIPT ERROR: Parse Error: Cannot return a value of type "String" as "int".
   at: GDScript::reload (res://bad_type.gd:3)
   GDScript backtrace (most recent call first):
       [0] _walk (C:/tmp/uabs-check-1.gd:20)
ERROR: Failed to load script "res://bad_type.gd" with error "Parse error".
   at: load (modules/gdscript/gdscript_resource_format.cpp:50)
UABS-CHECKED 9
UABS-BAD res://bad_type.gd
"""
GODOT_LOST_REFERENCE = """ERROR: res://bad_scene.tscn:4 - Parse Error: [ext_resource] referenced non-existent resource at: res://gone.gd.
   at: _parse_ext_resource (scene/resources/resource_format_text.cpp:155)
UABS-CHECKED 3
"""
UNITY_COMPILE = """The Editor log reported the following errors:
  CS0029 Assets\\Broken.cs(1,31): Cannot implicitly convert type 'string' to 'int'
  [crash] Scripts have compiler errors.
Error: Unity process exited with code 1.
Assets\\Broken.cs(1,31): error CS0029: Cannot implicitly convert type 'string' to 'int'
Assets\\Broken.cs(1,31): error CS0029: Cannot implicitly convert type 'string' to 'int'
"""
UNITY_REPORT = """<?xml version="1.0" encoding="utf-8"?>
<test-run testcasecount="2" result="Failed(Child)" total="2" passed="1" failed="1">
  <test-case fullname="T.Good" result="Passed" />
  <test-case fullname="T.Bad" result="Failed"><failure><message>  Expected: 3
  But was:  2
</message></failure></test-case>
</test-run>"""
UNREAL_BLUEPRINTS = """[2026.12.25-02.03.56:220][  0]LogCompileAllBlueprintsCommandlet: Display: Loading and Compiling: '/Game/BP_T.BP_T'...
Compiling Completed with %d errors and 0 warnings and %d blueprints that failed to load.
"""
UNREAL_TESTS = """[2026.12.25-02.05.54:980][409]LogAutomationController: Display: Test Completed. Result={Success} Name={One} Path={Project.One}
[2026.12.25-02.05.54:981][409]LogAutomationController: Error: Test Completed. Result={Fail} Name={Two} Path={Project.Two}
"""
PRESET = '[preset.0]\n\nname="PC"\nplatform="Windows Desktop"\n[preset.0.options]\n\nname="x"\n'


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        patch = mock.patch.dict(os.environ, {"UABS_LOCK_DIR": str(self.tmp / "locks")})
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(setattr, tempfile, "tempdir", tempfile.tempdir)
        tempfile.tempdir = tmp.name

    def godot(self, files=None):
        root = self.tmp / "game"
        (root / "tests").mkdir(parents=True, exist_ok=True)
        (root / "project.godot").write_text('config/features=PackedStringArray("4.8", "Forward Plus")\n', encoding="utf-8")
        for name, text in (files or {}).items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(text, encoding="utf-8")
        engine = er.Godot(root)
        engine.exe = "godot"
        engine.version = lambda: "4.8.stable"
        return engine

    def job(self, engine, command, answers, *options):
        """A job whose engine starts give `answers` in turn: (exit code, output) or a function of the arguments."""
        job, self.calls, queue = er.Job(engine, er.parse([command, str(engine.root), *options])), [], list(answers)

        def fake(argv):
            self.calls.append([str(part) for part in argv])
            answer = queue.pop(0)
            return answer(argv) if callable(answer) else answer
        job.run = fake
        return job


class Projects(Case):
    def test_each_engine_is_found_from_the_folder_below_and_above(self):
        godot = self.godot().root.resolve()
        for start in (godot, godot / "tests", self.tmp):
            self.assertEqual(er.project_of(start), ("godot", godot))
        unity = self.tmp / "u" / "inner"
        (unity / "ProjectSettings").mkdir(parents=True)
        (unity / "ProjectSettings" / "ProjectVersion.txt").write_text("m_EditorVersion: 6000.7.0f1\n", encoding="utf-8")
        self.assertEqual(er.project_of(unity)[0], "unity")
        self.assertEqual(er.Unity(unity).wanted, "6000.7.0f1")

    def test_a_folder_without_a_project_is_wrong_use(self):
        empty = self.tmp / "empty"
        empty.mkdir()
        with self.assertRaises(er.Stop) as caught:
            er.project_of(empty)
        self.assertEqual(caught.exception.code, er.USAGE)

    def test_the_game_may_not_be_written_into_the_project(self):
        engine = self.godot()
        for options in (["--out", str(engine.root)], ["--out", str(engine.root / "build")], []):
            with self.assertRaises(er.Stop):
                er.Job(engine, er.parse(["build", str(engine.root), *options]))


class GodotVerdicts(Case):
    def test_a_broken_script_fails_although_the_import_was_silent_and_exited_0(self):
        engine = self.godot()
        result = engine.check(self.job(engine, "check", [(0, ""), (1, GODOT_BAD_TYPE)]))
        self.assertEqual(result.code, er.FAULT)
        self.assertIn('SCRIPT ERROR: Parse Error: Cannot return a value of type "String" as "int".  res://bad_type.gd:3', result.problems)
        self.assertNotIn("uabs-check", "".join(result.problems))

    def test_a_scene_that_loads_with_a_lost_reference_fails_on_exit_0(self):
        engine = self.godot()
        self.assertEqual(engine.check(self.job(engine, "check", [(0, ""), (0, GODOT_LOST_REFERENCE)])).code, er.FAULT)

    def test_silence_without_the_count_is_no_verdict(self):
        engine = self.godot()
        for last, verdict in (((0, ""), er.NO_VERDICT), ((0, "UABS-CHECKED 4"), er.PASS), ((None, ""), er.NO_VERDICT)):
            self.assertEqual(engine.check(self.job(engine, "check", [(0, ""), last])).code, verdict)

    def test_nothing_is_exported_while_the_check_fails(self):
        engine = self.godot({"export_presets.cfg": PRESET})
        result = engine.build(self.job(engine, "build", [(0, ""), (1, GODOT_BAD_TYPE)], "--out", str(self.tmp / "out")))
        self.assertEqual((result.code, len(self.calls)), (er.FAULT, 2))

    def test_an_export_must_leave_the_game_behind(self):
        engine = self.godot({"export_presets.cfg": PRESET})
        self.assertEqual(engine.presets(), ["PC"])
        good, out = [(0, ""), (0, "UABS-CHECKED 4")], ("--out", str(self.tmp / "out"))

        def export(argv):
            Path(argv[-1]).write_bytes(b"MZ")
            return 0, ""
        self.assertEqual(engine.build(self.job(engine, "build", [*good, (0, "")], *out)).code, er.FAULT)
        result = engine.build(self.job(engine, "build", [*good, export], *out))
        self.assertEqual((result.code, Path(result.files[0]).name), (er.PASS, "game.exe"))
        self.assertIn("PC", self.calls[-1])
        with self.assertRaises(er.Stop):
            engine.build(self.job(engine, "build", [], "--preset", "Nope", *out))

    def test_the_projects_own_test_runner_is_used(self):
        engine = self.godot()
        self.assertEqual(engine.test(self.job(engine, "test", [])).code, er.NO_VERDICT)
        engine = self.godot({"tests/run.gd": "extends SceneTree"})
        for answer, verdict in (((0, "ok"), er.PASS), ((1, "2 failed"), er.FAULT), ((0, "SCRIPT ERROR: Invalid call."), er.FAULT)):
            self.assertEqual(engine.test(self.job(engine, "test", [(0, ""), answer])).code, verdict)
        self.assertEqual(self.godot({"addons/gut/gut_cmdln.gd": ""}).runner()[0], "GUT")

    def test_pictures_are_measured_and_the_users_own_files_stay(self):
        engine, out = self.godot(), self.tmp / "shots"
        out.mkdir()
        (out / "frame_mine.png").write_bytes(b"mine")
        png = b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" + struct.pack(">II", 640, 360)

        def record(argv):
            (Path(argv[argv.index("--write-movie") + 1]).parent / "frame00000000.png").write_bytes(png)
            return 0, ""
        result = engine.shot(self.job(engine, "shot", [record], "--out", str(out)))
        self.assertEqual((result.code, Path(result.files[0]).name), (er.PASS, "frame00000000.png"))
        self.assertIn("640x360", result.lines[0])
        self.assertIn("asked for 1280x720", result.lines[1])
        self.assertEqual((out / "frame_mine.png").read_bytes(), b"mine")
        self.assertEqual(engine.shot(self.job(engine, "shot", [(0, "")], "--out", str(out))).code, er.FAULT)

    def test_a_dry_run_leaves_no_trace(self):
        engine, out = self.godot(), self.tmp / "none"
        er.Job(engine, er.parse(["shot", str(engine.root), "--out", str(out), "--dry-run"]))
        self.assertFalse(out.exists())

    def test_a_report_without_a_test_is_no_verdict(self):
        report = self.tmp / "r.xml"
        report.write_text("<testsuites><testsuite/></testsuites>", encoding="utf-8")
        self.assertEqual(er.junit_result(report, 0, [], "GUT").code, er.NO_VERDICT)
        report.write_text('<testsuites><testsuite><testcase classname="a" name="b"/><testcase classname="a" name="c"><failure/></testcase>'
                          '</testsuite></testsuites>', encoding="utf-8")
        result = er.junit_result(report, 0, [], "GUT")
        self.assertEqual((result.code, result.problems), (er.FAULT, ["failed: a.c"]))


class UnityVerdicts(Case):
    def unity(self):
        root = self.tmp / "u"
        (root / "ProjectSettings").mkdir(parents=True, exist_ok=True)
        (root / "ProjectSettings" / "ProjectVersion.txt").write_text("m_EditorVersion: 6000.7.0f1\n", encoding="utf-8")
        engine = er.Unity(root)
        engine.exe = "unity"
        return engine

    def test_a_compile_error_is_a_fault_and_is_said_once(self):
        engine = self.unity()
        result = engine.check(self.job(engine, "check", [(6, UNITY_COMPILE)]))
        self.assertEqual((result.code, len(result.problems)), (er.FAULT, 1))

    def test_an_editor_that_never_started_gives_no_verdict(self):
        engine = self.unity()
        for answer in ((1, "Error: No valid license found."), (None, ""), (6, "Error: The project is already open in another Unity.")):
            self.assertEqual(engine.check(self.job(engine, "check", [answer])).code, er.NO_VERDICT)

    def test_test_results_come_from_the_report(self):
        engine = self.unity()

        def report(text, code):
            def write(argv):
                Path(argv[argv.index("-o") + 1]).write_text(text, encoding="utf-8")
                return code, ""
            return write
        empty = '<test-run total="0" passed="0" result="Passed"/>'
        result = engine.test(self.job(engine, "test", [report(UNITY_REPORT, 8), report(empty, 0)]))
        self.assertEqual((result.code, result.problems), (er.FAULT, ["failed: T.Bad  Expected: 3"]))
        self.assertEqual(engine.test(self.job(engine, "test", [report(empty, 0), report(empty, 0)])).code, er.NO_VERDICT)
        self.assertEqual(engine.test(self.job(engine, "test", [(6, UNITY_COMPILE)])).code, er.FAULT)


class UnrealVerdicts(Case):
    def unreal(self, plugins=()):
        home = self.tmp / "UE" / "Engine"
        for part in ("Build/Build.version", "Binaries/Win64/UnrealEditor-Cmd.exe", "Binaries/Linux/UnrealEditor-Cmd",
                     "Build/BatchFiles/RunUAT.bat", "Build/BatchFiles/RunUAT.sh",
                     "Plugins/Experimental/Toolsets/ShellToolset/ShellToolset.uplugin", "Plugins/A/Paper/Paper.uplugin"):
            (home / part).parent.mkdir(parents=True, exist_ok=True)
            (home / part).write_text('{"MajorVersion":5,"MinorVersion":9,"PatchVersion":0}', encoding="utf-8")
        (home / "Plugins/A/Paper/Content").mkdir(exist_ok=True)
        root = self.tmp / "ue"
        root.mkdir(exist_ok=True)
        (root / "T.uproject").write_text(json.dumps({"EngineAssociation": "5.9", "Plugins": list(plugins)}), encoding="utf-8")
        with mock.patch.dict(os.environ, {"UABS_UNREAL_ROOT": str(home.parent)}):
            return er.Unreal(root / "T.uproject")

    def test_blueprints_are_judged_by_the_summary_line(self):
        engine = self.unreal()
        for errors, lost, code, verdict in ((0, 0, 0, er.PASS), (2, 0, 2, er.FAULT), (0, 1, 1, er.FAULT)):
            result = engine.check(self.job(engine, "check", [(code, UNREAL_BLUEPRINTS % (errors, lost))]))
            self.assertEqual(result.code, verdict)
        self.assertIn("-IgnoreFolder=/Engine/,/Paper/", self.calls[0])
        self.assertEqual(engine.check(self.job(engine, "check", [(3, "LogInit: Error: crashed")])).code, er.NO_VERDICT)

    def test_a_filter_that_matches_nothing_is_not_a_pass(self):
        engine = self.unreal()
        nothing = "LogAutomationCommandLine: Error: No automation tests matched 'Project'"
        self.assertEqual(engine.test(self.job(engine, "test", [(255, nothing)])).code, er.NO_VERDICT)
        result = engine.test(self.job(engine, "test", [(255, UNREAL_TESTS)]))
        self.assertEqual((result.code, result.problems[0]), (er.FAULT, "failed: Project.Two"))

    def test_the_tool_that_runs_powershell_is_named_until_it_is_off(self):
        self.assertIn("+BlockedNames=ShellToolset", self.unreal().notes()[0])
        self.assertEqual(self.unreal([{"Name": "AllToolsets", "Enabled": False}]).notes(), [])
        self.assertEqual(len(self.unreal([{"Name": "ShellToolset", "Enabled": False}]).notes()), 1)
        game = self.unreal().root / "Config" / "DefaultGame.ini"
        game.parent.mkdir()
        for line, notes in ((";+BlockedNames=ShellToolset", 1), ("+BlockedNames=ShellToolset", 0)):
            game.write_text("[/Script/ToolsetRegistry.ToolsetRegistrySettings]\n%s\n" % line, encoding="utf-8")
            self.assertEqual(len(self.unreal().notes()), notes)

    def test_a_build_without_an_executable_is_a_fault(self):
        engine = self.unreal()
        self.assertEqual(engine.build(self.job(engine, "build", [(0, "")], "--out", str(self.tmp / "o"))).code, er.FAULT)

    def test_changed_plugins_make_a_blueprint_project_need_a_compiler(self):
        engine, out = self.unreal(), self.tmp / "o"
        said = ("T.uproject is has no code, but is being treated as a code-based project for platforms Linux, Win64 because: "
                "SceneCaptureToolset plugin is disabled. Creating temporary .Target.cs files.")

        def package(argv):
            (out / "Windows").mkdir(parents=True)
            (out / "Windows" / "T.exe").write_bytes(b"MZ")
            return 0, ""
        self.assertEqual(engine.build(self.job(engine, "build", [(1, "BUILD FAILED")], "--out", str(out))).code, er.FAULT)
        target = engine.root / "Intermediate" / "Source" / "TEditor.Target.cs"
        target.parent.mkdir(parents=True)
        target.write_text("", encoding="utf-8")
        for first, why in ((said, "SceneCaptureToolset plugin is disabled"), ("DirectoryNotFoundException: TEditor.target", "plugins differ")):
            shutil.rmtree(out)
            result = engine.build(self.job(engine, "build", [(1, first), package], "--out", str(out)))
            self.assertEqual((result.code, ["-build" in call for call in self.calls]), (er.PASS, [False, True]))
            self.assertIn(why, result.lines[1])

    def test_a_map_is_named_the_way_the_engine_does(self):
        for given in ("/Game/Maps/Main", "C:/Program Files/Git/Game/Maps/Main", "Game/Maps/Main", "D:\\Work\\T\\Content\\Maps\\Main.umap"):
            self.assertEqual(er.unreal_map(given), "/Game/Maps/Main")
        self.assertEqual(er.unreal_map("/Engine/Maps/Entry"), "/Engine/Maps/Entry")

    def test_an_engine_that_is_not_installed_is_named(self):
        engine = self.unreal()
        engine.engine, engine.roots = None, {"5.3": Path("x")}
        self.assertIn("5.9 was not found (installed: 5.3)", engine.missing())


class Running(Case):
    def test_the_time_limit_stops_the_engine(self):
        child = "import subprocess,sys,time;subprocess.Popen([sys.executable,'-c','import time;time.sleep(20)']);print('up',flush=True);time.sleep(60)"
        begin = time.time()
        code, text = er.run([sys.executable, "-c", child], self.tmp / "run.log", 2)
        self.assertIsNone(code)
        self.assertLess(time.time() - begin, 15)
        self.assertIn("up", text)

    def test_a_second_run_waits_and_then_says_who_holds_the_pc(self):
        first = er.hold_lock("check a", 60, 0)
        self.addCleanup(er.machine_lock.release, "game-engine", first)
        with mock.patch.object(er.machine_lock, "acquire", return_value=(False, {"holder": first})):
            with self.assertRaises(er.Stop) as caught:
                er.hold_lock("check b", 60, 0)
        self.assertEqual(caught.exception.code, er.NO_VERDICT)
        self.assertIn("check a", str(caught.exception))

    def test_wrong_use_exits_2(self):
        done = subprocess.run([sys.executable, str(ROOT / "TOOLS" / "engine_run.py"), "check", str(self.tmp)],
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, er.USAGE, done.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=1)
