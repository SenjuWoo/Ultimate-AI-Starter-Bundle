"""`uabs engine`: the verdict comes from what the engine printed, not from its exit code. No engine is started:
the outputs below are recorded from Godot 4.8, Unity 6000.7 and Unreal 5.9."""
import contextlib
import io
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
GODOT_IMPORT = """[   0% ] first_scan_filesystem | Started Project initialization (5 steps)
[  66% ] first_scan_filesystem | Initializing plugins...
"""
GODOT_CHECKED = [(0, ""), (0, "UABS-CHECKED 4")]
PRESET = '[preset.0]\n\nname="PC"\nplatform="Windows Desktop"\n[preset.0.options]\n\nname="x"\n'


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()  # as the command does; a PC may name its temp folder RUNNER~1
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
        job.begin()

        def fake(argv, error=None):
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

    def test_a_named_project_file_is_the_one_and_two_are_never_guessed(self):
        both = self.tmp / "both"
        both.mkdir()
        for name in ("A.uproject", "B.uproject"):
            (both / name).write_text("{}", encoding="utf-8")
        self.assertEqual(er.project_of(both / "B.uproject"), ("unreal", (both / "B.uproject").resolve()))
        with self.assertRaises(er.Stop) as caught:
            er.project_of(both)
        self.assertEqual(caught.exception.code, er.USAGE)
        self.assertIn("A.uproject", str(caught.exception))
        (both / "A.uproject").unlink()
        (both / "project.godot").write_text("", encoding="utf-8")
        self.assertEqual(er.project_of(both / "B.uproject")[0], "unreal")
        self.assertEqual(er.project_of(both / "project.godot")[0], "godot")

    def test_an_unusable_out_folder_or_time_limit_is_wrong_use(self):
        engine, file = self.godot(), self.tmp / "afile"
        file.write_text("", encoding="utf-8")
        with self.assertRaises(er.Stop) as caught:
            er.Job(engine, er.parse(["build", str(engine.root), "--out", str(file)]))
        self.assertEqual(caught.exception.code, er.USAGE)
        for wrong in ("0", "-5"):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                er.parse(["check", "--timeout", wrong])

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

    def test_an_editor_that_dies_while_it_imports_gives_no_pass(self):
        engine = self.godot()
        good = (0, "UABS-CHECKED 4")
        for answer in ((3221225477, ""), (0, GODOT_IMPORT)):
            self.assertEqual(engine.check(self.job(engine, "check", [answer, good])).code, er.NO_VERDICT)
        done = GODOT_IMPORT + "[ DONE ] first_scan_filesystem\n"
        self.assertEqual(engine.check(self.job(engine, "check", [(0, done), good])).code, er.PASS)

    def test_nothing_loaded_is_no_verdict_and_a_reason_is_shown(self):
        engine = self.godot()
        self.assertEqual(engine.check(self.job(engine, "check", [(0, ""), (0, "UABS-CHECKED 0")])).code, er.NO_VERDICT)
        said = "UABS-CHECKED 3\nUABS-BAD res://broken.png\tGodot could not import it\n"
        result = engine.check(self.job(engine, "check", [(0, ""), (1, said)]))
        self.assertEqual((result.code, result.problems), (er.FAULT, ["does not load: res://broken.png  (Godot could not import it)"]))

    def test_a_project_of_another_version_or_with_csharp_is_not_opened(self):
        args = er.parse(["check"])
        engine = self.godot()
        self.assertIsNone(engine.unfit(args))
        for text, wanted in (('config/features=PackedStringArray("4.2")', "4.2"), ("config_version=4", "3")):
            (engine.root / "project.godot").write_text(text + "\n", encoding="utf-8")
            old = er.Godot(engine.root)
            old.version = engine.version
            self.assertIn("Godot %s" % wanted, old.unfit(args))
            self.assertIsNone(old.unfit(er.parse(["check", "--upgrade"])))
        engine = self.godot({"T.csproj": "<Project/>"})
        self.assertIn(".NET build", engine.unfit(args))
        engine.version = lambda: "4.8.stable.mono.official"
        self.assertIsNone(engine.unfit(args))

    def test_what_was_named_before_the_time_limit_still_counts(self):
        engine = self.godot({"tests/run.gd": ""})
        for text, verdict in (("SCRIPT ERROR: Cannot call method 'x' on a null value.", er.FAULT), ("", er.NO_VERDICT)):
            self.assertEqual(engine.test(self.job(engine, "test", [*GODOT_CHECKED, (None, text)])).code, verdict)

    def test_gdunit4_is_judged_by_its_report(self):
        engine = self.godot({"addons/gdUnit4/bin/GdUnitCmdTool.gd": ""})

        def suite(code, inner):
            def write(argv):
                folder = Path(argv[argv.index("-rd") + 1]) / "report_1"
                folder.mkdir(parents=True)
                (folder / "results.xml").write_text("<testsuites><testsuite>%s</testsuite></testsuites>" % inner, encoding="utf-8")
                return code, ""
            return write
        one, bad = '<testcase name="a"/>', '<testcase name="b"><failure/></testcase>'
        for answer, verdict in (((0, "No test suites found"), er.NO_VERDICT), (suite(0, one), er.PASS),
                                (suite(101, one), er.PASS), (suite(100, one + bad), er.FAULT)):
            result = engine.test(self.job(engine, "test", [*GODOT_CHECKED, answer]))
            shutil.rmtree(Path(tempfile.gettempdir()) / "uabs-engine")
            self.assertEqual(result.code, verdict, result.lines)
        with self.assertRaises(er.Stop):
            engine.test(self.job(engine, "test", [], "--filter", "Shop"))

    def test_the_platform_belongs_to_the_preset_of_that_name(self):
        engine = self.godot({"export_presets.cfg": '[preset.0]\n\nname="PC"\nplatform="Windows Desktop"\n\n[preset.0.options]\n\n'
                                                   'application/product_name="Space"\n\n[preset.1]\n\nname="Space"\nplatform="Web"\n'})
        self.assertEqual(engine.presets(), {"PC": "Windows Desktop", "Space": "Web"})

    def test_nothing_is_exported_while_the_check_fails(self):
        engine = self.godot({"export_presets.cfg": PRESET})
        result = engine.build(self.job(engine, "build", [(0, ""), (1, GODOT_BAD_TYPE)], "--out", str(self.tmp / "out")))
        self.assertEqual((result.code, len(self.calls)), (er.FAULT, 2))

    def test_an_export_must_leave_the_game_behind(self):
        engine = self.godot({"export_presets.cfg": PRESET})
        self.assertEqual(list(engine.presets()), ["PC"])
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
            self.assertEqual(engine.test(self.job(engine, "test", [*GODOT_CHECKED, answer])).code, verdict)
        self.assertEqual(self.godot({"addons/gut/gut_cmdln.gd": ""}).runner()[0], "GUT")

    def test_tests_that_pass_beside_a_file_that_does_not_load_are_no_pass(self):
        engine = self.godot({"tests/run.gd": ""})
        broken = [(0, ""), (1, "UABS-CHECKED 4\nUABS-BAD res://hero.png\tGodot could not import it\n"), (0, "ok")]
        result = engine.test(self.job(engine, "test", broken))
        self.assertEqual((result.code, len(self.calls)), (er.FAULT, 3))
        self.assertIn("tests/run.gd, exit 0", result.lines)
        self.assertIn("res://hero.png", result.problems[0])
        result = engine.test(self.job(engine, "test", [(0, GODOT_IMPORT)]))
        self.assertEqual((result.code, result.lines[-1]), (er.NO_VERDICT, "the tests did not run"))
        result = engine.test(self.job(engine, "test", [*GODOT_CHECKED, (0, "ok")]))
        self.assertIn("how many tests ran", " ".join(result.lines))

    def test_a_test_script_that_is_compiled_before_the_autoloads_is_explained(self):
        engine = self.godot({"tests/run.gd": ""})
        with open(engine.root / "project.godot", "a", encoding="utf-8") as file:
            file.write('\n[autoload]\n\nGame="*res://game.gd"\n\n[input]\n\nMine=1\n')
        self.assertEqual(engine._autoloads(), ["Game"])
        for word, said in (("Game", True), ("Mine", False)):
            for text in ("SCRIPT ERROR: Compile Error: Identifier not found: %s", 'SCRIPT ERROR: Parse Error: Identifier "%s" not declared in the current scope.'):
                for code in (1, None):      # a script that broke on it never reaches its quit()
                    result = engine.test(self.job(engine, "test", [*GODOT_CHECKED, (code, text % word)]))
                    self.assertEqual((result.code, "load() inside _initialize()" in " ".join(result.lines)), (er.FAULT, said))

    def test_pictures_are_measured_and_the_users_own_files_stay(self):
        engine, out = self.godot(), self.tmp / "shots"
        out.mkdir()
        (out / "frame_mine.png").write_bytes(b"mine")
        png = b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" + struct.pack(">II", 640, 360)

        def record(argv):
            (Path(argv[argv.index("--write-movie") + 1]).parent / "frame00000000.png").write_bytes(png)
            return 0, ""
        result = engine.shot(self.job(engine, "shot", [(0, ""), record], "--frames", "1", "--out", str(out)))
        self.assertIn("--import", self.calls[0])        # a fresh checkout has no imported pictures yet
        self.assertEqual((result.code, Path(result.files[0]).name), (er.PASS, "frame00000000.png"))
        self.assertIn("640x360", result.lines[0])
        self.assertIn("asked for 1280x720", result.lines[1])
        self.assertEqual((out / "frame_mine.png").read_bytes(), b"mine")
        self.assertEqual(engine.shot(self.job(engine, "shot", [(0, ""), (0, "")], "--out", str(out))).code, er.FAULT)

    def test_what_a_plugin_says_with_push_error_is_shown_and_not_counted(self):
        said = "ERROR: Noisy: the update server could not be reached\n   at: push_error (core/variant/variant_utility.cpp:1024)\n"
        broken = "ERROR: Failed loading resource: res://a.tres.\n   at: _load (core/io/resource_loader.cpp:343)\n"
        long = "ERROR: Noisy says a lot\n" + "and more\n" * 200 + "   at: push_error (core/variant/variant_utility.cpp:1024)\n"
        lines = long + "ERROR: Noisy: no key is set\nPut one into the Project Settings.\nParse Error is what you get without it\n   at: push_error (core/variant/variant_utility.cpp:1024)\n"
        for text, code in ((said, er.PASS), (lines, er.PASS), (said + broken, er.FAULT), (lines + broken, er.FAULT)):
            engine = self.godot({"a.gd": "extends Node\n"})
            result = engine.check(self.job(engine, "check", [(0, text), (0, "UABS-CHECKED 1")]))
            self.assertEqual(result.code, code, result.lines + result.problems)
            self.assertIn("Noisy", " ".join(result.lines))
            self.assertNotIn("Noisy", " ".join(result.problems))

    def test_the_place_of_a_message_with_several_lines_is_found(self):
        text = ("SCRIPT ERROR: Assertion failed: one\ntwo\n          at: _ready (res://a.gd:3)\nERROR: No place\nWARNING: other\n   at: x (res://b.gd:1)\n")
        self.assertEqual(er.godot_problems(text), ["SCRIPT ERROR: Assertion failed: one  res://a.gd:3", "ERROR: No place"])

    def test_a_dry_run_leaves_no_trace(self):
        engine, out = self.godot({"export_presets.cfg": PRESET}), self.tmp / "none"
        for command in ("check", "shot", "build"):
            job = er.Job(engine, er.parse([command, str(engine.root), "--out", str(out), "--dry-run"]))
            with contextlib.redirect_stdout(io.StringIO()):
                getattr(engine, command)(job)
            self.assertFalse(out.exists() or job.folder.exists())

    def test_a_game_that_ends_early_gives_no_verdict(self):
        engine, png = self.godot(), b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" + struct.pack(">II", 1280, 720)

        def frames(count):
            def record(argv):
                for index in range(count):
                    (Path(argv[argv.index("--write-movie") + 1]).parent / ("frame%08d.png" % index)).write_bytes(png)
                return 0, ""
            return record
        for count, verdict in ((90, er.PASS), (89, er.PASS), (40, er.NO_VERDICT)):
            self.assertEqual(engine.shot(self.job(engine, "shot", [(0, ""), frames(count)], "--out", str(self.tmp / "f"))).code, verdict)

    def test_a_report_without_a_test_is_no_verdict(self):
        report = self.tmp / "r.xml"
        report.write_text("<testsuites><testsuite/></testsuites>", encoding="utf-8")
        self.assertEqual(er.junit_result(report, 0, [], "GUT").code, er.NO_VERDICT)
        report.write_text('<testsuites><testsuite><testcase classname="a" name="b"/><testcase classname="a" name="c"><failure/></testcase>'
                          '</testsuite></testsuites>', encoding="utf-8")
        result = er.junit_result(report, 0, [], "GUT")
        self.assertEqual((result.code, result.problems), (er.FAULT, ["failed: a.c"]))
        pending = '<testcase name="p"><skipped message="pending"/></testcase>'
        for cases, verdict, said in ((pending * 2, er.NO_VERDICT, "0 of 2"), (pending + '<testcase name="q"/>', er.PASS, "1 of 2 tests passed, 1 skipped")):
            report.write_text("<testsuites><testsuite>%s</testsuite></testsuites>" % cases, encoding="utf-8")
            result = er.junit_result(report, 0, [], "GUT")
            self.assertEqual(result.code, verdict)
            self.assertIn(said, result.lines[0])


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
        # How the 1.4.0 command words it when its own list replaces the log
        listed = "Scripts have compiler errors.\n  CS0029 Assets\\A.cs(1,26): Cannot convert\n  CS0029 Assets\\A.cs(1,26): Cannot convert\n  [crash] Scripts have compiler errors.\n"
        result = engine.check(self.job(engine, "check", [(6, listed)]))
        self.assertEqual((result.code, result.problems), (er.FAULT, ["CS0029 Assets\\A.cs(1,26): Cannot convert"]))

    def test_a_file_unity_could_not_import_fails_until_it_changes(self):
        engine = self.unity()
        for name in ("Library", "Logs", "Assets"):
            (engine.root / name).mkdir()
        for name in ("a (1).png", "b.uxml", "c.shader", "d.mat"):
            (engine.root / "Assets" / name).write_text("x", encoding="utf-8")
        home = engine.root.as_posix()
        first = ("Importing 'GUID: 1a - Path: Assets/a (1).png' with importer (TextureImporter)\nCould not create asset from Assets/a (1).png: File could not be read\n"
                 "Imported 'GUID: 1a' -> (Import Result ID: '1')\nImporting 'GUID: 2a - Path: Assets/b.uxml' with importer (ScriptedImporter)\n"
                 ": Syntax - Xml is not valid, exception during parsing\nImported 'GUID: 2a' -> (x)\nImporting 'GUID: 3a - Path: Assets/c.shader' with importer (ShaderImporter)\n"
                 "Imported 'GUID: 3a' -> (x)\nImporting 'GUID: 4a - Path: Assets/d.mat' with importer (N)\nCouldn't read file %s/Assets/d.mat.\n"
                 "Imported 'GUID: 4a' -> (x)\nShader error in '': Parse error: syntax error at line 1\n"
                 "Shader error in 'Hidden/X': wrong at Packages/com.unity.x/y.shader(3)\n" % home)

        def check(log, project_log=None):
            def write(argv):
                Path(argv[argv.index("--log-file") + 1]).write_text(log, encoding="utf-8")
                if project_log:
                    (engine.root / "Logs" / "Editor.log").write_text(project_log, encoding="utf-8")
                return 0, ""
            return engine.check(self.job(engine, "check", [write]))
        for log in (first, "nothing new"):      # Unity is silent about them the second time
            result = check(log)
            self.assertEqual((result.code, len(result.problems)), (er.FAULT, 4), result.problems)
        self.assertIn("Assets/b.uxml: Syntax - Xml is not valid, exception during parsing", result.problems)
        self.assertIn("Couldn't read file Assets/d.mat.", result.problems)
        (engine.root / "Assets" / "a (1).png").write_text("a real picture", encoding="utf-8")
        (engine.root / "Assets" / "d.mat").unlink()
        self.assertEqual(len(check("").problems), 2)
        mended = "Importing 'GUID: 2a - Path: Assets/b.uxml' with importer (S)\nImporting 'GUID: 3a - Path: Assets/c.shader' with importer (S)\n"
        self.assertEqual(check("", mended).code, er.PASS)
        self.assertEqual(check("").code, er.PASS)

    def test_what_the_picture_library_says_hides_no_file(self):
        """It ends none of its lines (Unity 6000.6 and 6000.7), so Unity's own sentence stands behind it."""
        engine = self.unity()
        seen = {
            "cut.png": ("FREEIMAGE MSG : Read error: invalid or corrupted PNG fileCould not create asset from Assets/cut.png: File could not be read\n",
                        "Could not create asset from Assets/cut.png: File could not be read (Read error: invalid or corrupted PNG file)"),
            "sig.jpg": ("FREEIMAGE MSG : Premature end of JPEG fileFREEIMAGE MSG : JPEG datastream contains no image"
                        "Could not create asset from Assets/sig.jpg: File could not be read\n",
                        "Could not create asset from Assets/sig.jpg: File could not be read (Premature end of JPEG file; JPEG datastream contains no image)"),
            "half.jpg": ("FREEIMAGE MSG : Premature end of JPEG file", "Assets/half.jpg: FREEIMAGE MSG : Premature end of JPEG file"),
            "half.tif": ("FREEIMAGE MSG : Warning: parsing error. Image may be incomplete or contain invalid data !",
                         "Assets/half.tif: FREEIMAGE MSG : Warning: parsing error. Image may be incomplete or contain invalid data !"),
            "two.jpg": ("FREEIMAGE MSG : Unknown markerFREEIMAGE MSG : Premature end of JPEG file",
                        "Assets/two.jpg: FREEIMAGE MSG : Unknown marker; Premature end of JPEG file"),
            "fine.jpg": ("FREEIMAGE MSG : Corrupt JPEG data: 2 extraneous bytes before marker 0xd9", None),
            "sound.png": ("", None),
            "half.fbx": ("ImportFBX Errors:\nCouldn't import file %s/Assets/half.fbx.\nFile is corrupted: 'half.fbx'\n\n" % engine.root.as_posix(),
                         "Couldn't import file Assets/half.fbx."),
            "none.ttf": ("The font Assets/none.ttf could not be imported because the file is empty.\n",
                         "The font Assets/none.ttf could not be imported because the file is empty."),
            "last.jpg": ("FREEIMAGE MSG : RGBE read error", None),
        }
        for name in ("Library", "Assets"):
            (engine.root / name).mkdir()
        log = "".join("Importing 'GUID: 1a - Path: Assets/%s' with importer (X)\n%sImported 'GUID: 1a' -> (x)\n" % (name, said) for name, (said, _) in seen.items())
        for name in seen:
            (engine.root / "Assets" / name).write_text("x", encoding="utf-8")

        def write(argv):
            # A game's own message after the last import belongs to no file.
            Path(argv[argv.index("--log-file") + 1]).write_text(log + "Couldn't read file save.dat\n", encoding="utf-8")
            return 0, ""
        result = engine.check(self.job(engine, "check", [write]))
        self.assertEqual((result.code, sorted(result.problems)), (er.FAULT, sorted(want for _, want in seen.values() if want)))

    def test_a_crash_names_the_file_that_was_being_imported(self):
        engine = self.unity()
        done = "Importing 'GUID: 1a - Path: Assets/a.png' with importer (TextureImporter)\n%sImported 'GUID: 1a' -> (x)\n"
        begun = "Importing 'GUID: 2a - Path: Assets/b (1).exr' with importer (TextureImporter)\n"
        for log, named in ((done % "" + begun, True), (begun + "FREEIMAGE MSG : Premature end of JPEG file", True), (done % "", False), (done % "FREEIMAGE MSG : RGBE read error", False), ("", False)):
            with self.subTest(log=log):
                def write(argv):
                    Path(argv[argv.index("--log-file") + 1]).write_text("Start\n" + log + "Crash!!!\n0x1 (Unity) x\n", encoding="utf-8")
                    return 6, "  [crash] Crash!!!\nError: Unity process exited with code -529697949.\n"
                result = engine.check(self.job(engine, "check", [write]))
                self.assertEqual((result.code, any("Assets/b (1).exr" in line for line in result.lines), any("while it imported" in line for line in result.lines)),
                                 (er.NO_VERDICT, named, named))

    def shaders(self):
        """A project with a sound shader and one that is broken; both were imported in this run."""
        engine = self.unity()
        for name in ("Library", "Assets"):
            (engine.root / name).mkdir()
        for name in ("Broken", "Sound"):
            (engine.root / "Assets" / (name + ".shader")).write_text('// x\nShader "Custom/%s" {}' % name, encoding="utf-8")
        imports = "".join("Importing 'GUID: %d - Path: Assets/%s.shader' with importer (ShaderImporter)\nImported 'GUID: %d' -> (x)\n" % (n, name, n)
                          for n, name in enumerate(("Broken", "Sound")))

        def check(log):
            def write(argv):
                Path(argv[argv.index("--log-file") + 1]).write_text(log, encoding="utf-8")
                return 0, ""
            return engine.check(self.job(engine, "check", [write]))
        return engine, imports, check

    def test_a_shader_error_belongs_to_the_shader_it_names(self):
        for said in ("undeclared identifier 'nope' at line 9 (on d3d11)", "Couldn't open include file 'Assets/Missing.hlsl'. at line 9",
                     "Couldn't open include file 'Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl'. at line 9"):
            with self.subTest(said=said):
                engine, imports, check = self.shaders()
                line = "Shader error in 'Custom/Broken': " + said
                self.assertEqual(check(imports + line + "\n").problems, [line])
                self.assertEqual(check("").code, er.FAULT)
                (engine.root / "Assets" / "Sound.shader").write_text('Shader "Custom/Sound" { }  // edited', encoding="utf-8")
                self.assertEqual(check("").code, er.FAULT, "another shader changed")
                (engine.root / "Assets" / "Broken.shader").write_text('Shader "Custom/Broken" { }  // mended', encoding="utf-8")
                self.assertEqual(check("").code, er.PASS)
                shutil.rmtree(engine.root)

    def test_a_shader_unity_reads_no_name_from_is_remembered(self):
        for file, text, name in (("Water.shader", '<<<<<<< HEAD\nShader "Custom/Water" {}', ""), ("Water.shader", 'Shader {', ""),
                                 ("Water.shadergraph", "{}", "Shader Graphs/Water"), ("Water.shadergraph", '{"m_Path": "Sea/Deep"}', "Sea/Deep/Water"),
                                 ("Water.shadergraph", '{"m_Path": ""}', "Water"), ("Water.shader", '/* a\nb */ // c\nShader"Custom/Water" {', "Custom/Water")):
            with self.subTest(file=file, text=text):
                engine, imports, check = self.shaders()
                (engine.root / "Assets" / file).write_text(text, encoding="utf-8")
                line = "Shader error in '%s': Parse error: syntax error at line 1" % name
                log = imports + "Importing 'GUID: 9 - Path: Assets/%s' with importer (I)\nImported 'GUID: 9' -> (x)\n%s\n" % (file, line)
                line += "" if name else "  Assets/" + file
                self.assertEqual([check(log).problems, check("").problems], [[line], [line]])
                (engine.root / "Assets" / file).write_text("mended, whatever it is", encoding="utf-8")
                self.assertEqual(check("").code, er.PASS)
                shutil.rmtree(engine.root)

    def test_a_graph_is_not_blamed_for_a_shader_that_shares_the_name_of_its_file(self):
        engine, imports, check = self.shaders()
        (engine.root / "Assets" / "Water.shader").write_text('Shader "Custom/Water" {', encoding="utf-8")
        for graph in ("Water", "Lit"):
            (engine.root / "Assets" / (graph + ".shadergraph")).write_text('{"m_Path": "Shader Graphs"}', encoding="utf-8")
        read = "Importing 'GUID: 9 - Path: Assets/%s' with importer (I)\nImported 'GUID: 9' -> (x)\n"
        line = "Shader error in 'Custom/Water': Parse error: syntax error at line 1"
        self.assertEqual(check(imports + read % "Water.shader" + read % "Water.shadergraph" + line + "\n").problems, [line])
        os.utime(engine.root / "Assets" / "Water.shadergraph", (1, 1))
        for log in (read % "Water.shadergraph", ""):
            self.assertEqual(check(imports + log).problems, [line])
        shutil.rmtree(engine.root)
        engine, imports, check = self.shaders()
        (engine.root / "Assets" / "Lit.shadergraph").write_text("{}", encoding="utf-8")
        lit = engine.root / "Library" / "PackageCache" / "com.unity.render-pipelines.universal@1" / "Shaders" / "Lit.shader"
        lit.parent.mkdir(parents=True)
        lit.write_text('Shader "Universal Render Pipeline/Lit" {', encoding="utf-8")
        self.assertEqual(check(imports + read % "Lit.shadergraph" + "Shader error in 'Universal Render Pipeline/Lit': x at line 1\n").code, er.PASS)

    def test_a_shader_error_of_a_build_finds_a_shader_that_was_imported_long_ago(self):
        engine, _, _ = self.shaders()
        cached = engine.root / "Library" / "PackageCache" / "com.vendor.fx@1a2b" / "Shaders"
        cached.mkdir(parents=True)
        (cached / "Glow.shader").write_text('Shader "Vendor/Glow" {}', encoding="utf-8")
        for name, file in (("Custom/Broken", "Assets/Broken.shader"), ("Vendor/Glow", "Packages/com.vendor.fx/Shaders/Glow.shader")):
            line = "Shader error in '%s': wrong at line 3" % name
            self.assertEqual(er.unity_unread(line, engine.root), {line: [file]})
        self.assertTrue(er.unity_path(engine.root, "Packages/com.vendor.fx/Shaders/Glow.shader").is_file())

    def test_what_the_projects_own_code_logs_is_no_broken_file(self):
        engine, imports, check = self.shaders()
        (engine.root / "Assets" / "levels.json").write_text("{}", encoding="utf-8")
        stack = "UnityEngine.DebugLogHandler:Internal_Log (UnityEngine.LogType,string)\nUnityEngine.Debug:Log (object)\nBoot:Init () (at Assets/Boot.cs:5)\n\n"
        for said in ("Couldn't read file Assets/levels.json from the cache, reading it again\n" + stack, "Couldn't read file settings.json, using defaults\n",
                     "Unable to parse file Assets/levels.json\n", "Unknown error occurred while loading 'Assets/levels.json'\nsecond line\n" + stack):
            with self.subTest(said=said):
                self.assertEqual((check(imports + said).code, check("").code), (er.PASS, er.PASS))

    def test_a_memory_file_of_another_shape_is_started_again(self):
        engine, imports, check = self.shaders()
        for text in ("[1]", '{"a": 3}', '{"a": [1, 2, 3]}', '{"a": [null, null]}', "nonsense"):
            (engine.root / "Library" / "uabs-unread.json").write_text(text, encoding="utf-8")
            self.assertEqual(check(imports).code, er.PASS, text)

    def test_an_assembly_that_cannot_be_made_is_a_fault_and_a_crashed_compiler_is_not(self):
        engine = self.unity()
        for text, code in (("One or more cyclic dependencies detected between assemblies: Assets/A/A.asmdef, Assets/B/B.asmdef", er.FAULT),
                           ("Assembly with name 'A' already exists (Assets/B/B.asmdef)", er.FAULT),
                           ("Folder 'Assets/A/' contains multiple assembly definition files (Assets/A/A2.asmdef)", er.FAULT),
                           ("[ScriptCompilation] Requested script compilation because: X (Assets/A.asmdef)", er.NO_VERDICT),
                           ("Unhandled exception. System.TypeInitializationException: System.Console", er.NO_VERDICT)):
            def write(argv, text=text):
                Path(argv[argv.index("--log-file") + 1]).write_text(text + "\nScripts have compiler errors.\n", encoding="utf-8")
                return 6, "[crash] Scripts have compiler errors.\nError: Unity process exited with code 1."
            result = engine.check(self.job(engine, "check", [write]))
            self.assertEqual((result.code, result.problems), (code, [text] if code == er.FAULT else []))

    def test_what_stopped_a_test_run_or_a_build_is_read_from_the_editors_log(self):
        engine = self.unity()
        (engine.root / "Logs").mkdir()

        def write(log, said):
            def answer(argv):
                (engine.root / "Logs" / "build.log").write_text(log, encoding="utf-8")
                return 6, said
            return answer
        error = "Assets\\A.cs(1,26): error CS0029: Cannot convert"
        result = engine.test(self.job(engine, "test", [write(error + "\nScripts have compiler errors.\n", "Error: Test run did not complete.")]))
        self.assertEqual((result.code, result.problems), (er.FAULT, [error]))
        failed = "DisplayProgressNotification: Build Failed\n%s\nBuild Finished, Result: Failure.\nFailed to build player.\n"
        for why, code in (("'' is an incorrect path for a scene file. BuildPlayer expects paths relative to the project folder.", er.FAULT),
                          ("Android SDK not found", er.NO_VERDICT), ("Unable to locate Android SDK.", er.NO_VERDICT), ("Build target 'Android' not supported", er.NO_VERDICT),
                          ("Currently selected scripting backend (IL2CPP) is not installed.", er.NO_VERDICT), ("No valid Unity Editor license found", er.NO_VERDICT),
                          ("Failed to write: No space left on device", er.NO_VERDICT), ("Gradle build failed. See the Console for details.", er.FAULT),
                          ("Unable to list target platforms. Please make sure the android sdk path is correct.", er.NO_VERDICT), ("Android NDK not found or is invalid", er.NO_VERDICT),
                          ("Java Development Kit (JDK) directory is not set or invalid", er.NO_VERDICT), ("Windows 10 SDK is missing", er.NO_VERDICT),
                          ("you must have one of these installed: Visual Studio 2022 with C++", er.NO_VERDICT),
                          (r"C:\Program Files\Microsoft Visual Studio\link.exe /OUT:GameAssembly.dll failed with exit code 1120: unresolved external symbol foo", er.FAULT),
                          ("IL2CPP error: failed to link C:/Unity/AndroidPlayer/NDK/bin/clang++.exe: undefined symbol: foo", er.FAULT),
                          (r"Gradle build failed: C:\Android\Sdk\build-tools\aapt2.exe: error: resource drawable/icon not found.", er.FAULT),
                          ("Facebook SDK: App ID is not set", er.FAULT), ("Vuforia license key is missing", er.FAULT),
                          ("undefined symbol in UnityEngine.PhysicsModule", er.FAULT), ("texture format not supported by this game: Assets/a.png", er.FAULT)):
            result = engine.build(self.job(engine, "build", [write(failed % why, "Error: Build failed (exit 1).")], "--out", str(self.tmp / "o")))
            self.assertEqual((result.code, result.problems), (code, [why]))
        # A reason in words this program does not know is shown and left to the reader.
        log = "Loading scenes\nCommandInvokationFailure: aapt2 failed to start\nBuild Finished, Result: Failure.\nerror afterwards\n"
        result = engine.build(self.job(engine, "build", [write(log, "Error: Build failed (exit 1).")], "--out", str(self.tmp / "o")))
        self.assertEqual((result.code, result.problems), (er.NO_VERDICT, ["CommandInvokationFailure: aapt2 failed to start"]))

    def test_a_broken_assembly_definition_is_a_fault(self):
        engine = self.unity()
        said = "Scripts have compiler errors.\n  [license] [Licensing::Module] LicensingClient has failed validation; ignoring\nError: Unity process exited with code 1."

        def write(argv):
            Path(argv[argv.index("--log-file") + 1]).write_text("JSON parse error: Invalid value. (Assets/bad.asmdef)\n", encoding="utf-8")
            return 6, said
        result = engine.check(self.job(engine, "check", [write]))
        self.assertEqual((result.code, result.problems), (er.FAULT, ["JSON parse error: Invalid value. (Assets/bad.asmdef)"]))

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
        skipped = '<test-run total="3" passed="0" skipped="2" inconclusive="1"/>'
        self.assertEqual(engine.test(self.job(engine, "test", [report(skipped, 0), report(empty, 0)])).code, er.NO_VERDICT)
        for crash in ((1, "Error: Unity process exited with code 1."), (None, "")):
            result = engine.test(self.job(engine, "test", [report(UNITY_REPORT, 8), crash]))
            self.assertEqual((result.code, result.problems[0]), (er.FAULT, "failed: T.Bad  Expected: 3"))
            self.assertIn("PlayMode: ", result.lines[1])

    def test_an_editor_that_is_not_installed_is_named(self):
        engine = self.unity()
        for have, missing in ((["6000.6.8f1"], True), (["6000.6.8f1", "6000.7.0f1"], False), (None, False)):
            engine._editors = lambda have=have: have
            self.assertEqual(bool(engine.missing()), missing)

    def test_an_old_game_in_the_folder_is_not_this_runs_result(self):
        engine, out = self.unity(), self.tmp / "game"
        out.mkdir()
        (out / "u.exe").write_bytes(b"old")
        options = ("--out", str(out), "--target", "StandaloneWindows64")

        def write(argv):
            (out / "u.exe").write_bytes(b"new")
            os.utime(out / "u.exe", (1e9, 1e9))      # a copied player keeps its old date
            return 0, ""
        self.assertEqual(engine.build(self.job(engine, "build", [(0, "")], *options)).code, er.FAULT)
        self.assertEqual([(path.name, path.read_bytes()) for path in out.iterdir()], [("u.exe", b"old")])
        self.assertEqual(engine.build(self.job(engine, "build", [write], *options)).code, er.PASS)
        self.assertEqual([(path.name, path.read_bytes()) for path in out.iterdir()], [("u.exe", b"new")])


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

    def test_only_the_projects_own_tests_count(self):
        engine = self.unreal()
        own = UNREAL_TESTS.splitlines()[0]
        maps = own.replace("Project.One", "Project.Maps.PIE")
        for said, code in ((own, er.PASS), (maps, er.NO_VERDICT), (maps + "\n" + own, er.PASS), (maps.replace("Success", "Fail"), er.FAULT)):
            self.assertEqual(engine.test(self.job(engine, "test", [(0, said)])).code, code)
        self.assertIn("-ExecCmds=Automation RunTests ^Project.;Quit", self.calls[0])
        engine.test(self.job(engine, "test", [(0, own)], "--filter", "Shop.Buy+StartsWith:Shop.Sell"))
        self.assertIn("-ExecCmds=Automation RunTests ^Shop.Buy+StartsWith:Shop.Sell;Quit", self.calls[0])

    def test_the_tool_that_runs_powershell_is_named_until_it_is_off(self):
        self.assertIn("+BlockedNames=ShellToolset", self.unreal().notes()[0])
        self.assertEqual(self.unreal([{"Name": "AllToolsets", "Enabled": False}]).notes(), [])
        self.assertEqual(len(self.unreal([{"Name": "ShellToolset", "Enabled": False}]).notes()), 1)
        game = self.unreal().root / "Config" / "DefaultGame.ini"
        game.parent.mkdir()
        for line, notes in ((";+BlockedNames=ShellToolset", 1), ("+BlockedNames=ShellToolset", 0)):
            for start in ("", "\ufeff", "[/Script/ToolsetRegistry.ToolsetRegistrySettings]\nx=1\n"):  # the section first in a file with a mark, or twice
                game.write_text(start + "[/Script/ToolsetRegistry.ToolsetRegistrySettings]\n%s\n" % line, encoding="utf-8")
                self.assertEqual(len(self.unreal().notes()), notes)
        game.write_text("[/Script/Other.Settings]\n+BlockedNames=ShellToolset\n", encoding="utf-8")
        self.assertEqual(len(self.unreal().notes()), 1)  # Unreal reads the line in its own section only
        self.assertEqual(self.unreal([{"Name": "ModelContextProtocol", "Enabled": False}]).notes(), [])
        self.assertEqual(len(self.unreal([{"Name": "AllToolsets", "Enabled": False}, {"Name": "ShellToolset", "Enabled": True}]).notes()), 1)

    def code(self, engine):
        """The same project with C++ code whose targets keep the name they were made with."""
        source = engine.root / "Source"
        source.mkdir(exist_ok=True)
        (source / "First.Target.cs").write_text("Type = TargetType.Game;", encoding="utf-8")
        (source / "FirstEditor.Target.cs").write_text("Type = TargetType.Editor;", encoding="utf-8")
        scripts = self.tmp / "UE" / "Engine" / "Build" / "BatchFiles"
        (scripts / "Linux").mkdir(exist_ok=True)
        for part in ("Build.bat", "Linux/Build.sh"):
            (scripts / part).write_text("", encoding="utf-8")
        engine.targets, engine.has_code = sorted(source.glob("*.Target.cs")), True
        return engine

    def test_code_is_built_by_its_own_target_name_and_an_open_editor_is_not_its_fault(self):
        engine = self.code(self.unreal())
        live = "Unable to build while Live Coding is active. Exit the editor and game, or press Ctrl+Alt+F11."
        broken = "T.cpp(4): error C2065: 'x': undeclared identifier"
        for said, verdict in ((live, er.NO_VERDICT), ("Visual Studio 2022 must be installed in order to build", er.NO_VERDICT), (broken, er.FAULT)):
            self.assertEqual(engine.check(self.job(engine, "check", [(6, said)])).code, verdict)
        self.assertIn("FirstEditor", self.calls[0])

    def test_a_picture_of_a_fresh_checkout_needs_its_code_built_first(self):
        engine = self.code(self.unreal())
        options = ("--out", str(self.tmp / "s"))
        broken = "T.cpp(4): error C2065: 'x': undeclared identifier"
        self.assertEqual(engine.shot(self.job(engine, "shot", [(6, broken)], *options)).code, er.FAULT)
        engine.shot(self.job(engine, "shot", [(0, ""), (0, "")], *options))
        self.assertIn("FirstEditor", self.calls[0])
        self.assertIn("-dumpmovie", self.calls[1])

    def test_a_skipped_test_has_neither_failed_nor_passed(self):
        engine = self.unreal()
        skipped = UNREAL_TESTS.replace("Fail", "Skipped")
        result = engine.test(self.job(engine, "test", [(0, skipped)]))
        self.assertEqual((result.code, result.problems), (er.PASS, []))
        self.assertIn("1 of 2 tests passed, 1 skipped", result.lines[0])
        self.assertEqual(engine.test(self.job(engine, "test", [(0, skipped.replace("Success", "Skipped"))])).code, er.NO_VERDICT)

    def test_an_engine_folder_that_is_none_is_named(self):
        with mock.patch.dict(os.environ, {"UABS_UNREAL_ROOT": str(self.tmp / "none")}), self.assertRaises(er.Stop) as caught:
            er.unreal_roots()
        self.assertEqual(caught.exception.code, er.MISSING)

    def test_a_build_without_an_executable_is_a_fault(self):
        engine = self.unreal()
        old = self.tmp / "o" / "Windows" / "Other.exe"
        old.parent.mkdir(parents=True)
        old.write_bytes(b"MZ")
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

    def family(self, middle="time.sleep(60)"):
        """(a program that starts a helper, the file that helper writes to for as long as it lives)"""
        mark = self.tmp / "mark"
        helper = ("import os,sys,time\nfor _ in range(200):\n if os.path.exists(sys.argv[1]+'.stop'): break\n"
                  " open(sys.argv[1],'a').write('x')\n time.sleep(0.1)")
        return "import subprocess,sys,time;subprocess.Popen([sys.executable,'-c',%r,%r]);time.sleep(1);%s" % (helper, str(mark), middle), mark

    def alive(self, mark):
        self.assertTrue(mark.exists(), "the helper never started")
        size = mark.stat().st_size
        time.sleep(1)
        return mark.stat().st_size != size

    def test_nothing_the_engine_started_lives_on_after_the_limit(self):
        program, mark = self.family()
        self.assertIsNone(er.run([sys.executable, "-c", program], self.tmp / "run.log", 3)[0])
        self.assertFalse(self.alive(mark))

    def test_a_run_that_ends_well_leaves_its_helpers_alone(self):
        program, mark = self.family("sys.exit(0)")
        self.assertEqual(er.run([sys.executable, "-c", program], self.tmp / "run.log", 20)[0], 0)
        self.assertTrue(self.alive(mark))
        (self.tmp / "mark.stop").write_text("", encoding="utf-8")
        time.sleep(0.5)

    def test_the_engine_ends_when_this_tool_is_ended(self):
        program, mark = self.family()
        tool = ("import sys,signal;sys.path.insert(0,%r);import engine_run as er;from pathlib import Path\n"
                "er.WINDOWS or signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))\n"
                "er.run([sys.executable,'-c',%r],Path(%r),60)") % (str(ROOT / "TOOLS"), program, str(self.tmp / "run.log"))
        process = subprocess.Popen([sys.executable, "-c", tool])
        deadline = time.time() + 20
        while not mark.exists() and time.time() < deadline:
            time.sleep(0.1)
        process.terminate()
        process.wait(20)
        time.sleep(0.5)
        self.assertFalse(self.alive(mark))

    def test_a_script_error_ends_a_run_that_never_would(self):
        begin = time.time()
        with mock.patch.object(er, "AFTER_ERROR", 1):
            code, _ = er.run([sys.executable, "-c", "import time;print('SCRIPT ERROR: x',flush=True);time.sleep(60)"],
                             self.tmp / "run.log", 50, error=er.GODOT_BROKEN)
        self.assertIsNone(code)
        self.assertLess(time.time() - begin, 15)

    @unittest.skipUnless(os.name == "nt", "cmd.exe")
    def test_a_batch_file_gets_an_ampersand_whole_and_a_percent_sign_is_refused(self):
        script = self.tmp / "echo.bat"
        script.write_text("@echo off\nsetlocal enabledelayedexpansion\ncall :main %*\nexit /b\n:main\necho [%1] [%2]\n", encoding="utf-8")
        _, text = er.run([str(script), "-project=C:\\R&D\\T.uproject", "a b"], self.tmp / "run.log", 20)
        self.assertIn('["-project=C:\\R&D\\T.uproject"] ["a b"]', text)
        for name in ("50%TEMP%off", "Wow!", "a^b"):
            with self.assertRaises(er.Stop):
                er.run([str(script), name], self.tmp / "run.log", 20)
        with self.assertRaisesRegex(er.Stop, "cannot take one of these"):      # it takes the quotes off again
            er.command_line([str(self.tmp / "RunUAT.bat"), "-project=C:\\R&D\\Game.uproject"])

    def test_a_program_in_the_current_folder_is_not_taken(self):
        name = "uabs-planted" + (".bat" if os.name == "nt" else "")
        (self.tmp / name).write_text("", encoding="utf-8")
        (self.tmp / name).chmod(0o755)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.tmp)
        with mock.patch.dict(os.environ, {"PATH": os.pathsep.join((".", ""))}):
            self.assertIsNone(er.which("uabs-planted"))
        with mock.patch.dict(os.environ, {"PATH": str(self.tmp)}):
            self.assertTrue(er.which("uabs-planted"))
        os.chdir(ROOT)

    def test_two_runs_have_two_work_folders_and_a_failing_tool_blames_nobody(self):
        args = er.parse(["check"])
        engine = mock.Mock()
        engine.name = "game"
        with mock.patch.object(os, "getpid", return_value=1):
            first = er.Job(engine, args).folder
        self.assertNotEqual(first, er.Job(engine, args).folder)
        with mock.patch.object(er, "project_of", side_effect=RuntimeError("x")), contextlib.redirect_stderr(io.StringIO()) as said:
            self.assertEqual(er.main(["check"]), er.NO_VERDICT)
        self.assertIn("the tool failed, not the project", said.getvalue())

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
