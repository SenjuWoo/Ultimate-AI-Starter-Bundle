#!/usr/bin/env python3
"""Check, test, build or photograph a Godot, Unity or Unreal project from the command line.

    uabs engine info  [project]                     engine, versions and what each command would use
    uabs engine check [project]                     do all scripts, scenes and Blueprints load and compile
    uabs engine test  [project] [--filter NAME]     run the project's own tests (Godot and Unity: a file that does not load fails it too)
    uabs engine build [project] --out FOLDER        make the game the player runs
    uabs engine shot  [project] --out FOLDER        real rendered frames, nobody at the PC

An engine's exit code is not a verdict. Godot 4.8 exports a game with a broken script and exits 0
without a word; its --check-only calls every script that uses an autoload broken; Unreal writes a
quarter megabyte of log around one error line. This tool picks the engine the project asks for, runs
the command that was proven on it, reads the log and prints the verdict with only the lines that matter.

Exit codes: 0 passed, 1 the project has a fault, 2 wrong use, 3 the engine (or the version the project
wants) is not installed, 4 no verdict (time limit, licence, no tests, project open in an editor).
One engine runs at a time on this machine (lock `game-engine`), and `--cores N` limits a heavy build.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import time
import traceback
import xml.etree.ElementTree as ElementTree
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import machine_lock  # noqa: E402

WINDOWS = os.name == "nt"
PASS, FAULT, USAGE, MISSING, NO_VERDICT = 0, 1, 2, 3, 4
WORD = {PASS: "PASS", FAULT: "FAIL", NO_VERDICT: "NO VERDICT"}
LIMITS = {"check": 1200, "test": 1800, "build": 7200, "shot": 600}
SHOWN = 20
AFTER_ERROR = 20    # seconds a test script gets to end by itself after a script error

# Loads every script, scene and resource inside the running project, so autoloads and class names exist.
# Godot names a broken picture or model once and is silent from then on, so each import is looked up as well. Some damaged
# files it stores without a word: a picture without a size (the third number of the stored file) or a sound without a length.
GODOT_CHECK = '''extends SceneTree
const LISTED := ["tscn", "scn", "tres", "res"]
var bad: Array[String] = []
var count := 0
func _initialize() -> void:
	_walk("res://")
	print("UABS-CHECKED ", count)
	for path in bad:
		print("UABS-BAD ", path)
	quit(1 if bad else 0)
func _walk(folder: String) -> void:
	if folder != "res://" and FileAccess.file_exists(folder.path_join(".gdignore")):
		return
	for name in DirAccess.get_directories_at(folder):
		if not name.begins_with("."):
			_walk(folder.path_join(name))
	for name in DirAccess.get_files_at(folder):
		var path := folder.path_join(name)
		if name.get_extension() == "import":
			_imported(path)
		elif name.get_extension() == "gd" or name.get_extension() in LISTED:
			count += 1
			if name.get_extension() != "gd":
				for entry in ResourceLoader.get_dependencies(path):
					_needed(path, entry)
			var res := ResourceLoader.load(path)
			if res == null or (res is GDScript and not res.can_instantiate() and not res.is_abstract()):
				bad.append(path)
func _imported(path: String) -> void:
	var source := path.trim_suffix(".import")
	var facts := ConfigFile.new()
	if not FileAccess.file_exists(source) or facts.load(path) != OK:
		return
	var whole: bool = facts.get_value("remap", "valid", true)
	var empty := false
	for made in facts.get_value("deps", "dest_files", []):
		var stored := FileAccess.open(made, FileAccess.READ)
		whole = whole and stored != null
		if stored != null and made.get_extension() == "ctex" and stored.get_length() > 12:
			stored.seek(8)
			empty = empty or stored.get_32() == 0
	if whole and str(facts.get_value("remap", "type", "")).begins_with("AudioStream"):
		var sound := ResourceLoader.load(source) as AudioStream
		empty = sound == null or sound.get_length() == 0.0
	if not whole:
		bad.append(source + "\\tGodot could not import it")
	elif empty:
		bad.append(source + "\\tnothing is in it after the import: the file is damaged")
func _needed(path: String, entry: String) -> void:
	var parts := entry.split("::")
	var id := ResourceUID.text_to_id(parts[0])
	var target := parts[parts.size() - 1]
	if id != ResourceUID.INVALID_ID and ResourceUID.has_id(id):
		target = ResourceUID.get_id_path(id)
	if not ResourceLoader.exists(target) and not FileAccess.file_exists(target):
		bad.append(path + "\\tit needs " + target)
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

def projects_in(folder):
    """[(engine, project file or folder, the file that names it)] directly in this folder."""
    marks = [("godot", folder / "project.godot"), ("unity", folder / "ProjectSettings" / "ProjectVersion.txt")]
    found = [(kind, folder, mark) for kind, mark in marks if mark.is_file()]
    return found + [("unreal", mark, mark) for mark in sorted(folder.glob("*.uproject")) if folder != folder.parent]


def project_of(start):
    """(engine, project file or folder): the file itself, or the folder, one folder below it, then its parents."""
    start = Path(start).resolve()
    if start.is_file():
        home = start.parent.parent if start.name == "ProjectVersion.txt" else start.parent
        named = [found for found in projects_in(home) if found[2] == start]
        if named:
            return named[0][:2]
        start = start.parent
    if not start.is_dir():
        raise Stop(USAGE, "no such folder: %s" % start)
    below = sorted(item for item in start.iterdir() if item.is_dir() and not item.name.startswith("."))
    for level in ([start], below, *([folder] for folder in start.parents)):
        found = [item for folder in level for item in projects_in(folder)]
        if len(found) > 1:
            raise Stop(USAGE, "more than one project here; name the one you mean: %s" % ", ".join(str(item[2]) for item in found))
        if found:
            return found[0][:2]
    raise Stop(USAGE, "no project.godot, ProjectSettings/ProjectVersion.txt or .uproject in %s" % start)


# ---------------------------------------------------------------- running

def which(name):
    """The program in a folder that PATH names in full. Windows looks in the current folder first,
    and that can be a project somebody else made."""
    endings = os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").split(os.pathsep) if WINDOWS else [""]
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        folder = folder.strip('"')
        if not os.path.isabs(folder) or (WINDOWS and not os.path.splitdrive(folder)[0]):
            continue
        for ending in endings:
            path = os.path.join(folder, name + ending.lower())
            if os.path.isfile(path) and os.access(path, os.X_OK):
                return path
    return None


def _windows_job(process=None, group=None, end=True):
    """A Windows job around the program: when this tool is ended from outside, Windows ends all of it.
    With `group`, close that job: with everything still in it, or letting that live."""
    import ctypes
    kernel, handle = ctypes.WinDLL("kernel32"), ctypes.c_void_p
    kernel.CreateJobObjectW.restype = handle
    kernel.CreateJobObjectW.argtypes = (handle, handle)
    kernel.SetInformationJobObject.argtypes = (handle, ctypes.c_int, handle, ctypes.c_uint32)
    kernel.AssignProcessToJobObject.argtypes = (handle, handle)
    kernel.CloseHandle.argtypes = (handle,)
    limits = ctypes.create_string_buffer(144 if ctypes.sizeof(handle) == 8 else 112)    # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
    struct.pack_into("<I", limits, 16, 0x2000 if end else 0)                            # LimitFlags: KILL_ON_JOB_CLOSE
    job = group or kernel.CreateJobObjectW(None, None)
    ready = job and kernel.SetInformationJobObject(job, 9, limits, len(limits))
    if ready and not group and kernel.AssignProcessToJobObject(job, int(process._handle)):
        return job
    if job:
        kernel.CloseHandle(job)
    return None


def start(argv, **options):
    """Popen for a program that must not outlive this tool. Follow it with let_go, or kill_tree to stop it."""
    if not WINDOWS:
        return subprocess.Popen(argv, start_new_session=True, **options)
    process = subprocess.Popen(argv, **options)
    process.group = _windows_job(process)
    return process


def let_go(process, end=False):
    """The program is done. What it left running on purpose (a licence client, a shader server) may stay."""
    if getattr(process, "group", None):
        process.group = _windows_job(group=process.group, end=end)


def kill_tree(process):
    if WINDOWS:     # by its full path: Windows looks in the current folder first, here a project
        taskkill = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "taskkill.exe")
        subprocess.run([taskkill, "/PID", str(process.pid), "/T", "/F"], capture_output=True)
        let_go(process, end=True)
    else:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)


def command_line(argv):
    """cmd.exe reads what a batch file gets a second time. In quotes an & is safe; % ! ^ are not.
    RunUAT.bat takes the quotes off and would run what stands behind the &."""
    if not (WINDOWS and argv[0].lower().endswith((".bat", ".cmd"))):
        return argv
    unsafe = '%!^"' + ("&" if argv[0].lower().endswith("runuat.bat") else "")
    for part in argv:
        if set(part) & set(unsafe):
            raise Stop(USAGE, "Unreal's own batch file cannot take one of these in a path: %s; move or rename: %s" % (" ".join(unsafe[:3] + unsafe[4:]), part))
    return " ".join('"%s"' % part if re.search(r"[\s&|<>()]", part) else part for part in argv)


def run(argv, log, limit, cwd=None, error=None):
    """(exit code or None when it was stopped, everything it printed). The log file keeps it all.
    It is stopped at the time limit, or a little after its output matches `error`."""
    log.parent.mkdir(parents=True, exist_ok=True)
    line = command_line(argv)

    def said():
        with open(log, "rb") as handle:
            handle.seek(begin)
            return handle.read().decode("utf-8", "replace")
    with open(log, "ab") as out:
        out.write(("\n$ %s\n" % (line if isinstance(line, str) else subprocess.list2cmdline(line))).encode("utf-8"))
        out.flush()
        begin, code, deadline = out.tell(), None, time.monotonic() + limit
        process = start(line, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, cwd=cwd)
        try:
            while code is None and time.monotonic() < deadline:
                try:
                    code = process.wait(timeout=max(0.01, min(2, deadline - time.monotonic())))
                except subprocess.TimeoutExpired:
                    if error and error.search(said()):
                        deadline, error = min(deadline, time.monotonic() + AFTER_ERROR), None
            if code is None:
                kill_tree(process)
                process.wait()
        except BaseException:
            kill_tree(process)
            raise
        finally:
            let_go(process)
    return code, said()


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


GODOT_BROKEN = re.compile(r"SCRIPT ERROR|Parse Error|Failed to load script")


def last_lines(text):
    return [line for line in COLOUR.sub("", text).splitlines() if line.strip()][-8:]


def godot_problems(text, said=None):
    """Each error with the place it names behind it. With the list `said`, what a script reports with push_error()
    goes there: while the editor opens a project that is a plugin's own message, not a file that does not load."""
    lines, out, index = COLOUR.sub("", text).splitlines(), [], 0
    while index < len(lines):
        line = lines[index]
        index += 1
        if not GODOT_PROBLEM.search(line) or line.lstrip().startswith("at:"):
            continue
        end = index  # the place stands behind the last line of a message
        while end < len(lines) and not re.match(r"\s*at: |(?:[A-Z]+ )*(?:ERROR|WARNING): ", lines[end]):
            end += 1
        place = lines[end].strip() if end < len(lines) else ""
        where = re.search(r"\((res://[^)]+)\)", place)
        if said is not None and place.startswith("at: push_error "):
            said.append(line.strip())
            index = end
        else:
            out.append(line.strip() + ("  " + where.group(1) if where and place.startswith("at:") else ""))
    return unique(out)


class Godot:
    title = "Godot"

    def __init__(self, project):
        self.root = project
        self.name = project.name
        text = (project / "project.godot").read_text(encoding="utf-8", errors="replace")
        found = re.search(r'config/features=PackedStringArray\("(\d+\.\d+)', text)
        layout = re.search(r"(?m)^config_version=(\d+)", text)
        self.wanted = found[1] if found else "3" if layout and int(layout[1]) < 5 else ""
        self.quiet = re.search(r"(?m)^run/disable_std(?:err|out)=true", text)
        self.said = []
        self.exe = self._find()

    @staticmethod
    def _find():
        named = os.environ.get("GODOT_PATH") or ""
        return named if os.path.isfile(named) else which("godot") or which("godot4")

    def missing(self):
        return None if self.exe else "Godot was not found: set GODOT_PATH, or install it and run `uabs paths --fix`"

    def version(self):
        text = subprocess.run([self.exe, "--version"], capture_output=True, text=True, timeout=60).stdout.strip()
        return text.splitlines()[-1] if text else "unknown"

    def _other(self):
        """The installed version, when the project was saved by another one."""
        have = re.match(r"\d+\.\d+", self.version())
        return have[0] if have and self.wanted and have[0] != self.wanted else None

    def notes(self):
        return ["the project was saved by Godot %s; opening it in %s changes its files" % (self.wanted, self._other())] if self._other() else []

    def unfit(self, args):
        """Why this Godot must not open the project."""
        if self._other() and not args.upgrade:
            return ("the project was saved by Godot %s and this is %s, which rewrites files of the project when it opens it. Set GODOT_PATH to a "
                    "Godot %s, or commit first and add --upgrade" % (self.wanted, self._other(), self.wanted))
        if any(self.root.glob("*.csproj")) and ".mono." not in self.version():
            return "a C# project needs the .NET build of Godot; installed is the standard build (%s)" % self.version()
        return None

    def presets(self):
        """{name: platform}, in the order of the file."""
        try:
            text = (self.root / "export_presets.cfg").read_text(encoding="utf-8", errors="replace")
        except OSError:
            return {}
        found = {}
        for block in re.split(r"(?m)^\[preset\.\d+\]\s*$", text)[1:]:
            block = re.split(r"(?m)^\[", block, maxsplit=1)[0]
            name, platform = (re.search(r'(?m)^%s="([^"]+)"' % key, block) for key in ("name", "platform"))
            if name:
                found[name[1]] = platform[1] if platform else name[1]
        return found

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

    def _import(self, job):
        """(what the editor named while it imported, the result when it did not get through)."""
        code, text = job.run(self._base() + ["--import"])
        problems = godot_problems(text, self.said)
        if code is None:
            return problems, job.timed_out(problems)
        # A step it began and never finished: the editor died, whatever its exit code says.
        plain = COLOUR.sub("", text)
        died = set(re.findall(r"(?m)^\[ +\d+% \] (\w+) \|", plain)) - set(re.findall(r"(?m)^\[ DONE \] (\w+)", plain))
        if code or died:
            return problems, Result(FAULT if problems else NO_VERDICT, ["Godot's editor stopped with exit %s while it opened the project" % code],
                                    problems or last_lines(text))
        return problems, None

    def _open(self, job):
        """What a fresh checkout needs before anything in it runs: its C# built, its files imported. Returns as _import does."""
        solutions = sorted(self.root.glob("*.csproj"))
        if solutions:
            dotnet = which("dotnet")
            if not dotnet:
                return [], Result(NO_VERDICT, ["a C# project needs the .NET SDK (10 or newer for Godot 4.8)"])
            code, text = job.run([dotnet, "build", str(solutions[0]), "-nologo", "-v", "q"])
            if code != 0:
                return [], Result(FAULT if code else NO_VERDICT, ["C# does not build"], re.findall(r".*error [A-Z]+\d+.*", text))
        return self._import(job)

    def check(self, job):
        return self._load(job)[0]

    def _load(self, job):
        """(the result of `check`, did it get through the whole project)."""
        problems, stopped = self._open(job)
        if stopped:
            return stopped, False
        script = job.folder / "uabs-check.gd"
        if not job.args.dry_run:
            script.write_text(GODOT_CHECK, encoding="utf-8")
        code, text = job.run(self._base() + ["-s", str(script).replace("\\", "/")])
        problems += [line for line in godot_problems(text, self.said) if "uabs-check" not in line]
        if code is None:
            return job.timed_out(problems), False
        count = re.search(r"UABS-CHECKED (\d+)", text)
        bad = [line.partition("\t") for line in re.findall(r"UABS-BAD (\S.*)", text)]
        for path, _, why in bad:
            if not any(path.strip() in line for line in problems):
                problems.append("does not load: " + path.strip() + ("  (%s)" % why.strip() if why else ""))
        if not count:
            return Result(NO_VERDICT, ["the check script did not finish" + (" (the project hides its output: run/disable_stdout)" if self.quiet else "")], problems), False
        lines = ["%s scripts, scenes and resources loaded" % count.group(1), "not covered: shaders (they compile only with a window: use `shot`)"]
        if self.quiet:
            lines.append("not covered: errors of scripts while they start; the project hides them (run/disable_stderr)")
        lines += ["said by a script of the project, not counted: " + line for line in unique(self.said)[:3]]
        return Result(FAULT if problems or bad or code else PASS if int(count[1]) else NO_VERDICT, lines, problems), True

    def test(self, job):
        """The tests and the check: tests pass beside a scene, a script or a picture that does not load."""
        runner = self.runner()
        if not runner:
            return Result(NO_VERDICT, ["no tests: add GUT or gdUnit4, or a SceneTree script tests/run.gd that ends in quit(1) on failure"])
        name, args = runner
        if job.args.filter and name != "GUT":
            raise Stop(USAGE, "%s takes no --filter here; without it all tests run" % name)
        report = job.folder / "results.xml"
        if name == "GUT":
            args = [*args, "-gjunit_xml_file=" + str(report).replace("\\", "/")]
            if job.args.filter:
                args.append("-gunit_test_name=" + job.args.filter)
        if name == "gdUnit4":
            args = [*args, "-rd", str(job.folder / "report").replace("\\", "/")]
        checked, whole = self._load(job)
        if not whole and not job.args.dry_run:
            checked.lines.append("the tests did not run")
            return checked
        ran = self._run_tests(job, name, args, report)
        return Result(FAULT if checked.code == FAULT else ran.code, ran.lines + checked.lines, ran.problems + checked.problems)

    def _run_tests(self, job, name, args, report):
        # A script that stops on an error never reaches its quit().
        code, text = job.run(self._base() + args, None if name in ("GUT", "gdUnit4") else GODOT_BROKEN)
        problems = [line for line in godot_problems(text) if GODOT_BROKEN.search(line)]
        lost = re.findall(r'Identifier (?:not found: |")(\w+)', "\n".join(problems))
        early = ["%s: Godot compiles %s before the autoloads exist. In it, get a class that uses one with load() inside _initialize()"
                 % (word, name) for word in dict.fromkeys(lost) if name.endswith("run.gd") and word in self._autoloads()]
        if code is None:
            stopped = job.timed_out(problems)
            stopped.lines += early
            return stopped
        if name == "GUT":
            return junit_result(report, code, problems, name)
        if name == "gdUnit4":
            # 101 is its warning: tests passed and left nodes behind. Without any test it exits 0.
            reports = sorted((job.folder / "report").glob("**/results.xml"))
            result = junit_result(reports[-1] if reports else report, 0 if code == 101 else code, problems, name)
            if code == 101:
                result.lines.append("gdUnit4 warns: tests left nodes behind that nobody freed")
            return result
        lines = ["%s, exit %s" % (name, code), *early]
        if not code and not problems:
            lines.append("not covered: how many tests ran (a script only has an exit code)")
        return Result(FAULT if code or problems else PASS, lines, problems or (last_lines(text) if code else []))

    def _autoloads(self):
        text = (self.root / "project.godot").read_text(encoding="utf-8", errors="replace")
        section = re.search(r"(?ms)^\[autoload\]\s*$(.*?)(?=^\[|\Z)", text)
        return re.findall(r"(?m)^(\w+)=", section[1]) if section else []

    def build(self, job):
        presets = self.presets()
        preset = job.args.preset or next(iter(presets), None)
        if preset not in presets:
            raise Stop(USAGE, "export preset %s; this project has: %s" % ("missing" if not preset else '"%s" not found' % preset, ", ".join(presets) or "none"))
        checked = self.check(job)
        if checked.code != PASS and not job.args.dry_run:
            checked.lines.insert(0, "not exported: Godot would have packed the faults below and reported success")
            return checked
        ending = {"Windows Desktop": ".exe", "Linux": "", "macOS": ".zip", "Android": ".apk", "iOS": ".ipa"}.get(presets[preset], "")
        target = job.out / ("index.html" if presets[preset] == "Web" else self.name + ending)
        with set_aside(job, [target]):
            code, text = job.run(self._base() + ["--export-debug" if job.args.debug else "--export-release", preset, str(target)])
            made = target.is_file()
        problems = godot_problems(text)
        if code is None:
            return job.timed_out(problems)
        return Result(PASS if code == 0 and made and not problems else FAULT,
                      ["preset %s" % preset, "the shader baker does not run in a headless export"], problems,
                      [target] if made else [])

    def shot(self, job):
        problems, stopped = self._open(job)
        if stopped:
            return stopped
        code, text = job.run([self.exe, "--path", str(self.root), "--write-movie", str(job.folder / "frame.png"), "--fixed-fps", "30",
                              "--quit-after", str(job.args.frames), "--resolution", job.args.size,
                              *(["--scene", job.args.scene] if job.args.scene else [])])
        return frames_result(job, code, sorted(job.folder.glob("frame*.png")), problems + godot_problems(text))


@contextlib.contextmanager
def set_aside(job, paths):
    """The programs of an earlier build wait under another name, so what has theirs afterwards is new.
    One that was not made again gets its name back."""
    kept = []
    try:
        for path in () if job.args.dry_run else paths:
            old = path.with_name(path.name + ".uabs-old")
            try:
                if path.is_file():
                    os.replace(path, old)
            except OSError as exc:
                raise Stop(NO_VERDICT, "the earlier build in --out is in use: %s" % exc) from exc
            if old.is_file():
                kept.append((old, path))
        yield
    finally:
        for old, path in kept:
            with contextlib.suppress(OSError):
                old.unlink() if path.exists() else os.replace(old, path)


def png_size(path):
    head = path.read_bytes()[:24]
    return "%dx%d" % struct.unpack(">II", head[16:24]) if head[:8] == b"\x89PNG\r\n\x1a\n" and len(head) == 24 else "unreadable"


def frames_result(job, code, frames, problems):
    """Only the frames of this run are moved to the user's folder; nothing in it is cleared."""
    if job.args.dry_run:
        return None
    frames = [Path(shutil.move(str(path), str(job.out / path.name))) for path in frames]
    if code is None:
        return job.timed_out(problems)
    if not frames:
        return Result(FAULT, ["no frame was written (exit %s)" % code], problems)
    size, asked = png_size(frames[-1]), job.args.frames
    lines = ["%d frames, %s at 30 fps; look at the last one, not the first" % (len(frames), size)]
    if size != job.args.size:
        lines.append("asked for %s: the project's own window size decided" % job.args.size)
    short = len(frames) < asked - max(2, asked // 10)
    if short:
        lines.append("asked for %d frames: the game ended before that" % asked)
    return Result(FAULT if problems or code or size == "unreadable" else NO_VERDICT if short else PASS, lines, problems, [frames[-1]])


def junit_result(report, code, problems, name):
    try:
        root = ElementTree.parse(report).getroot()
    except (OSError, ElementTree.ParseError):
        return Result(FAULT if problems else NO_VERDICT, ["%s wrote no report (exit %s)" % (name, code)], problems)
    cases = list(root.iter("testcase"))
    failed = [case for case in cases if case.find("failure") is not None or case.find("error") is not None]
    skipped = [case for case in cases if case.find("skipped") is not None and case not in failed]
    if not cases:
        return Result(FAULT if problems else NO_VERDICT, ["%s ran no test" % name], problems)
    return Result(*counted(name + ": ", len(cases) - len(failed) - len(skipped), len(skipped), len(cases), failed or problems or code),
                  ["failed: %s" % ".".join(filter(None, (case.get("classname"), case.get("name")))) for case in failed] + problems)


def counted(name, passed, skipped, total, faults):
    """(verdict, lines) of a test run: a skipped test has not passed, and with none that passed there is no verdict."""
    line = "%s%d of %d tests passed" % (name, passed, total) + (", %d skipped" % skipped if skipped else "")
    return FAULT if faults else PASS if passed else NO_VERDICT, [line]


# ---------------------------------------------------------------- Unity

# What Unity 6000.7 says about a file it cannot import. It exits 0 all the same. These stand between "Importing" and
# "Imported" of that file; anywhere else the same words are a message of the project's own code.
UNITY_UNREAD = re.compile(r"Could not create asset from |Unable to parse file |Unknown error occurred while loading |FreeType error: |Couldn't (?:read|import) file |"
                          r"The font .* could not be imported|FREEIMAGE MSG : .*?(?:Premature end of |Warning: parsing error)|"
                          r"Errors during import of |Error while reading movie: |Asset import failed|: Syntax - Xml is not valid|(?:Assets|Packages)/.*?: error: ")
# These it says later, or before the imports begin.
UNITY_UNREAD_LATER = re.compile(r"JSON parse error: .*\((?:Assets|Packages)/|Unknown error occurred while loading '(?:Assets|Packages)/|"
                                r"Shader error in '|Compute shader .* was not imported")
UNITY_IMPORTING = re.compile(r"(?m)^Importing 'GUID: \w+ - Path: (.+?)' with importer")
UNITY_BLIND = ("not covered: broken or missing references inside scenes and prefabs, shader code outside surface shaders (Unity compiles it when it is "
               "drawn), a cut-off picture, sound or .obj model that Unity loads without a word, and files an earlier editor session failed to import")


def unity_path(root, name):
    """The file Unity calls Assets/... or Packages/<package>/...; a package from a registry lies in Library/PackageCache."""
    path = root / name
    package = re.match(r"Packages/([^/]+)/(.+)", name)
    if package and not path.exists():
        cached = sorted((root / "Library" / "PackageCache").glob(package[1] + "@*"))
        return cached[0] / package[2] if cached else path
    return path


def unity_shader_file(root, said, imported):
    """The files a shader error is about. Unity names the shader and not its file: the ones imported in this run are looked at
    first, then all of the project. [] when it is not one of the project's or of a package's."""
    shader = re.match(r"Shader error in '([^']*)'", said)
    compute = re.match(r"Compute shader (.+) was not imported", said)

    def fits(name):
        if compute:
            return name.endswith("/" + compute[1])
        try:
            text = unity_path(root, name).read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            return False
        if name.endswith(".shadergraph"):  # named after the file, below the path the graph holds
            path = re.search(r'"m_Path"\s*:\s*"([^"]*)"', text)
            return "/".join(filter(None, (path[1] if path else "Shader Graphs", Path(name).stem))) == shader[1]
        # With anything before the word Shader, such as the marks of an unfinished merge, Unity reads no name.
        text = re.sub(r"/\*.*?\*/|//[^\n]*", "", text, flags=re.S)
        own = re.match(r'\s*Shader\s*"([^"]*)"', text)
        return (own[1] if own else "") == shader[1]
    kinds = (".compute",) if compute else (".shader", ".shadergraph")

    def everywhere():
        for kind in kinds:
            for path in (path for part in ("Assets", "Packages") for path in (root / part).rglob("*" + kind)):
                yield path.relative_to(root).as_posix()
            cache = root / "Library" / "PackageCache"
            for path in cache.glob("*/**/*" + kind) if cache.is_dir() else ():
                package, _, rest = path.relative_to(cache).as_posix().partition("/")
                yield "Packages/%s/%s" % (package.partition("@")[0], rest)
    mine = [name for name in dict.fromkeys(imported) if name.endswith(kinds) and fits(name)]
    return mine or [name for name in everywhere() if (compute or shader[1]) and fits(name)][:1]


def unity_lines(text):
    """The log with every message on its own line. Unity's picture library ends none of its lines, so what the editor says
    next stands right behind it; what is wrong with the picture then goes behind the file's name."""
    def apart(match):
        why = "; ".join(part.strip() for part in match[1].split("FREEIMAGE MSG : ") if part.strip())
        return "%s (%s)" % (match[2], why) if match[2].startswith("Could not") else "FREEIMAGE MSG : %s\n%s" % (why, match[2])
    return re.sub(r"(?m)^(FREEIMAGE MSG : .*?)(Could not create asset from .*|Import(?:ed|ing) 'GUID: .*|Crash!!!.*)$", apart, text)


def unity_unread(text, root):
    """{what Unity said: the files it is about, the broken one first}."""
    home, now, found, lines = root.as_posix() + "/", None, {}, text.splitlines()
    imported = UNITY_IMPORTING.findall(text)
    older = not imported and "Start importing " in text  # an editor before 6000.6 marks its imports in another way

    def own_message(index):
        """Whether the lines after this one are the stack of a Debug.Log call."""
        for line in lines[index + 1:index + 40]:
            if re.match(r"UnityEngine\.(?:DebugLogHandler|Logger|Debug):", line):
                return True
            if not line.strip() or re.match(r"Import(?:ing|ed) '|\[|Asset Pipeline Refresh", line):
                return False
        return False
    for index, line in enumerate(lines):
        begun = UNITY_IMPORTING.match(line)
        if begun:
            now = begun[1]
            continue
        if line.startswith("Imported '"):
            now = None
            continue
        later = UNITY_UNREAD_LATER.match(line)
        if not later and not (UNITY_UNREAD.match(line) and (now or older)) or not now and own_message(index):
            continue
        line = line.strip().replace(home, "")
        named = re.findall(r"(?:Assets|Packages|ProjectSettings)/[^:'()]+\.\w+", line)
        if re.match("Shader error|Compute shader", line):
            files = unity_shader_file(root, line, imported)
            if not files and any(name.startswith("Packages/com.unity.") for name in named):
                continue
            if files and line.startswith("Shader error in ''"):
                line += "  " + files[0]
            files += [name for name in named if name not in files]
        else:
            files = list(dict.fromkeys(([now] if now else []) + named))
        if not files and older or files and files[0].startswith("Packages/com.unity."):
            continue
        found[line if named or not now else now + ("" if line.startswith(":") else ": ") + line] = files
    return found


# Why scripts do not compile when no line of them is wrong: the assemblies. Unity 6000.7 names them only in the editor's log.
UNITY_ASSEMBLIES = re.compile(r"(?mi)^(?:.*cyclic (?:dependencies|references) detected.*|.*multiple precompiled assemblies.*|"
                              r"[^\n\[].*\((?:Assets|Packages)/[^\n]*\.(?:asmdef|asmref|dll|rsp)\))\s*$")


# Why a build cannot be made on this PC, whatever the project holds: a tool, a module or a licence is missing, or the disk is full.
# The tool and what is wrong with it stand in one sentence: a path to a compiler, or another company's SDK, says nothing about this PC.
UNITY_TOOL = r"\b(?:(?:android|java|windows(?: \d+)?|macos|ios|tvos|visionos|gdk) sdk|ndk|jdk|java development kit|xcode|visual studio|licen[cs]e(?! key))\b"
UNITY_NOT_THE_PROJECT = re.compile(r"(?i)" + UNITY_TOOL + r"(?:[^:\\/\n]|: )*\b(?:not|no|missing|invalid|expired|required|requires|older|outdated|unable)\b|"
                                   r"\b(?:no|missing|unable to|could ?n[o']t|cannot|failed to|install(?:ed)?)\b(?:[^:\\/\n]|: )*" + UNITY_TOOL + r"|"
                                   r"\bnot installed\b|\bbuild (?:target|support|module)\b.*\bnot (?:supported|loaded|available)\b|"
                                   r"\bno space left\b|\bnot enough (?:disk )?space\b|\bdisk(?: is)? full\b")


class Unity:
    title = "Unity"

    def __init__(self, project):
        self.root, self.name = project, project.name
        text = (project / "ProjectSettings" / "ProjectVersion.txt").read_text(encoding="utf-8", errors="replace")
        found = re.search(r"m_EditorVersion:\s*(\S+)", text)
        self.wanted = found.group(1) if found else ""
        local = os.path.expandvars(r"%LOCALAPPDATA%\Unity\bin\unity.exe") if WINDOWS else ""
        self.exe = which("unity") or (local if os.path.isfile(local) else None)

    def _editors(self):
        """The installed editor versions, or None when the unity command did not say."""
        try:
            said = subprocess.run([self.exe, "editors", "-i", "--json"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60).stdout
            return [str(item["version"]) for item in json.loads(said)["data"]["items"] if item.get("installed")]
        except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
            return None

    def missing(self):
        if not self.exe:
            return "Unity's command line tool `unity` was not found; Unity's page: https://docs.unity.com/en-us/unity-cli"
        have = self._editors()
        if self.wanted and have is not None and self.wanted not in have:
            return "Unity %s, which this project was saved with, is not installed (installed: %s)" % (self.wanted, ", ".join(have) or "none")
        return None

    def version(self):
        return self.wanted

    def notes(self):
        return []

    def info(self):
        cli = subprocess.run([self.exe, "--version"], capture_output=True, text=True, timeout=60).stdout.strip()
        return {"unity command": cli, "live editor": "`unity command --query <word>` once `unity pipeline install --project-path <project>` added the package",
                "official guides": "`unity skill show --skill unity-cli` (also unity-pipeline, create-ui, light-scene ...)"}

    def _args(self, job):
        return ["--non-interactive", "--timeout", str(int(job.limit))]

    def _said(self, job, begin):
        """The editor's logs of this run: ours, the project's Logs folder and, for older editors, the one all projects share."""
        logs = [job.folder / "editor.log", *sorted((self.root / "Logs").glob("*.log"))]
        text = "\n".join(path.read_text(encoding="utf-8", errors="replace") for path in logs if path.is_file() and path.stat().st_mtime >= begin - 1)
        shared = Path(os.path.expandvars(r"%LOCALAPPDATA%\Unity\Editor\Editor.log"))
        if not text and shared.is_file() and shared.stat().st_mtime >= begin - 1:
            text = shared.read_text(encoding="utf-8", errors="replace")
            text = text if self.root.as_posix().lower() in text.replace("\\", "/").lower() else ""
        return unity_lines(text)

    def _unread(self, job, begin):
        """The files Unity could not import. It names each one once and is silent from then on, so what it named is kept
        beside its own import results until the file or its settings change."""
        if job.args.dry_run:
            return []
        memory = self.root / "Library" / "uabs-unread.json"

        def stamps(files):
            paths = [unity_path(self.root, name + end) for name in files for end in ("", ".meta")]
            return [[path.stat().st_size, path.stat().st_mtime_ns] if path.is_file() else None for path in paths]
        try:
            before = {line: [[str(name) for name in files], seen] for line, (files, seen) in json.loads(memory.read_text(encoding="utf-8")).items()}
        except (OSError, ValueError, TypeError, AttributeError):
            before = {}
        text = self._said(job, begin)
        now = {line: [files, stamps(files)] for line, files in unity_unread(text, self.root).items()}
        again = set(UNITY_IMPORTING.findall(text))
        kept = {line: row for line, row in before.items() if row[1] == stamps(row[0]) and any(row[1]) and not again & set(row[0])}
        kept.update(now)
        if kept != before and memory.parent.is_dir():
            memory.write_text(json.dumps(kept, indent=1), encoding="utf-8")
        return list(kept)

    def _outcome(self, job, begin, code, text):
        """A compile error or a refused build is the project's fault; an editor that never got that far gives no verdict."""
        # The command repeats little of it; the reasons stand in the editor's log.
        unread, said = self._unread(job, begin), "" if job.args.dry_run else self._said(job, begin)
        stopped = "Scripts have compiler errors" in text + said
        errors = unique(re.findall(r"\S.*?\berror CS\d+:.*", said or text) or re.findall(r"\S.*?\berror CS\d+:.*", text))
        if stopped and not errors:
            errors = (unique(re.findall(r"(?m)^\s*(CS\d+ \S.*)$", text))
                      or [line for line in unique(match.strip() for match in UNITY_ASSEMBLIES.findall(said)) if line not in unread])
        if errors or any(".asmdef" in line or ".asmref" in line for line in unread):
            return Result(FAULT, ["scripts do not compile"], errors + unread)
        if "Build Finished, Result: Failure" in said:
            why = unique(re.findall(r"(?m)^(?:DisplayProgressNotification: Build Failed\s*\n|Error building Player: |.*BuildFailedException: )(\S[^\n]*)", said))
            lines = ["Unity did not build the game"]
            if any(line.startswith("'' is an incorrect path for a scene") for line in why):
                lines.append("no scene is in the build: add one in File > Build Profiles (Scene List)")
            if not why:  # it gives the reason in other words; those lines are shown, and the reader has to judge
                lines.append("what stopped it stands in the log below, before \"Build Finished\"")
                why = [line.strip() for line in said.partition("Build Finished, Result: Failure")[0].splitlines()
                       if re.search(r"(?i)\b(?:error|exception|failed|not found|missing|unable to|could not)\b", line)][-6:]
                return Result(FAULT if unread else NO_VERDICT, lines, unique(why) + unread)
            here = unread or not any(UNITY_NOT_THE_PROJECT.search(line) for line in why)
            return Result(FAULT if here else NO_VERDICT, lines, why + unread)
        if stopped:  # it also says so when its compiler or Burst fell over
            return Result(NO_VERDICT, ["Unity says that scripts have compiler errors and names none: run it again. If it stays, the reason stands in its log "
                                       "above \"Scripts have compiler errors\""], unread)
        if code is None:
            return Result(NO_VERDICT, ["stopped at the time limit; a first import is slow, raise --timeout"])
        tail = [line for line in text.splitlines() if re.search(r"(?i)^\s*(error|\[crash\])|licen[cs]e.*(not|no |expired|invalid)|already open|another unity", line)]
        lines = ["Unity stopped with exit %s before it could tell" % code]
        # The import that was under way when it crashed: begun and not ended.
        last = re.findall(r"(?m)^Import(?:ing|ed) 'GUID: \w+(?: - Path: (.+?)' with importer)?", said.partition("\nCrash!!!")[0])
        if "\nCrash!!!" in said and last and last[-1]:
            lines.append("it crashed while it imported %s: save that file again from the program that made it, or take it out, and run this again" % last[-1])
        return Result(NO_VERDICT, lines, tail[-6:])

    def check(self, job):
        begin = time.time()
        code, text = job.run([self.exe, "run", str(self.root), "--no-tail", "--log-file", str(job.folder / "editor.log"), *self._args(job)])
        if code != 0:
            return self._outcome(job, begin, code, text)
        unread = self._unread(job, begin)
        return Result(FAULT if unread else PASS, ["all scripts compile" + ("" if unread else "; Unity named no file it could not import"), UNITY_BLIND], unread)

    def test(self, job):
        report = job.folder / "results.xml"
        modes = [job.args.mode] if job.args.mode else ["EditMode", "PlayMode"]
        lines, problems, ran, good, begin = [], [], 0, 0, time.time()
        for mode in modes:
            report.unlink(missing_ok=True)
            argv = [self.exe, "test", str(self.root), "--mode", mode, "-o", str(report), *self._args(job)]
            code, text = job.run(argv + (["--filter", job.args.filter] if job.args.filter else []))
            try:
                root = ElementTree.parse(report).getroot()
            except (OSError, ElementTree.ParseError):
                if job.args.dry_run:
                    continue
                early = self._outcome(job, begin, code, text)
                return Result(FAULT if problems else early.code, lines + ["%s: %s" % (mode, line) for line in early.lines], problems + early.problems)
            total, passed, skipped, unsure = (int(root.get(key) or 0) for key in ("total", "passed", "skipped", "inconclusive"))
            ran, good = ran + total, good + passed
            lines += counted(mode + ": ", passed, skipped + unsure, total, False)[1]
            for case in root.iter("test-case"):
                if case.get("result") == "Failed":
                    message = (case.findtext("failure/message") or "").strip().splitlines()
                    problems.append("failed: %s%s" % (case.get("fullname"), "  " + message[0].strip() if message else ""))
            if code != 0 and not problems:
                problems.append("%s ended with exit %s" % (mode, code))
        problems += self._unread(job, begin)
        return Result(FAULT if problems else PASS if good else NO_VERDICT, lines + ([UNITY_BLIND] if ran else ["the project has no tests"]), problems)

    def build(self, job):
        target = job.args.target or ("StandaloneWindows64" if WINDOWS else "StandaloneOSX" if sys.platform == "darwin" else "StandaloneLinux64")
        ending = {"StandaloneWindows64": ".exe", "StandaloneOSX": ".app", "Android": ".apk"}.get(target, "")
        what = ["--profile", job.args.preset] if job.args.preset else ["--target", target]
        output = job.out / (self.name + ending)
        begin = time.time()
        with set_aside(job, [output]):
            code, text = job.run([self.exe, "build", str(self.root), *what, "-o", str(output), "--no-tail", *self._args(job)])
            # Some targets make a folder; that one is new when a file in it is.
            made = output.is_file() or any(path.stat().st_mtime >= begin - 2 for path in output.rglob("*") if path.is_file())
        if code != 0:
            return self._outcome(job, begin, code, text)
        unread = self._unread(job, begin)
        if made:
            return Result(FAULT if unread else PASS, [" ".join(what), "the game was built without what these files hold" if unread else UNITY_BLIND], unread, [output])
        return Result(FAULT, ["Unity reported success and wrote no game to %s" % output], unread)

    def shot(self, job):
        raise Stop(USAGE, "Unity has no unattended capture without its Pipeline package. Once: unity pipeline install --project-path \"%s\". "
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
        if not (Path(named) / "Engine" / "Build" / "Build.version").is_file():
            raise Stop(MISSING, "UABS_UNREAL_ROOT names no engine folder (it holds a folder `Engine`): %s" % named)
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


# What stops a C++ build before it reads the project's code: the PC, not the project.
UNREAL_NOT_THE_CODE = re.compile(r"(?i)Live Coding is active|conflicting instance|(?:visual studio|visual c\+\+|compiler|toolchain|windows sdk|dotnet sdk)"
                                 r"[^\n]*(?:not found|not installed|must be installed|missing)|unable to find (?:an install|a valid|valid)[^\n]*|no space left|not enough space")


def unreal_map(name):
    """The engine's own name of a map. Git Bash turns /Game/X into C:/Program Files/Git/Game/X, and people pass the .umap file."""
    name = name.replace("\\", "/")
    inside = re.search(r"/Content/(.+)\.umap$", name, re.I)
    if inside:
        return "/Game/" + inside[1]
    drive = re.match(r"(?:[A-Za-z]:/(?:.*?/)?)?(Game/.+)$", name)
    return "/" + drive[1] if drive else name


UNREAL_TEST = r"Test Completed\. Result=\{(\w+)\} Name=\{[^}]*\} Path=\{([^}]*)\}"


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
        self.targets = sorted((self.root / "Source").glob("*.Target.cs"))
        self.has_code = bool(self.targets)

    def missing(self):
        if self.engine:
            return None
        return "Unreal %s was not found (installed: %s); set UABS_UNREAL_ROOT for an engine the launcher does not list" % (
            self.wanted or "version of this project", ", ".join(sorted(self.roots)) or "none")

    def version(self):
        data = json.loads((self.engine / "Engine" / "Build" / "Build.version").read_text(encoding="utf-8-sig"))
        return "%s.%s.%s" % (data["MajorVersion"], data["MinorVersion"], data["PatchVersion"])

    def notes(self):
        plugins = {item.get("Name"): item.get("Enabled") for item in self.data.get("Plugins") or []}
        off = {name for name, enabled in plugins.items() if enabled is False}
        game = self.root / "Config" / "DefaultGame.ini"
        raw = game.read_bytes() if game.is_file() else b""
        text = raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", errors="replace")
        sections = re.findall(r"(?ims)^\[/Script/ToolsetRegistry\.ToolsetRegistrySettings\]\s*$(.*?)(?=^\[|\Z)", text)
        blocked = any(re.search(r"^\s*[+.]?BlockedNames\s*=\s*\"?ShellToolset", section, re.M | re.I) for section in sections)
        served = not off & {"ModelContextProtocol", "ToolsetRegistry"} and ("AllToolsets" not in off or plugins.get("ShellToolset"))
        if (self.engine / "Engine/Plugins/Experimental/Toolsets/ShellToolset").is_dir() and served and not blocked:
            return ["the open editor's MCP server (127.0.0.1:8000, no password) offers a tool that runs PowerShell; to take it away, put "
                    "+BlockedNames=ShellToolset under [/Script/ToolsetRegistry.ToolsetRegistrySettings] in Config/DefaultGame.ini"]
        return []

    def info(self):
        return {"C++ code": "yes" if self.has_code else "no", "tests": "Automation tests that start with `Project.` (--filter takes another start)",
                "engine folder": str(self.engine)}

    def _tool(self, *parts):
        path = self.engine.joinpath("Engine", *parts)
        if not path.is_file():
            raise Stop(MISSING, "%s is not in this engine install" % "/".join(parts))
        return str(path)

    def _editor(self):
        return [self._tool("Binaries", "Win64", "UnrealEditor-Cmd.exe") if WINDOWS else self._tool("Binaries", "Linux", "UnrealEditor-Cmd"), str(self.file)]

    def _editor_target(self):
        """The name in Source/<name>.Target.cs. It stays the same when the project file is renamed."""
        names = [path.name[:-len(".Target.cs")] for path in self.targets
                 if re.search(r"TargetType\.Editor\b", path.read_text(encoding="utf-8-sig", errors="replace"))]
        usual = self.name + "Editor"
        return usual if usual in names or not names else names[0]

    def _compile(self, job):
        if not self.has_code:
            return None
        script = self._tool("Build", "BatchFiles", "Build.bat") if WINDOWS else self._tool("Build", "BatchFiles", "Linux", "Build.sh")
        code, text = job.run([script, self._editor_target(), "Win64" if WINDOWS else "Linux", "Development", "-Project=%s" % self.file, "-WaitMutex"])
        if code == 0:
            return None
        problems = unreal_problems(text)
        if code is None:
            return job.timed_out(problems)
        other = UNREAL_NOT_THE_CODE.search(text)
        if other and not re.search(r"\berror (C|LNK)\d+|: error: ", text):
            why = "the project is open in the editor (Live Coding)" if "live coding" in other[0].lower() else "Unreal could not start the C++ build on this PC"
            return Result(NO_VERDICT, [why], problems or last_lines(text))
        return Result(FAULT, ["the C++ code does not build"], problems or last_lines(text))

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
            return job.timed_out(unreal_problems(text)[-8:])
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
        # A bare name matches anywhere, and dozens of the engine's own tests have "Project" somewhere in theirs. ^ is "starts with".
        wanted = "+".join(part if part.startswith(("^", "StartsWith:", "Group:")) else "^" + part
                          for part in (job.args.filter or "Project.").split("+"))
        code, text = job.run([*self._editor(), "-ExecCmds=Automation RunTests %s;Quit" % wanted, "-ReportExportPath=%s" % (job.folder / "report"),
                              "-unattended", "-nullrhi", "-nosplash", "-stdout", "-FullStdOutLogOutput"])
        failed = [path for result, path in re.findall(UNREAL_TEST, text) if result not in ("Success", "Skipped")]
        if code is None:
            stopped = job.timed_out(["failed: " + path for path in failed])
            stopped.code = FAULT if failed else NO_VERDICT
            return stopped
        if "No automation tests matched" in text:
            return Result(NO_VERDICT, ["no automation test matches `%s`" % wanted])
        results = re.findall(UNREAL_TEST, text)
        if not results:
            return Result(NO_VERDICT, ["the editor stopped with exit %s and ran no test" % code], unreal_problems(text)[-8:])
        skipped = sum(result == "Skipped" for result, _ in results)
        verdict, lines = counted("", len(results) - len(failed) - skipped, skipped, len(results), failed or code)
        lines.append("not covered: tests that need a picture (this run has no graphics), Blueprints no test touches (use `check`)")
        if verdict == PASS and {path for result, path in results if result == "Success"} == {"Project.Maps.PIE"}:
            return Result(NO_VERDICT, ["the project has no tests of its own that start with `Project.` (--filter takes another start)",
                                       "the engine's own check passed: the project's maps open and play"])
        return Result(verdict, lines,
                      ["failed: " + path for path in failed] + ([line for line in unreal_problems(text) if "Automation" in line] if failed else []))

    def build(self, job):
        script = self._tool("Build", "BatchFiles", "RunUAT.bat" if WINDOWS else "RunUAT.sh")
        argv = [script, "BuildCookRun", "-project=%s" % self.file, "-platform=%s" % (job.args.target or ("Win64" if WINDOWS else "Linux")),
                "-clientconfig=%s" % ("Development" if job.args.debug else "Shipping"), "-cook", "-stage", "-pak", "-archive",
                "-archivedirectory=%s" % job.out, "-unattended", "-utf8output", "-nop4"]
        lines = ["%s build" % ("Development" if job.args.debug else "Shipping")]

        def games():
            return sorted(path for path in job.out.glob("*/*") if path.suffix.lower() in (".exe", ".sh", ".apk"))
        left = [path.with_suffix("") for path in job.out.glob("*/*.uabs-old")]      # by a run that was ended from outside
        with set_aside(job, dict.fromkeys(games() + left)):
            code, text = job.run(argv + (["-build"] if self.has_code else []))
            # A project without code still needs a compiled target when its plugins differ from the engine's defaults. The
            # engine gives the reason once; later runs only miss a file. The target it wrote for itself is there each time.
            if code and not self.has_code and any((self.root / "Intermediate" / "Source").glob("*.Target.cs")):
                reason = re.search(r"is being treated as a code-based project .* because: (.+?)\.? Creating", text)
                lines.append("no code of its own, but it needs a C++ compiler: %s" % (reason[1] if reason else "its plugins differ from the engine's defaults"))
                code, text = job.run(argv + ["-build"])
            made = games()
        if code is None:
            return job.timed_out(unreal_problems(text)[-8:])
        return Result(PASS if code == 0 and made else FAULT, lines,
                      unreal_problems(text) if code or not made else [], made)

    def shot(self, job):
        failed = self._compile(job)
        if failed:
            return failed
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
        name = re.sub(r"[^\w.-]+", "-", "%s-%s-%d" % (engine.name, args.command, os.getpid()))
        self.folder = Path(tempfile.gettempdir()) / "uabs-engine" / name
        self.log = self.folder / "run.log"
        self.out, self.cut = None, False
        if args.command in ("build", "shot"):
            if not args.out:
                raise Stop(USAGE, "--out FOLDER is needed: where the %s go%s" % (("game", "es") if args.command == "build" else ("frames", "")))
            self.out = Path(args.out).resolve()
            if self.out == engine.root or (isinstance(engine, Godot) and engine.root in self.out.parents):
                raise Stop(USAGE, "--out must be outside the project folder, or the engine imports its own output")
            if not args.dry_run:
                try:
                    self.out.mkdir(parents=True, exist_ok=True)
                except OSError as exc:
                    raise Stop(USAGE, "--out is not a folder that can be made: %s" % exc) from exc

    def begin(self):
        """This run's own work folder, once the PC is ours. The ones of last week go."""
        self.folder.mkdir(parents=True, exist_ok=True)
        for old in self.folder.parent.iterdir():
            with contextlib.suppress(OSError):
                if old.stat().st_mtime < time.time() - 7 * 86400:
                    shutil.rmtree(old, ignore_errors=True)

    def run(self, argv, error=None):
        argv = [str(part) for part in argv]
        if self.args.dry_run:
            line = command_line(argv)
            print("  " + (line if isinstance(line, str) else subprocess.list2cmdline(line)))
            return 0, ""
        begin = time.monotonic()
        code, text = run(argv, self.log, self.limit, error=error)
        self.cut = code is None and time.monotonic() - begin < self.limit
        return code, text

    def timed_out(self, problems=()):
        """What the engine had already named still counts."""
        why = "stopped: after a script error the run never came to its end" if self.cut else (
            "stopped at the time limit of %d s; raise it with --timeout" % self.limit)
        return Result(FAULT if any(GODOT_BROKEN.search(line) for line in problems) else NO_VERDICT, [why], problems)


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
    ap.add_argument("--filter", help="test: only tests whose name matches (Unreal: starts with this)")
    ap.add_argument("--mode", choices=("EditMode", "PlayMode"), help="test, Unity: one mode only (default: both)")
    ap.add_argument("--preset", help="build: Godot export preset or Unity build profile (default: the first preset)")
    ap.add_argument("--target", help="build: Unity target or Unreal platform (default: this system)")
    ap.add_argument("--debug", action="store_true", help="build: a debug (Godot) or Development (Unreal) build")
    ap.add_argument("--scene", help="shot: scene (Godot) or map such as /Game/Maps/Main (Unreal); default: the start scene")
    ap.add_argument("--frames", type=int, default=90, help="shot: frames to render at 30 fps (default 90)")
    ap.add_argument("--size", default="1280x720", help="shot: WIDTHxHEIGHT")
    ap.add_argument("--upgrade", action="store_true", help="Godot: open a project of another version, which changes its files")
    ap.add_argument("--timeout", type=int, help="seconds per engine start (default: %s)" % ", ".join("%s %d" % pair for pair in LIMITS.items()))
    ap.add_argument("--cores", type=int, help="use only this many processor threads")
    ap.add_argument("--wait", type=int, default=1800, help="seconds to wait while another engine run holds the PC")
    ap.add_argument("--dry-run", action="store_true", help="print the engine commands, run nothing")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    if not re.fullmatch(r"[1-9]\d*x[1-9]\d*", args.size) or min(args.frames, args.cores or 1, args.timeout or 1) < 1 or 0 in (args.cores, args.timeout):
        ap.error("--size is WIDTHxHEIGHT; --frames, --cores and --timeout are at least 1")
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
    if not WINDOWS:     # ended from outside: the way out stops the engine and frees the lock
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    holder = None
    try:
        kind, project = project_of(args.project)
        engine = ENGINES[kind](project)
        reason = engine.missing()
        if reason:
            raise Stop(MISSING, reason)
        if args.command == "info":
            facts = {"engine": engine.title, "version": engine.version(), "project": str(project), "project wants": engine.wanted or "any",
                     **engine.info(), "notes": engine.notes()}
            if args.json:
                print(json.dumps(facts, indent=1))
            else:
                for key, value in facts.items():
                    for item in value if isinstance(value, list) else [value]:
                        print("%-15s %s" % (key, item))
            return PASS
        unfit = engine.unfit(args) if kind == "godot" else None
        if unfit:
            raise Stop(MISSING, unfit)
        job = Job(engine, args)
        if args.dry_run:
            getattr(engine, args.command)(job)
            return PASS
        if args.cores:
            limit_cores(args.cores)
        holder = hold_lock("%s %s" % (args.command, engine.name), job.limit * 5 + 60, args.wait)
        job.begin()
        begin = time.time()
        result = getattr(engine, args.command)(job)
        if args.command == "check":
            result.lines += engine.notes()
        show(args, engine, result, time.time() - begin, job.log)
        return result.code
    except Stop as exc:
        print(str(exc), file=sys.stderr)
        return exc.code
    except Exception as exc:  # exit 1 says the project has a fault, and this is not one
        where = traceback.extract_tb(exc.__traceback__)[-1]
        print("NO VERDICT  the tool failed, not the project: %s: %s (%s:%d)" % (type(exc).__name__, exc, Path(where.filename).name, where.lineno), file=sys.stderr)
        return NO_VERDICT
    finally:
        if holder:
            machine_lock.release("game-engine", holder)


if __name__ == "__main__":
    raise SystemExit(main())
