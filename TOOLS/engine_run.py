#!/usr/bin/env python3
"""Check, test, build or photograph a Godot, Unity or Unreal project from the command line.

    uabs engine info  [project]                     engine, versions and what each command would use
    uabs engine check [project]                     do all scripts, scenes and Blueprints load and compile
    uabs engine test  [project] [--filter NAME]     run the project's own tests
    uabs engine build [project] --out FOLDER        make the game the player runs
    uabs engine shot  [project] --out FOLDER        real rendered frames, nobody at the PC

An engine's exit code is not a verdict. Godot 4.8 exports a game with a broken script and exits 0
without a word; its --check-only calls every script that uses an autoload broken; Unreal writes a
quarter megabyte of log around one error line. This tool picks the engine the project asks for, runs
the command that was proven on it, reads the log and prints the verdict with only the lines that matter.

Exit codes: 0 passed, 1 the project has a fault, 2 wrong use, 3 the engine is not installed,
4 no verdict (time limit, licence, no tests, project open in an editor).
One engine runs at a time on this machine (lock `game-engine`), and `--cores N` limits a heavy build.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ElementTree
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_lock  # noqa: E402

WINDOWS = os.name == "nt"
PASS, FAULT, USAGE, MISSING, NO_VERDICT = 0, 1, 2, 3, 4
WORD = {PASS: "PASS", FAULT: "FAIL", NO_VERDICT: "NO VERDICT"}
LIMITS = {"check": 1200, "test": 1800, "build": 7200, "shot": 600}
SHOWN = 20

# Loads every script, scene and resource inside the running project, so autoloads and class names exist.
GODOT_CHECK = '''extends SceneTree
var bad: Array[String] = []
var count := 0
func _initialize() -> void:
	_walk("res://")
	print("UABS-CHECKED ", count)
	for path in bad:
		print("UABS-BAD ", path)
	quit(1 if bad else 0)
func _walk(folder: String) -> void:
	if FileAccess.file_exists(folder.path_join(".gdignore")):
		return
	for name in DirAccess.get_directories_at(folder):
		if not name.begins_with("."):
			_walk(folder.path_join(name))
	for name in DirAccess.get_files_at(folder):
		if name.get_extension() in ["gd", "tscn", "scn", "tres", "res"]:
			count += 1
			var path := folder.path_join(name)
			var res := ResourceLoader.load(path)
			if res == null or (res is GDScript and not res.can_instantiate() and not res.is_abstract()):
				bad.append(path)
'''


class Stop(Exception):
    def __init__(self, code, text):
        super().__init__(text)
        self.code = code


class Result:
    def __init__(self, code, lines=(), problems=(), files=()):
        self.code, self.lines, self.problems, self.files = code, list(lines), unique(problems), [str(f) for f in files]


def unique(lines):
    return list(dict.fromkeys(line.strip() for line in lines if line.strip()))


# ---------------------------------------------------------------- the project

def project_of(start):
    """(engine, project file or folder): the folder itself, one folder below it, then its parents."""
    start = Path(start).resolve()
    if start.is_file():
        start = start.parent
    if not start.is_dir():
        raise Stop(USAGE, "no such folder: %s" % start)
    below = sorted(item for item in start.iterdir() if item.is_dir() and not item.name.startswith("."))
    for folder in [start, *below, *start.parents]:
        if (folder / "project.godot").is_file():
            return "godot", folder
        if (folder / "ProjectSettings" / "ProjectVersion.txt").is_file():
            return "unity", folder
        found = sorted(folder.glob("*.uproject")) if folder != folder.parent else []
        if found:
            return "unreal", found[0]
    raise Stop(USAGE, "no project.godot, ProjectSettings/ProjectVersion.txt or .uproject in %s" % start)


# ---------------------------------------------------------------- running

def kill_tree(process):
    if WINDOWS:
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
    else:
        process.kill()


def run(argv, log, limit, cwd=None):
    """(exit code or None when the time limit hit, everything it printed). The log file keeps it all."""
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "ab") as out:
        out.write(("\n$ %s\n" % subprocess.list2cmdline(argv)).encode("utf-8"))
        out.flush()
        start = out.tell()
        process = subprocess.Popen(argv, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, cwd=cwd)
        try:
            code = process.wait(timeout=limit)
        except subprocess.TimeoutExpired:
            kill_tree(process)
            process.wait()
            code = None
        except BaseException:
            kill_tree(process)
            raise
    with open(log, "rb") as handle:
        handle.seek(start)
        return code, handle.read().decode("utf-8", "replace")


def limit_cores(count):
    if WINDOWS:
        import ctypes
        kernel = ctypes.windll.kernel32
        kernel.GetCurrentProcess.restype = ctypes.c_void_p
        kernel.SetProcessAffinityMask.argtypes = (ctypes.c_void_p, ctypes.c_size_t)
        mask = (1 << min(count, os.cpu_count() or count)) - 1
        if not kernel.SetProcessAffinityMask(kernel.GetCurrentProcess(), mask):
            raise Stop(USAGE, "this PC refused --cores %d" % count)
    elif hasattr(os, "sched_setaffinity"):
        os.sched_setaffinity(0, set(sorted(os.sched_getaffinity(0))[:count]))


# ---------------------------------------------------------------- Godot

COLOUR = re.compile(r"\x1b\[[0-9;]*m")
GODOT_PROBLEM = re.compile(r"SCRIPT ERROR|SHADER ERROR|Parse Error|Compile Error|Failed loading resource|Failed to load script|^ERROR: ")


def godot_problems(text):
    """Each error with the place it names on the next line."""
    lines, out = COLOUR.sub("", text).splitlines(), []
    for index, line in enumerate(lines):
        if GODOT_PROBLEM.search(line) and not line.lstrip().startswith("at:"):
            place = lines[index + 1].strip() if index + 1 < len(lines) else ""
            where = re.search(r"\((res://[^)]+)\)", place)
            out.append(line.strip() + ("  " + where.group(1) if where else ""))
    return unique(out)


class Godot:
    title = "Godot"

    def __init__(self, project):
        self.root = project
        self.name = project.name
        text = (project / "project.godot").read_text(encoding="utf-8", errors="replace")
        found = re.search(r'config/features=PackedStringArray\("(\d+\.\d+)', text)
        self.wanted = found.group(1) if found else ""
        self.exe = self._find()

    @staticmethod
    def _find():
        named = os.environ.get("GODOT_PATH") or ""
        return named if os.path.isfile(named) else shutil.which("godot") or shutil.which("godot4")

    def missing(self):
        return None if self.exe else "Godot was not found: set GODOT_PATH, or install it and run `uabs paths --fix`"

    def version(self):
        text = subprocess.run([self.exe, "--version"], capture_output=True, text=True, timeout=60).stdout.strip()
        return text.splitlines()[-1] if text else "unknown"

    def notes(self):
        have = re.match(r"\d+\.\d+", self.version())
        if self.wanted and have and have.group(0) != self.wanted:
            return ["the project was last saved with Godot %s; opening it in %s changes its files" % (self.wanted, have.group(0))]
        return []

    def presets(self):
        try:
            text = (self.root / "export_presets.cfg").read_text(encoding="utf-8", errors="replace")
        except OSError:
            return []
        return re.findall(r'(?m)^\[preset\.\d+\]\s*\n(?:(?!\[).*\n)*?name="([^"]+)"', text)

    def runner(self):
        """(name, arguments) of the project's tests, or None."""
        has = lambda *parts: (self.root.joinpath(*parts)).exists()  # noqa: E731
        folders = [folder for folder in ("test", "tests") if has(folder)]
        if has("addons", "gut", "gut_cmdln.gd"):
            where = [] if has(".gutconfig.json") else ["-gdir=" + ",".join("res://" + f for f in folders or ["test"]), "-ginclude_subdirs"]
            return "GUT", ["-s", "res://addons/gut/gut_cmdln.gd", *where, "-gexit"]
        if has("addons", "gdUnit4", "bin", "GdUnitCmdTool.gd"):
            return "gdUnit4", ["-s", "res://addons/gdUnit4/bin/GdUnitCmdTool.gd", "--ignoreHeadlessMode",
                               *[part for f in folders or ["test"] for part in ("-a", "res://" + f)]]
        for folder in folders:
            if has(folder, "run.gd"):
                return folder + "/run.gd", ["-s", "res://%s/run.gd" % folder]
        return None

    def info(self):
        runner = self.runner()
        return {"tests": runner[0] if runner else "none found (GUT, gdUnit4 or tests/run.gd)",
                "export presets": ", ".join(self.presets()) or "none (add one in Project > Export)"}

    def _base(self):
        return [self.exe, "--headless", "--path", str(self.root)]

    def check(self, job):
        solutions = sorted(self.root.glob("*.csproj"))
        if solutions:
            dotnet = shutil.which("dotnet")
            if not dotnet:
                return Result(NO_VERDICT, ["a C# project needs the .NET SDK (10 or newer for Godot 4.8)"])
            code, text = job.run([dotnet, "build", str(solutions[0]), "-nologo", "-v", "q"])
            if code != 0:
                return Result(FAULT if code else NO_VERDICT, ["C# does not build"], re.findall(r".*error [A-Z]+\d+.*", text))
        code, text = job.run(self._base() + ["--import"])
        if code is None:
            return job.timed_out()
        problems = godot_problems(text)
        handle, script = tempfile.mkstemp(suffix=".gd", prefix="uabs-check-")
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as out:
                out.write(GODOT_CHECK)
            code, text = job.run(self._base() + ["-s", script.replace("\\", "/")])
        finally:
            os.unlink(script)
        if code is None:
            return job.timed_out()
        problems += [line for line in godot_problems(text) if "uabs-check-" not in line]
        count = re.search(r"UABS-CHECKED (\d+)", text)
        bad = re.findall(r"UABS-BAD (\S.*)", text)
        problems += ["does not load: " + path for path in bad if not any(path.strip() in line for line in problems)]
        if not count:
            return Result(NO_VERDICT, ["the check script did not finish"], problems)
        return Result(FAULT if problems or bad or code else PASS,
                      ["%s scripts, scenes and resources loaded" % count.group(1),
                       "not covered: shaders (they compile only with a window: use `shot`)"], problems)

    def test(self, job):
        runner = self.runner()
        if not runner:
            return Result(NO_VERDICT, ["no tests: add GUT or gdUnit4, or a SceneTree script tests/run.gd that ends in quit(1) on failure"])
        name, args = runner
        report = job.folder / "results.xml"
        if name == "GUT":
            args = [*args, "-gjunit_xml_file=" + str(report).replace("\\", "/")]
            if job.args.filter:
                args.append("-gunit_test_name=" + job.args.filter)
        report.unlink(missing_ok=True)
        job.run(self._base() + ["--import"])
        code, text = job.run(self._base() + args)
        if code is None:
            return job.timed_out()
        problems = [line for line in godot_problems(text) if "SCRIPT ERROR" in line or "Parse Error" in line or "Failed to load script" in line]
        if name == "GUT":
            return junit_result(report, code, problems, name)
        return Result(FAULT if code or problems else PASS, ["%s, exit %s" % (name, code)],
                      problems or ([] if not code else COLOUR.sub("", text).splitlines()[-8:]))

    def build(self, job):
        presets = self.presets()
        preset = job.args.preset or (presets[0] if presets else None)
        if preset not in presets:
            raise Stop(USAGE, "export preset %s; this project has: %s" % ("missing" if not preset else '"%s" not found' % preset, ", ".join(presets) or "none"))
        checked = self.check(job)
        if checked.code != PASS and not job.args.dry_run:
            checked.lines.insert(0, "not exported: Godot would have packed the faults below and reported success")
            return checked
        cfg = (self.root / "export_presets.cfg").read_text(encoding="utf-8", errors="replace")
        block = cfg.split('name="%s"' % preset, 1)[1].split("[preset.", 1)[0]
        platform = (re.search(r'platform="([^"]+)"', block) or [None, preset])[1]
        ending = {"Windows Desktop": ".exe", "Linux": "", "macOS": ".zip", "Android": ".apk", "iOS": ".ipa"}.get(platform, "")
        target = job.out / ("index.html" if platform == "Web" else self.name + ending)
        before = time.time()
        code, text = job.run(self._base() + ["--export-debug" if job.args.debug else "--export-release", preset, str(target)])
        if code is None:
            return job.timed_out()
        problems = godot_problems(text)
        made = target.is_file() and target.stat().st_mtime >= before - 2
        return Result(PASS if code == 0 and made and not problems else FAULT,
                      ["preset %s" % preset, "the shader baker does not run in a headless export"], problems,
                      [target] if made else [])

    def shot(self, job):
        code, text = job.run([self.exe, "--path", str(self.root), "--write-movie", str(job.folder / "frame.png"), "--fixed-fps", "30",
                              "--quit-after", str(job.args.frames), "--resolution", job.args.size,
                              *(["--scene", job.args.scene] if job.args.scene else [])])
        return frames_result(job, code, sorted(job.folder.glob("frame*.png")), godot_problems(text))


def png_size(path):
    head = path.read_bytes()[:24]
    return "%dx%d" % struct.unpack(">II", head[16:24]) if head[:8] == b"\x89PNG\r\n\x1a\n" and len(head) == 24 else "unreadable"


def frames_result(job, code, frames, problems):
    """Only the frames of this run are moved to the user's folder; nothing in it is cleared."""
    frames = [Path(shutil.move(str(path), str(job.out / path.name))) for path in frames]
    if code is None:
        return job.timed_out()
    if not frames:
        return Result(FAULT, ["no frame was written (exit %s)" % code], problems)
    size = png_size(frames[-1])
    lines = ["%d frames, %s at 30 fps; look at the last one, not the first" % (len(frames), size)]
    if size != job.args.size:
        lines.append("asked for %s: the project's own window size decided" % job.args.size)
    return Result(FAULT if problems or code or size == "unreadable" else PASS, lines, problems, [frames[-1]])


def junit_result(report, code, problems, name):
    try:
        root = ElementTree.parse(report).getroot()
    except (OSError, ElementTree.ParseError):
        return Result(NO_VERDICT if not problems else FAULT, ["%s wrote no report (exit %s)" % (name, code)], problems)
    cases = list(root.iter("testcase"))
    failed = [case for case in cases if case.find("failure") is not None or case.find("error") is not None]
    if not cases:
        return Result(NO_VERDICT, ["%s ran no test" % name], problems)
    return Result(FAULT if failed or problems or code else PASS, ["%s: %d of %d tests passed" % (name, len(cases) - len(failed), len(cases))],
                  ["failed: %s" % ".".join(filter(None, (case.get("classname"), case.get("name")))) for case in failed] + problems)


# ---------------------------------------------------------------- Unity

class Unity:
    title = "Unity"

    def __init__(self, project):
        self.root, self.name = project, project.name
        text = (project / "ProjectSettings" / "ProjectVersion.txt").read_text(encoding="utf-8", errors="replace")
        found = re.search(r"m_EditorVersion:\s*(\S+)", text)
        self.wanted = found.group(1) if found else ""
        local = os.path.expandvars(r"%LOCALAPPDATA%\Unity\bin\unity.exe") if WINDOWS else ""
        self.exe = shutil.which("unity") or (local if os.path.isfile(local) else None)

    def missing(self):
        return None if self.exe else "Unity's command line tool `unity` was not found; Unity's page: https://docs.unity.com/en-us/unity-cli"

    def version(self):
        return self.wanted

    def notes(self):
        return []

    def info(self):
        cli = subprocess.run([self.exe, "--version"], capture_output=True, text=True, timeout=60).stdout.strip()
        return {"unity command": cli, "live editor": "`unity command --query <word>` once `unity pipeline install` added the package",
                "official guides": "`unity skill show --skill unity-cli` (also unity-pipeline, create-ui, light-scene ...)"}

    def _args(self, job):
        return ["--non-interactive", "--timeout", str(int(job.limit))]

    def _outcome(self, code, text):
        """A compile error is the project's fault; an editor that never got that far gives no verdict."""
        errors = unique(re.findall(r"\S.*?\berror CS\d+:.*", text))
        if errors:
            return Result(FAULT, ["scripts do not compile"], errors)
        if code is None:
            return Result(NO_VERDICT, ["stopped at the time limit; a first import is slow, raise --timeout"])
        tail = [line for line in text.splitlines() if re.search(r"(?i)^\s*(error|\[crash\])|licen[cs]e.*(not|no |expired|invalid)|already open|another unity", line)]
        return Result(NO_VERDICT, ["Unity stopped with exit %s before it could tell" % code], tail[-6:])

    def check(self, job):
        code, text = job.run([self.exe, "run", str(self.root), "--no-tail", "--log-file", str(job.folder / "editor.log"), *self._args(job)])
        if code == 0:
            return Result(PASS, ["all scripts compile and the assets import", "not covered: missing references inside scenes and prefabs"])
        return self._outcome(code, text)

    def test(self, job):
        report = job.folder / "results.xml"
        modes = [job.args.mode] if job.args.mode else ["EditMode", "PlayMode"]
        lines, problems, total = [], [], 0
        for mode in modes:
            report.unlink(missing_ok=True)
            argv = [self.exe, "test", str(self.root), "--mode", mode, "-o", str(report), *self._args(job)]
            code, text = job.run(argv + (["--filter", job.args.filter] if job.args.filter else []))
            try:
                root = ElementTree.parse(report).getroot()
            except (OSError, ElementTree.ParseError):
                if job.args.dry_run:
                    continue
                return self._outcome(code, text)
            count, passed = int(root.get("total") or 0), int(root.get("passed") or 0)
            total += count
            lines.append("%s: %d of %d tests passed" % (mode, passed, count))
            for case in root.iter("test-case"):
                if case.get("result") == "Failed":
                    message = (case.findtext("failure/message") or "").strip().splitlines()
                    problems.append("failed: %s%s" % (case.get("fullname"), "  " + message[0].strip() if message else ""))
            if code != 0 and not problems:
                problems.append("%s ended with exit %s" % (mode, code))
        return Result(FAULT if problems else PASS if total else NO_VERDICT, lines if total else lines + ["the project has no tests"], problems)

    def build(self, job):
        target = job.args.target or ("StandaloneWindows64" if WINDOWS else "StandaloneOSX" if sys.platform == "darwin" else "StandaloneLinux64")
        ending = {"StandaloneWindows64": ".exe", "StandaloneOSX": ".app", "Android": ".apk"}.get(target, "")
        what = ["--profile", job.args.preset] if job.args.preset else ["--target", target]
        output = job.out / (self.name + ending)
        code, text = job.run([self.exe, "build", str(self.root), *what, "-o", str(output), "--no-tail", *self._args(job)])
        if code == 0 and output.exists():
            return Result(PASS, [" ".join(what)], files=[output])
        return self._outcome(code, text)

    def shot(self, job):
        raise Stop(USAGE, "Unity has no unattended capture without its Pipeline package. Once: unity pipeline install \"%s\". "
                          "Then with the editor open: unity command capture game_view --output-path shot.png --project-path \"%s\"" % (self.root, self.root))


# ---------------------------------------------------------------- Unreal

def unreal_problems(text):
    out = []
    for line in text.splitlines():
        line = re.sub(r"^\[[\d.:-]+\]\[\s*\d+\]", "", line).strip()
        if re.search(r"\bError: |\berror (C|LNK|MSB)\d+|: fatal error|AutomationTool exiting with ExitCode=[1-9]|^ERROR: |^(?:Unhandled exception. )?[\w.]+Exception: ", line):
            out.append(line)
    return unique(out)


def unreal_roots():
    """{version or build id: engine folder} from the launcher's list and the registry of source builds."""
    named = os.environ.get("UABS_UNREAL_ROOT")
    if named:
        return {"UABS_UNREAL_ROOT": Path(named)}
    roots = {}
    listing = Path(os.environ.get("ProgramData") or "/nowhere") / "Epic" / "UnrealEngineLauncher" / "LauncherInstalled.dat"
    try:
        for item in json.loads(listing.read_text(encoding="utf-8-sig")).get("InstallationList") or []:
            name = str(item.get("AppName") or "")
            if re.fullmatch(r"UE_\d+\.\d+", name):
                roots[name[3:]] = Path(item.get("InstallLocation") or "")
    except (OSError, ValueError, AttributeError):
        pass
    if WINDOWS:
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Epic Games\Unreal Engine\Builds") as key:
                for index in range(winreg.QueryInfoKey(key)[1]):
                    name, value, _ = winreg.EnumValue(key, index)
                    roots[name] = Path(value)
        except OSError:
            pass
    return {name: root for name, root in roots.items() if (root / "Engine" / "Build" / "Build.version").is_file()}


def unreal_map(name):
    """The engine's own name of a map. Git Bash turns /Game/X into C:/Program Files/Git/Game/X, and people pass the .umap file."""
    name = name.replace("\\", "/")
    inside = re.search(r"/Content/(.+)\.umap$", name, re.I)
    if inside:
        return "/Game/" + inside[1]
    drive = re.match(r"(?:[A-Za-z]:/(?:.*?/)?)?(Game/.+)$", name)
    return "/" + drive[1] if drive else name


class Unreal:
    title = "Unreal"

    def __init__(self, project):
        self.file, self.root, self.name = project, project.parent, project.stem
        try:
            self.data = json.loads(project.read_text(encoding="utf-8-sig"))
        except ValueError as exc:
            raise Stop(FAULT, "%s is not valid JSON: %s" % (project.name, exc)) from exc
        self.wanted = str(self.data.get("EngineAssociation") or "")
        self.roots = unreal_roots()
        self.engine = self.roots.get(self.wanted) or self.roots.get("UABS_UNREAL_ROOT")
        self.has_code = (self.root / "Source").is_dir()

    def missing(self):
        if self.engine:
            return None
        return "Unreal %s was not found (installed: %s); set UABS_UNREAL_ROOT for an engine the launcher does not list" % (
            self.wanted or "version of this project", ", ".join(sorted(self.roots)) or "none")

    def version(self):
        data = json.loads((self.engine / "Engine" / "Build" / "Build.version").read_text(encoding="utf-8-sig"))
        return "%s.%s.%s" % (data["MajorVersion"], data["MinorVersion"], data["PatchVersion"])

    def notes(self):
        off = {item.get("Name") for item in self.data.get("Plugins") or [] if item.get("Enabled") is False}
        game = self.root / "Config" / "DefaultGame.ini"
        raw = game.read_bytes() if game.is_file() else b""
        text = raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8", errors="replace")
        blocked = re.search(r"^\s*[+.]?BlockedNames\s*=\s*\"?ShellToolset", text, re.M | re.I)
        if (self.engine / "Engine/Plugins/Experimental/Toolsets/ShellToolset").is_dir() and "AllToolsets" not in off and not blocked:
            return ["the open editor's MCP server (127.0.0.1:8000, no password) offers a tool that runs PowerShell; to take it away, put "
                    "+BlockedNames=ShellToolset under [/Script/ToolsetRegistry.ToolsetRegistrySettings] in Config/DefaultGame.ini"]
        return []

    def info(self):
        return {"C++ code": "yes" if self.has_code else "no", "tests": "Automation filter `Project` (use --filter for another)",
                "engine folder": str(self.engine)}

    def _tool(self, *parts):
        path = self.engine.joinpath("Engine", *parts)
        if not path.is_file():
            raise Stop(MISSING, "%s is not in this engine install" % "/".join(parts))
        return str(path)

    def _editor(self):
        return [self._tool("Binaries", "Win64", "UnrealEditor-Cmd.exe") if WINDOWS else self._tool("Binaries", "Linux", "UnrealEditor-Cmd"), str(self.file)]

    def _compile(self, job):
        if not self.has_code:
            return None
        script = self._tool("Build", "BatchFiles", "Build.bat") if WINDOWS else self._tool("Build", "BatchFiles", "Linux", "Build.sh")
        code, text = job.run([script, self.name + "Editor", "Win64" if WINDOWS else "Linux", "Development", "-Project=%s" % self.file, "-WaitMutex"])
        if code == 0:
            return None
        return job.timed_out() if code is None else Result(FAULT, ["the C++ code does not build"], unreal_problems(text) or text.splitlines()[-8:])

    def _epic_folders(self):
        """The engine plugins' content folders: their Blueprints are Epic's to check."""
        names = ["/Engine/"]
        for _, inner, files in os.walk(self.engine / "Engine" / "Plugins"):
            plugin = next((name for name in files if name.endswith(".uplugin")), None)
            if plugin:
                if "Content" in inner:
                    names.append("/%s/" % plugin[:-8])
                inner[:] = []
        return names

    def check(self, job):
        failed = self._compile(job)
        if failed:
            return failed
        code, text = job.run([*self._editor(), "-run=CompileAllBlueprints", "-IgnoreFolder=" + ",".join(self._epic_folders()),
                              "-unattended", "-nullrhi", "-nosplash", "-stdout"])
        if code is None:
            return job.timed_out()
        done = re.search(r"Compiling Completed with (\d+) errors and (\d+) warnings and (\d+) blueprints that failed to load", text)
        problems = unreal_problems(text)
        if not done:
            return Result(NO_VERDICT, ["the editor stopped with exit %s before the Blueprints were checked" % code], problems[-8:])
        errors, warnings, lost = map(int, done.groups())
        return Result(FAULT if errors or lost or code else PASS,
                      [("C++ builds; " if self.has_code else "") + "%d Blueprints compiled, %d errors, %d warnings, %d failed to load"
                       % (len(re.findall(r"Loading and Compiling: ", text)), errors, warnings, lost)], problems)

    def test(self, job):
        failed = self._compile(job)
        if failed:
            return failed
        wanted = job.args.filter or "Project"
        code, text = job.run([*self._editor(), "-ExecCmds=Automation RunTests %s;Quit" % wanted, "-ReportExportPath=%s" % (job.folder / "report"),
                              "-unattended", "-nullrhi", "-nosplash", "-stdout", "-FullStdOutLogOutput"])
        if code is None:
            return job.timed_out()
        if "No automation tests matched" in text:
            return Result(NO_VERDICT, ["no automation test matches `%s`" % wanted])
        results = re.findall(r"Test Completed\. Result=\{(\w+)\} Name=\{[^}]*\} Path=\{([^}]*)\}", text)
        failed = [path for result, path in results if result != "Success"]
        if not results:
            return Result(NO_VERDICT, ["the editor stopped with exit %s and ran no test" % code], unreal_problems(text)[-8:])
        return Result(FAULT if failed or code else PASS, ["%d of %d tests passed" % (len(results) - len(failed), len(results)),
                                                         "not covered: tests that need a picture (this run has no graphics)"],
                      ["failed: " + path for path in failed] + ([line for line in unreal_problems(text) if "Automation" in line] if failed else []))

    def build(self, job):
        script = self._tool("Build", "BatchFiles", "RunUAT.bat" if WINDOWS else "RunUAT.sh")
        argv = [script, "BuildCookRun", "-project=%s" % self.file, "-platform=%s" % (job.args.target or ("Win64" if WINDOWS else "Linux")),
                "-clientconfig=%s" % ("Development" if job.args.debug else "Shipping"), "-cook", "-stage", "-pak", "-archive",
                "-archivedirectory=%s" % job.out, "-unattended", "-utf8output", "-nop4"]
        lines = ["%s build" % ("Development" if job.args.debug else "Shipping")]
        code, text = job.run(argv + (["-build"] if self.has_code else []))
        # A project without code still needs a compiled target when its plugins differ from the engine's defaults. The
        # engine gives the reason once; later runs only miss a file. The target it wrote for itself is there each time.
        if code and not self.has_code and any((self.root / "Intermediate" / "Source").glob("*.Target.cs")):
            reason = re.search(r"is being treated as a code-based project .* because: (.+?)\.? Creating", text)
            lines.append("no code of its own, but it needs a C++ compiler: %s" % (reason[1] if reason else "its plugins differ from the engine's defaults"))
            code, text = job.run(argv + ["-build"])
        if code is None:
            return job.timed_out()
        made = sorted(path for path in job.out.glob("*/*") if path.suffix.lower() in (".exe", ".sh", ".apk"))
        return Result(PASS if code == 0 and made else FAULT, lines,
                      unreal_problems(text) if code or not made else [], made)

    def shot(self, job):
        width, height = job.args.size.split("x")
        begin = time.time()
        code, text = job.run([*self._editor(), *([unreal_map(job.args.scene)] if job.args.scene else []), "-game", "-RenderOffScreen", "-unattended", "-nosplash",
                              "-ResX=" + width, "-ResY=" + height, "-ForceRes", "-benchmark", "-fps=30",
                              "-benchmarkseconds=%g" % (job.args.frames / 30), "-dumpmovie", "-stdout"])
        frames = [path for path in sorted((self.root / "Saved" / "Screenshots").glob("*/MovieFrame*.png")) if path.stat().st_mtime >= begin - 2]
        problems = unreal_problems(text)
        return frames_result(job, code, frames, [line for line in problems if "LogScript" in line or "PIE" in line or "LogStreaming" in line] if frames else problems)


ENGINES = {"godot": Godot, "unity": Unity, "unreal": Unreal}


# ---------------------------------------------------------------- the command

class Job:
    def __init__(self, engine, args):
        self.args = args
        self.limit = args.timeout or LIMITS[args.command]
        self.folder = Path(tempfile.gettempdir()) / "uabs-engine" / re.sub(r"[^\w.-]+", "-", "%s-%s" % (engine.name, args.command))
        shutil.rmtree(self.folder, ignore_errors=True)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.log = self.folder / "run.log"
        self.out = None
        if args.command in ("build", "shot"):
            if not args.out:
                raise Stop(USAGE, "--out FOLDER is needed: where the %s go%s" % (("game", "es") if args.command == "build" else ("frames", "")))
            self.out = Path(args.out).resolve()
            if self.out == engine.root or (isinstance(engine, Godot) and engine.root in self.out.parents):
                raise Stop(USAGE, "--out must be outside the project folder, or the engine imports its own output")
            if not args.dry_run:
                self.out.mkdir(parents=True, exist_ok=True)

    def run(self, argv):
        if self.args.dry_run:
            print("  " + subprocess.list2cmdline([str(part) for part in argv]))
            return 0, ""
        return run([str(part) for part in argv], self.log, self.limit)

    def timed_out(self):
        return Result(NO_VERDICT, ["stopped at the time limit of %d s; raise it with --timeout" % self.limit])


def hold_lock(name, seconds, wait):
    holder = "uabs engine %s (%d)" % (name, os.getpid())
    deadline, told = time.time() + wait, False
    while True:
        ok, info = machine_lock.acquire("game-engine", holder, ttl=int(seconds), pid=os.getpid())
        if ok:
            return holder
        if time.time() >= deadline:
            raise Stop(NO_VERDICT, "another engine run holds this PC: %s" % (info.get("holder") or "unknown"))
        if not told:
            print("waiting for: %s" % (info.get("holder") or "another engine run"), file=sys.stderr)
            told = True
        time.sleep(3)


def parse(argv):
    ap = argparse.ArgumentParser(prog="uabs engine", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("info", *LIMITS))
    ap.add_argument("project", nargs="?", default=".", help="project folder (default: here)")
    ap.add_argument("--out", help="build, shot: folder for the result, outside the project")
    ap.add_argument("--filter", help="test: only tests whose name matches")
    ap.add_argument("--mode", choices=("EditMode", "PlayMode"), help="test, Unity: one mode only (default: both)")
    ap.add_argument("--preset", help="build: Godot export preset or Unity build profile (default: the first preset)")
    ap.add_argument("--target", help="build: Unity target or Unreal platform (default: this system)")
    ap.add_argument("--debug", action="store_true", help="build: a debug (Godot) or Development (Unreal) build")
    ap.add_argument("--scene", help="shot: scene (Godot) or map such as /Game/Maps/Main (Unreal); default: the start scene")
    ap.add_argument("--frames", type=int, default=90, help="shot: frames to render at 30 fps (default 90)")
    ap.add_argument("--size", default="1280x720", help="shot: WIDTHxHEIGHT")
    ap.add_argument("--timeout", type=int, help="seconds per engine start (default: %s)" % ", ".join("%s %d" % pair for pair in LIMITS.items()))
    ap.add_argument("--cores", type=int, help="use only this many processor threads")
    ap.add_argument("--wait", type=int, default=1800, help="seconds to wait while another engine run holds the PC")
    ap.add_argument("--dry-run", action="store_true", help="print the engine commands, run nothing")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    if not re.fullmatch(r"[1-9]\d*x[1-9]\d*", args.size) or args.frames < 1 or (args.cores is not None and args.cores < 1):
        ap.error("--size is WIDTHxHEIGHT; --frames and --cores are at least 1")
    return args


def show(args, engine, result, seconds, log):
    if args.json:
        print(json.dumps({"engine": engine.title, "version": engine.version(), "project": str(engine.root), "command": args.command,
                          "verdict": WORD[result.code], "seconds": round(seconds), "notes": result.lines, "problems": result.problems,
                          "files": result.files, "log": str(log)}, indent=1))
        return
    print("%s  %s  %s %s  %s  %ds" % (WORD[result.code], args.command, engine.title, engine.version(), engine.name, seconds))
    for line in result.lines:
        print("  " + line)
    for line in result.problems[:SHOWN]:
        print("  ! " + line[:300])
    if len(result.problems) > SHOWN:
        print("  ! and %d more in the log" % (len(result.problems) - SHOWN))
    for path in result.files:
        print("  -> " + path)
    print("  log: %s" % log)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = parse(argv)
    holder = None
    try:
        kind, project = project_of(args.project)
        engine = ENGINES[kind](project)
        reason = engine.missing()
        if reason:
            raise Stop(MISSING, reason)
        if args.command == "info":
            facts = {"engine": engine.title, "version": engine.version(), "project": str(engine.root), "project wants": engine.wanted or "any",
                     **engine.info(), "notes": engine.notes()}
            if args.json:
                print(json.dumps(facts, indent=1))
            else:
                for key, value in facts.items():
                    for item in value if isinstance(value, list) else [value]:
                        print("%-15s %s" % (key, item))
            return PASS
        job = Job(engine, args)
        if args.dry_run:
            getattr(engine, args.command)(job)
            return PASS
        if args.cores:
            limit_cores(args.cores)
        holder = hold_lock("%s %s" % (args.command, engine.name), job.limit * 3 + 60, args.wait)
        begin = time.time()
        result = getattr(engine, args.command)(job)
        show(args, engine, result, time.time() - begin, job.log)
        return result.code
    except Stop as exc:
        print(str(exc), file=sys.stderr)
        return exc.code
    finally:
        if holder:
            machine_lock.release("game-engine", holder)


if __name__ == "__main__":
    raise SystemExit(main())
