"""Make installed apps and owner forges answer by name in every shell.

An agent types `blender`, `ffmpeg` or `assetforge` and expects a program. Three
things break that on a real PC and each one sends the agent off to download a
second copy of something already installed:

  * the app is installed but its folder was never added to PATH (Steam,
    portable and per-user installs do not add it);
  * a wrapper with the same name sits earlier on PATH and starts something else
    (a Hermes profile named `blender` creates `blender.bat`);
  * an owner forge is a checkout with a launcher inside it, so no name reaches it.

This tool finds the real program, reports what typing its name would start, and
with --fix makes the name work: it appends the app's folder to the user PATH,
renames a profile wrapper that shadows a real program to `hermes-<name>`, and
writes launchers for the forges the companion registry finds. Every PATH change
is backed up first and nothing is downloaded or installed.

    python TOOLS/app_paths.py                 report
    python TOOLS/app_paths.py --json          report as JSON (the machine map reads this)
    python TOOLS/app_paths.py --check         exit 1 when --fix would change something
    python TOOLS/app_paths.py --fix           apply
    python TOOLS/app_paths.py --fix --prune-dead    also drop user PATH folders that are gone
    python TOOLS/app_paths.py --fix --owner <id>    only that owner's commands (a forge installer)
"""
import argparse
import fnmatch
import glob
import importlib.util
import io
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import uuid
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import companion_registry  # noqa: E402
import owner_skills  # noqa: E402
import uabs_launch  # noqa: E402

IS_WIN = os.name == "nt"
PATHEXT = (".com", ".exe", ".bat", ".cmd")

VC_TOOLS = "Microsoft.VisualStudio.Component.VC.Tools.x86.x64"

# Programs an agent starts by name. `exe` may be a pattern when the vendor puts
# a version in the file name; such an app gets a launcher instead of a PATH
# entry. `record_only` apps are listed in the machine map but not put on PATH;
# `launcher` apps get a launcher even though the file has the command's name, because
# their folder holds much that must not land on PATH. `vswhere` is (component, file).
APPS = (
    {"id": "blender", "command": "blender", "exe": ("blender.exe",), "env": "BLENDER_EXE",
     "uninstall": r"^blender\b",
     "globs": (r"%ProgramFiles%\Blender Foundation\*\blender.exe",
               r"%LOCALAPPDATA%\Programs\Blender Foundation\*\blender.exe"),
     "steam": ("Blender",), "portable": ("blender*/blender.exe", "*/blender*/blender.exe", "*/*/blender*/blender.exe"),
     "version": ("--version",), "addons": "blender"},
    {"id": "ffmpeg", "command": "ffmpeg", "exe": ("ffmpeg.exe",),
     "globs": (r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg*\*\bin\ffmpeg.exe",
               r"%LOCALAPPDATA%\Microsoft\WinGet\Links\ffmpeg.exe",
               r"%ProgramFiles%\ffmpeg\bin\ffmpeg.exe", r"%SystemDrive%\ffmpeg\bin\ffmpeg.exe",
               r"%USERPROFILE%\scoop\shims\ffmpeg.exe"),
     "portable": ("ffmpeg*/bin/ffmpeg.exe", "*/ffmpeg*/bin/ffmpeg.exe"), "version": ("-version",)},
    {"id": "godot", "command": "godot", "exe": ("Godot*_console.exe", "Godot*.exe", "godot.windows.*.exe"),
     "globs": (r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\GodotEngine.GodotEngine*\Godot*.exe",
               r"%LOCALAPPDATA%\Programs\Godot\Godot*.exe", r"%ProgramFiles%\Godot\Godot*.exe"),
     "steam": ("Godot Engine",), "portable": ("godot*/Godot*.exe", "*/godot*/Godot*.exe"),
     "env": "GODOT_PATH", "version": ("--version",)},
    {"id": "gimp", "command": "gimp-console", "exe": ("gimp-console-*.exe", "gimp-console.exe"),
     "uninstall": r"^gimp\b", "subdir": "bin",
     "globs": (r"%ProgramFiles%\GIMP *\bin\gimp-console-*.exe",
               r"%LOCALAPPDATA%\Programs\GIMP *\bin\gimp-console-*.exe"),
     "version": ("--version",)},
    {"id": "krita", "command": "krita", "exe": ("krita.exe",), "uninstall": r"^krita\b", "subdir": "bin",
     "globs": (r"%ProgramFiles%\Krita (x64)\bin\krita.exe",), "version": ()},
    {"id": "inkscape", "command": "inkscape", "exe": ("inkscape.exe",), "uninstall": r"^inkscape\b", "subdir": "bin",
     "globs": (r"%ProgramFiles%\Inkscape\bin\inkscape.exe",), "version": ("--version",)},
    {"id": "imagemagick", "command": "magick", "exe": ("magick.exe",), "uninstall": r"^imagemagick\b",
     "globs": (r"%ProgramFiles%\ImageMagick-*\magick.exe",), "version": ("-version",)},
    {"id": "7zip", "command": "7z", "exe": ("7z.exe",), "uninstall": r"^7-zip\b",
     "globs": (r"%ProgramFiles%\7-Zip\7z.exe",), "version": ()},
    {"id": "unity-cli", "command": "unity", "exe": ("unity.exe",),
     "globs": (r"%LOCALAPPDATA%\Unity\bin\unity.exe",), "version": ("--version",)},
    # Several engines live side by side: the name starts the newest one, `others` lists the rest.
    {"id": "unreal", "command": "UnrealEditor-Cmd", "exe": ("UnrealEditor-Cmd.exe",), "launcher": True,
     "epic": "Engine/Binaries/Win64"},
    {"id": "codebase-memory-mcp", "command": "codebase-memory-mcp", "exe": ("codebase-memory-mcp.exe",),
     "env": "CODEBASE_MEMORY_MCP", "env_readonly": True,
     "globs": (r"%LOCALAPPDATA%\Programs\codebase-memory-mcp\codebase-memory-mcp.exe",),
     "version": ("--version",)},
    {"id": "msbuild", "command": "msbuild", "exe": ("MSBuild.exe",), "launcher": True, "slash_options": True,
     "vswhere": ("Microsoft.Component.MSBuild", r"MSBuild\**\Bin\MSBuild.exe"),
     "version": ("-version", "-nologo")},
    # `vsdev cl /nologo x.c` runs a command inside the Visual Studio developer environment.
    {"id": "vsdev", "command": "vsdev", "exe": ("VsDevCmd.bat",), "kind": "vsdev", "skip_path": True, "slash_options": True,
     "vswhere": (VC_TOOLS, r"Common7\Tools\VsDevCmd.bat"), "version": ()},
    # Plain `bash` in cmd and PowerShell is Windows' own WSL starter, first on PATH.
    {"id": "gitbash", "command": "gitbash", "exe": ("bash.exe",), "skip_path": True,
     "globs": (r"%ProgramFiles%\Git\bin\bash.exe", r"%LOCALAPPDATA%\Programs\Git\bin\bash.exe"),
     "version": ("--version",)},
    {"id": "gcc", "command": "gcc", "exe": ("gcc.exe",),
     "globs": (r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\BrechtSanders.WinLibs*\*\mingw64\bin\gcc.exe",),
     "version": ("--version",)},
    {"id": "cl", "command": "cl", "exe": ("cl.exe",), "record_only": True, "skip_path": True,
     "note": "needs INCLUDE and LIB: run it as `vsdev cl ...`",
     "vswhere": (VC_TOOLS, r"VC\Tools\MSVC\**\bin\Hostx64\x64\cl.exe"),
     "globs": (r"%ProgramFiles%\Microsoft Visual Studio\*\*\VC\Tools\MSVC\*\bin\Hostx64\x64\cl.exe",
               r"%ProgramFiles(x86)%\Microsoft Visual Studio\*\*\VC\Tools\MSVC\*\bin\Hostx64\x64\cl.exe"),
     "version": ()},
    {"id": "go", "command": "go", "exe": ("go.exe",),
     "globs": (r"%LOCALAPPDATA%\Ultimate-AI-Starter-Bundle\toolchains\go*\go\bin\go.exe",
               r"%ProgramFiles%\Go\bin\go.exe"),
     "version": ("version",)},
    {"id": "rustc", "command": "rustc", "exe": ("rustc.exe",),
     "globs": (r"%USERPROFILE%\.cargo\bin\rustc.exe",),
     "version": ("--version",)},
    {"id": "zig", "command": "zig", "exe": ("zig.exe",),
     "globs": (r"%LOCALAPPDATA%\Ultimate-AI-Starter-Bundle\toolchains\zig-*\zig.exe",),
     "version": ("version",)},
    # WolvenKit's CLI ships inside the Reverse THIS kit, whose bin folder is not on PATH.
    # Cyberpunk Forge finds it through WOLVENKIT_CLI. `owner` is (companion id, folder in
    # that owner); the root comes from the owner's own pointer, never a guessed drive.
    {"id": "wolvenkit-cli", "command": "wolvenkit-cli", "exe": ("WolvenKit.CLI.exe",), "env": "WOLVENKIT_CLI",
     "owner": ("reverse-this", "sandbox/tools/wolvenkit-cli"), "version": ("--version",)},
)

# Folders a tool creates the first time it installs something. Missing today is
# not dead, so --prune-dead keeps them.
LAZY_PATH = re.compile(r"(?i)[\\/](\.dotnet[\\/]tools|go[\\/]bin|\.cargo[\\/]bin|npm|\.local[\\/]bin|"
                       r"scoop[\\/]shims|\.bun[\\/]bin|\.deno[\\/]bin|pnpm|WindowsApps)[\\/]?$")
HERMES_WRAPPER = re.compile(r"(?im)^\s*@?\s*hermes(?:\.exe)?\s+-p\s+(\S+)\s+%\*\s*$")


_STATE_CHECKED = False


def state_root():
    global _STATE_CHECKED
    base = os.environ.get("LOCALAPPDATA") if IS_WIN else os.path.join(os.path.expanduser("~"), ".local", "share")
    root = os.path.join(base or os.path.expanduser("~"), "Ultimate-AI-Starter-Bundle")
    if IS_WIN and not _STATE_CHECKED:
        _STATE_CHECKED = True
        # Launchers written from a packaged app's shell would otherwise land in its MSIX
        # redirect, where no other terminal finds them (see msix_redirect.py).
        try:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import msix_redirect
            if msix_redirect.is_virtualized() and msix_redirect.ensure_real_dir(root) == "shadowed":
                print("warning: %s is shadowed by an MSIX redirect copy; run --fix from a Start-menu "
                      "terminal or fold it back with TOOLS/msix_redirect.py" % root, file=sys.stderr)
        except Exception:
            pass
    return root


def expand(value):
    return os.path.expanduser(os.path.expandvars(value)) if value else ""


def same(a, b):
    return os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


def split_path(value, sep=";"):
    return [part.strip() for part in (value or "").split(sep) if part.strip()]


# --------------------------------------------------------------- PATH stores ---
class RegistryStore:
    """The PATH new processes get on Windows: machine value, then user value."""
    sep = ";"
    writable = True

    def __init__(self):
        import winreg
        self.reg = winreg
        self.user, self.user_type = self._read(winreg.HKEY_CURRENT_USER, "Environment", "Path")
        self.machine, _ = self._read(winreg.HKEY_LOCAL_MACHINE,
                                     r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment", "Path")

    def _read(self, hive, sub, name):
        try:
            with self.reg.OpenKey(hive, sub) as key:
                value, kind = self.reg.QueryValueEx(key, name)
                return str(value), kind
        except OSError:
            return "", self.reg.REG_EXPAND_SZ

    def env(self, name):
        value, _ = self._read(self.reg.HKEY_CURRENT_USER, "Environment", name)
        return value or os.environ.get(name, "")

    def _write(self, name, value, kind):
        with self.reg.OpenKey(self.reg.HKEY_CURRENT_USER, "Environment", 0, self.reg.KEY_SET_VALUE) as key:
            self.reg.SetValueEx(key, name, 0, kind, value)
        self._announce()

    @staticmethod
    def _announce():
        # Tell running shells and Explorer that the environment changed.
        try:
            import ctypes
            result = ctypes.c_ulong()
            ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x1A, 0, "Environment", 0x2, 5000, ctypes.byref(result))
        except Exception:  # noqa: BLE001 - a missed broadcast only delays pickup until the next sign-in
            pass

    def save_path(self, value):
        # The existing value type is kept: REG_EXPAND_SZ entries hold %VARIABLES%.
        self._write("Path", value, self.user_type)
        # Re-read from the registry so the caller's read-back check is real.
        self.user, _ = self._read(self.reg.HKEY_CURRENT_USER, "Environment", "Path")

    def set_env(self, name, value):
        self._write(name, value, self.reg.REG_SZ)

    def variables(self):
        """The user's own variables."""
        found = {}
        with self.reg.OpenKey(self.reg.HKEY_CURRENT_USER, "Environment") as key:
            for index in range(self.reg.QueryInfoKey(key)[1]):
                name, value, _ = self.reg.EnumValue(key, index)
                found[name] = str(value)
        return found


class FileStore:
    """A JSON stand-in for the registry, so tests never touch the real PATH."""
    sep = ";"
    writable = True

    def __init__(self, path):
        self.path = path
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        self.user, self.machine = data.get("user", ""), data.get("machine", "")
        self.vars = dict(data.get("env") or {})

    def env(self, name):
        return self.vars.get(name, "")

    def variables(self):
        return dict(self.vars)

    def _flush(self):
        with open(self.path, "w", encoding="utf-8") as handle:
            json.dump({"user": self.user, "machine": self.machine, "env": self.vars}, handle, indent=1)

    def save_path(self, value):
        self.user = value
        try:
            self._flush()
        finally:
            # Re-read from the file so the caller's read-back check is real.
            with open(self.path, encoding="utf-8") as handle:
                self.user = json.load(handle).get("user", "")

    def set_env(self, name, value):
        self.vars[name] = value
        self._flush()


class ProcessStore:
    """Other systems: report against the process PATH; nothing is rewritten."""
    writable = False

    def __init__(self):
        self.sep = os.pathsep
        self.user, self.machine = os.environ.get("PATH", ""), ""

    def env(self, name):
        return os.environ.get(name, "")

    def variables(self):
        return {}

    def save_path(self, value):
        raise OSError("PATH is edited in the shell profile on this system")

    set_env = save_path


def open_store(path_store=None):
    if path_store:
        return FileStore(path_store)
    return RegistryStore() if IS_WIN else ProcessStore()


def path_dirs(store):
    seen, out = set(), []
    for entry in split_path(store.machine, store.sep) + split_path(store.user, store.sep):
        folder = expand(entry)
        key = os.path.normcase(os.path.normpath(folder))
        if key not in seen:
            seen.add(key)
            out.append(folder)
    return out


def resolve(name, dirs):
    """What cmd and PowerShell start for a bare name: first folder, then PATHEXT order."""
    for folder in dirs:
        for ext in PATHEXT:
            candidate = os.path.join(folder, name + ext)
            if os.path.isfile(candidate):
                return candidate
    return None


def resolve_posix(name, dirs):
    """What a POSIX shell (Git Bash) starts: an extensionless script or name.exe."""
    for folder in dirs:
        for candidate in (os.path.join(folder, name), os.path.join(folder, name + ".exe")):
            if os.path.isfile(candidate):
                return candidate
    return None


# ----------------------------------------------------------------- discovery ---
def _uninstall_rows():
    rows = []
    if not IS_WIN:
        return rows
    import winreg
    for hive, sub in ((winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
                      (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
                      (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall")):
        try:
            root = winreg.OpenKey(hive, sub)
        except OSError:
            continue
        with root:
            for index in range(winreg.QueryInfoKey(root)[0]):
                try:
                    with winreg.OpenKey(root, winreg.EnumKey(root, index)) as key:
                        name = winreg.QueryValueEx(key, "DisplayName")[0]
                        where = winreg.QueryValueEx(key, "InstallLocation")[0]
                except OSError:
                    continue
                if name and where:
                    rows.append((str(name), str(where).strip('"')))
    return rows


def _steam_commons():
    out = []
    if not IS_WIN:
        return out
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            steam = str(winreg.QueryValueEx(key, "SteamPath")[0]).replace("/", "\\")
    except OSError:
        return out
    libraries = [steam]
    try:
        with open(os.path.join(steam, "steamapps", "libraryfolders.vdf"), encoding="utf-8", errors="replace") as handle:
            libraries += [m.replace("\\\\", "\\") for m in re.findall(r'"path"\s+"([^"]+)"', handle.read())]
    except OSError:
        pass
    for library in libraries:
        common = os.path.join(library, "steamapps", "common")
        if os.path.isdir(common) and not any(same(common, known) for known in out):
            out.append(common)
    return out


def _vswhere(component, pattern):
    """Files of the newest Visual Studio or Build Tools that has `component`."""
    finder = expand(r"%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe")
    if not os.path.isfile(finder):
        return []
    try:
        done = subprocess.run([finder, "-latest", "-products", "*", "-requires", component, "-find", pattern],
                              capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return []
    return [line.strip() for line in done.stdout.splitlines() if line.strip() and os.path.isfile(line.strip())]


def unreal_version(root):
    """(5, 9, 0) from the engine's own version file, None when this is no engine."""
    try:
        with open(os.path.join(root, "Engine", "Build", "Build.version"), encoding="utf-8-sig") as handle:
            data = json.load(handle)
        return tuple(int(data[part + "Version"]) for part in ("Major", "Minor", "Patch"))
    except (OSError, ValueError, KeyError, TypeError):
        return None


class Machine:
    """Where to look. Tests pass isolated=True and their own folders."""

    def __init__(self, isolated=False, search_roots=None, tool_roots=None, owner_roots=None, epic_listing=None):
        self.isolated = isolated
        self.epic_listing = epic_listing or ("" if isolated else expand(
            r"%ProgramData%\Epic\UnrealEngineLauncher\LauncherInstalled.dat"))
        self.search_roots = list(search_roots or [])
        self._uninstall = None
        self._steam = None
        self._tool_roots = tool_roots
        self._owner_roots = dict(owner_roots) if owner_roots is not None else None

    def owner_root(self, cid):
        """An installed owner's root from its registry pointer (Reverse THIS writes kit.json).

        Only the pointer is read: it names the live kit, while an older copy can still sit
        at the default install folder. No pointer means no owner, never a folder scan."""
        if self._owner_roots is None:
            self._owner_roots = {}
        if cid not in self._owner_roots:
            root = None
            if not self.isolated:
                try:
                    entry = companion_registry.load()["companions"].get(cid)
                except (OSError, ValueError, companion_registry.RegistryError):
                    entry = None
                root = companion_registry.pointer_root(entry) if entry else None
            self._owner_roots[cid] = root
        return self._owner_roots[cid]

    def uninstall(self):
        if self._uninstall is None:
            self._uninstall = [] if self.isolated else _uninstall_rows()
        return self._uninstall

    def steam(self):
        if self._steam is None:
            self._steam = [] if self.isolated else _steam_commons()
        return self._steam

    def unreal_roots(self):
        """Engine folders Epic's launcher installed, newest first. It lists games and add-ons too."""
        try:
            with open(self.epic_listing, encoding="utf-8-sig") as handle:
                rows = json.load(handle)["InstallationList"]
            found = {os.path.normpath(row["InstallLocation"]) for row in rows
                     if isinstance(row, dict) and isinstance(row.get("InstallLocation"), str)}
        except (OSError, ValueError, KeyError, TypeError):
            return []
        dated = [(unreal_version(root), root) for root in found]
        return [root for version, root in sorted((row for row in dated if row[0]), reverse=True)]

    def tool_roots(self):
        if self._tool_roots is None:
            # The registry's default roots are whole profile folders; portable
            # apps are looked for only where the user keeps tool checkouts.
            declared = [] if self.isolated else [
                root for root in companion_registry.roots()
                if not any(same(root, expand(default)) for default in companion_registry.DEFAULT_ROOTS if default)]
            self._tool_roots = self.search_roots + declared
        return self._tool_roots


def _matches(folder, patterns):
    found = []
    for pattern in patterns:
        found += [p for p in glob.glob(os.path.join(folder, pattern)) if os.path.isfile(p)]
        if found:
            break
    return sorted(found)


def _natural(text):
    """Sort key that compares digit runs as numbers: 4.10 sorts after 4.9."""
    return tuple((0, int(part), "") if part.isdigit() else (1, 0, part)
                 for part in re.split(r"(\d+)", text.lower()) if part)


def _best(paths):
    """Newest-looking file of a versioned name; a console build wins for CLI use.

    Versions compare as numbers, first in the file name, then in the whole path
    (Blender keeps its version in the folder); the raw path breaks any tie, so
    the pick never depends on the order the files were found in.
    """
    paths = sorted(set(paths), key=lambda p: (_natural(os.path.basename(p)), _natural(p), p))
    console = [p for p in paths if "console" in os.path.basename(p).lower()]
    return (console or paths)[-1] if paths else None


def candidates(app, store, machine):
    """Every place this app was found, best first: (path, source)."""
    out = []

    def add(path, source):
        if path and os.path.isfile(path) and not any(same(path, known) for known, _ in out):
            out.append((os.path.normpath(path), source))

    env_name = app.get("env")
    if env_name:
        value = expand(store.env(env_name).strip('"'))
        if value and any(fnmatch.fnmatch(os.path.basename(value).lower(), pat.lower()) for pat in app["exe"]):
            add(value, "environment")
    if app.get("epic"):
        # The rule of the engine-unreal profile: a named root is the only one.
        named = expand(store.env("UABS_UNREAL_ROOT").strip('"'))
        for root in [named] if named else machine.unreal_roots():
            add(_best(_matches(os.path.join(root, *app["epic"].split("/")), app["exe"])),
                "environment" if named else "installed")
        return out
    for folder in () if app.get("skip_path") else path_dirs(store):
        add(_best(_matches(folder, app["exe"])), "path")
    owner = app.get("owner")
    if owner:
        root = machine.owner_root(owner[0])
        if root:
            add(_best(_matches(os.path.join(root, *owner[1].split("/")), app["exe"])), "owner")
    if app.get("vswhere") and not machine.isolated:
        add(_best(_vswhere(*app["vswhere"])), "installed")
    if app.get("uninstall"):
        for name, where in machine.uninstall():
            if re.search(app["uninstall"], name, re.I):
                folder = os.path.join(where, app["subdir"]) if app.get("subdir") else where
                add(_best(_matches(folder, app["exe"])), "installed")
    if not machine.isolated:
        for pattern in app.get("globs", ()):
            add(_best([p for p in glob.glob(expand(pattern)) if os.path.isfile(p)]), "installed")
    for common in machine.steam():
        for game in app.get("steam", ()):
            add(_best(_matches(os.path.join(common, game), app["exe"])), "installed")
    for root in machine.tool_roots():
        for pattern in app.get("portable", ()):
            add(_best([p for p in glob.glob(os.path.join(root, pattern)) if os.path.isfile(p)]), "portable")
    return out


def version_of(path, args, timeout=25):
    if not args:
        return None
    try:
        done = subprocess.run([path] + list(args), capture_output=True, text=True, timeout=timeout,
                              stdin=subprocess.DEVNULL, errors="replace")
    except (OSError, subprocess.SubprocessError):
        return None
    match = re.search(r"\d+\.\d+(?:\.\d+)*", (done.stdout or "") + "\n" + (done.stderr or ""))
    return match.group(0) if match else None


def _version_key(name):
    return tuple(int(part) for part in name.split("."))


def blender_profiles():
    """Where Blender keeps one settings folder per version (5.2, 5.3, ...)."""
    if IS_WIN:
        return os.path.join(os.environ.get("APPDATA", ""), "Blender Foundation", "Blender")
    if sys.platform == "darwin":
        return os.path.join(os.path.expanduser("~"), "Library", "Application Support", "Blender")
    return os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config"), "blender")


def addon_gap(exe, profiles=None):
    """Add-ons left in an older version's profile after Blender updated itself.

    Blender keeps user add-ons per minor version. A store or package update
    replaces the program and starts a new, empty profile, so the add-ons an
    agent relies on (an MCP bridge, an exporter) silently stop loading. Blender
    offers to import the old settings once, on the first interactive start; a
    headless start never does.
    """
    def names(folder):
        try:
            found = os.listdir(os.path.join(folder, "scripts", "addons"))
        except OSError:
            return []
        return sorted({os.path.splitext(name)[0] for name in found if not name.startswith(("__", "."))})

    try:
        shipped = [name for name in os.listdir(os.path.dirname(exe)) if re.fullmatch(r"\d+\.\d+", name)]
    except OSError:
        return None
    if not shipped:
        return None
    current = max(shipped, key=_version_key)
    profiles = profiles or blender_profiles()
    try:
        older = [name for name in os.listdir(profiles)
                 if re.fullmatch(r"\d+\.\d+", name) and _version_key(name) < _version_key(current)
                 and names(os.path.join(profiles, name))]
    except OSError:
        return None
    if not older:
        return None
    previous = max(older, key=_version_key)
    have = names(os.path.join(profiles, current))
    missing = [name for name in names(os.path.join(profiles, previous)) if name not in have]
    if not missing:
        return None
    return {"current": current, "previous": previous, "missing": missing,
            "from": os.path.join(profiles, previous, "scripts", "addons"),
            "to": os.path.join(profiles, current, "scripts", "addons")}


def hermes_wrapper(path):
    """The profile name when this file is a Hermes profile wrapper, else None."""
    if os.path.splitext(path)[1].lower() not in (".bat", ".cmd"):
        return None
    try:
        if os.path.getsize(path) > 2048:
            return None
        with open(path, encoding="utf-8", errors="replace") as handle:
            match = HERMES_WRAPPER.search(handle.read())
    except OSError:
        return None
    return match.group(1) if match else None


# -------------------------------------------------------------------- report ---
def forge_launchers(machine, data=None, statuses=None):
    """(name, companion id, launcher path) for every installed owner that declares one."""
    try:
        data = data or companion_registry.load()
    except (OSError, companion_registry.RegistryError):
        return []
    if statuses is None:
        roots = machine.search_roots if machine.isolated else companion_registry.roots(machine.search_roots)
        statuses = companion_registry.status(roots, data)
    out = []
    for cid, entry in sorted(data["companions"].items()):
        root = (statuses.get(cid) or {}).get("path")
        if not root or (statuses.get(cid) or {}).get("state") != "INSTALLED_UNVERIFIED":
            continue
        for launch in entry.get("launch") or []:
            path = os.path.join(root, launch["launcher"].replace("/", os.sep))
            row = {"name": launch["name"], "id": cid, "path": os.path.normpath(path), "root": root,
                   "exists": os.path.isfile(path)}
            if path.lower().endswith(".py"):
                # An owner that ships its own environment runs under that interpreter.
                for relative in (os.path.join(".venv", "Scripts", "python.exe"), os.path.join(".venv", "bin", "python")):
                    own = os.path.join(root, relative)
                    if os.path.isfile(own):
                        row["python"] = own
                        break
            out.append(row)
    return out


def bundle_commands(shim_dir):
    """The bundle's own two commands, `uabs` and `eyeproof`, as launcher rows.

    The installed copy beside the command folder is preferred: it stays when the
    folder the bundle was unpacked in is moved or deleted."""
    installed = os.path.join(os.path.dirname(shim_dir), "tools")
    rows = []
    for name, source in (("uabs", os.path.join(HERE, "uabs.py")),
                         ("eyeproof", os.path.join(os.path.dirname(HERE), "_CANONICAL-SKILLS",
                                                   "visual-verification", "scripts", "eyeproof.py"))):
        copy = os.path.join(installed, os.path.basename(source))
        path = copy if os.path.isfile(copy) else source
        rows.append({"name": name, "id": "bundle", "path": os.path.normpath(path), "root": os.path.dirname(path),
                     "exists": os.path.isfile(path)})
    return rows


def app_entry(app, path):
    entry = {"path": path, "kind": app.get("kind", "exe"), "owner": app["id"]}
    return dict(entry, slash_options=True) if app.get("slash_options") else entry


def survey(store, machine, shim_dir, versions=True, apps=APPS, registry=None, statuses=None, bundle=()):
    dirs = path_dirs(store)
    report = {"schema": 1, "shim_dir": shim_dir, "apps": [], "forges": [], "actions": [],
              "path": {"dead": [], "duplicates": [], "machine_dead": [], "variables_dead": {}}}
    actions = report["actions"]
    add_dirs, launchers = [], {}

    def want_dir(folder):
        if not any(same(folder, known) for known in dirs + add_dirs):
            add_dirs.append(folder)
            actions.append({"kind": "path-add", "dir": folder})

    for app in apps:
        found = candidates(app, store, machine)
        row = {"id": app["id"], "command": app["command"], "path": None, "source": None, "version": None,
               "status": "missing", "others": [path for path, _ in found[1:]]}
        report["apps"].append(row)
        if not found:
            # A Hermes profile wrapper (`hermes -p blender`) must not hold an
            # app's plain name before that app is installed: a later Blender
            # install would be shadowed by the old wrapper on PATH.
            hit = resolve(app["command"], dirs)
            if hit and hermes_wrapper(hit):
                row["shadow"] = {"path": hit, "profile": hermes_wrapper(hit)}
                actions.append({"kind": "rename-wrapper", "path": hit, "profile": hermes_wrapper(hit),
                                "command": app["command"]})
            continue
        real, row["source"] = found[0]
        row["path"] = real
        if app.get("epic"):
            root = os.path.normpath(os.path.join(os.path.dirname(real), *[".."] * len(app["epic"].split("/"))))
            row["version"] = ".".join(str(part) for part in unreal_version(root) or ()) or None
        elif versions:
            row["version"] = version_of(real, app.get("version") or ())
        if app.get("addons") == "blender" and not machine.isolated:
            gap = addon_gap(real)
            if gap:
                row["addon_gap"] = gap      # reported, never changed: it is the app's own profile
        if app.get("record_only"):
            row["status"], row["note"] = "recorded", app.get("note")
            continue
        direct = same(os.path.splitext(os.path.basename(real))[0], app["command"]) and not app.get("launcher")
        hit = resolve(app["command"], dirs)
        row["resolves_to"] = hit
        shim = os.path.join(shim_dir, app["command"] + ".cmd")
        if hit and (same(hit, real) or same(hit, shim)):
            row["status"] = "ok"
        elif hit and hermes_wrapper(hit):
            row["status"] = "shadowed"
            row["shadow"] = {"path": hit, "profile": hermes_wrapper(hit)}
            actions.append({"kind": "rename-wrapper", "path": hit, "profile": hermes_wrapper(hit),
                            "command": app["command"]})
        elif hit and any(same(hit, other) for other, _ in found):
            row["status"] = "ok"            # another real copy answers; the owner chose it
            row["path"], row["others"] = hit, [p for p, _ in found if not same(p, hit)]
        elif hit:
            row["status"] = "shadowed"      # unknown wrapper: reported, never touched
            row["shadow"] = {"path": hit, "profile": None}
        else:
            row["status"] = "not-on-path"
        if row["status"] != "ok":
            if direct:
                want_dir(os.path.dirname(real))
            else:
                launchers[app["command"]] = app_entry(app, real)
        elif not direct and same(hit, shim):
            launchers[app["command"]] = app_entry(app, real)
        env_name = app.get("env")
        if env_name and not app.get("env_readonly"):
            current = expand(store.env(env_name).strip('"'))
            if not current or not os.path.isfile(current):
                actions.append({"kind": "env-set", "name": env_name, "value": real})

    for forge in list(bundle) + forge_launchers(machine, registry, statuses):
        row = dict(forge, status="ok")
        report["forges"].append(row)
        if not forge["exists"]:
            row["status"] = "launcher-missing"
            continue
        hit = resolve(forge["name"], dirs)
        if hit and not same(os.path.dirname(hit), shim_dir):
            row["provided_by"] = hit
            posix = resolve_posix(forge["name"], dirs)
            if posix and not same(os.path.dirname(posix), shim_dir):
                row["status"] = "provided"
                continue
            # The owner's own launcher is a .cmd that Git Bash cannot start by
            # name, so the bundle adds the shell-side command next to it.
            row["posix_launcher"] = "bundle"
        entry = {"path": forge["path"], "owner": forge["id"]}
        if forge.get("python"):
            entry["python"] = forge["python"]
        launchers[forge["name"]] = entry

    current = read_table(shim_dir)
    if launchers != current or (launchers and not shims_complete(shim_dir, launchers)):
        actions.append({"kind": "launchers", "launchers": launchers,
                        "remove": sorted(set(current) - set(launchers))})
    for row in report["forges"]:
        if row["status"] == "ok" and row["name"] not in current:
            row["status"] = "needs-launcher"
    if launchers:
        want_dir(shim_dir)
    report["launchers"] = launchers

    seen = set()
    for entry in split_path(store.user, store.sep):
        folder = expand(entry)
        key = os.path.normcase(os.path.normpath(folder))
        if key in seen:
            report["path"]["duplicates"].append(entry)
        seen.add(key)
        if _is_dead(folder):
            report["path"]["dead"].append(entry)
    # Only named, never changed: they belong to Windows or to the program that set them.
    report["path"]["machine_dead"] = [entry for entry in split_path(store.machine, store.sep) if _is_dead(expand(entry))]
    for name, value in sorted(store.variables().items()):
        target = expand(value).strip('"')
        if name.lower() not in ("path", "onedrive", "onedriveconsumer") and ";" not in target and re.match(r"[A-Za-z]:[\\/]", target) and _is_dead(target):
            report["path"]["variables_dead"][name] = value
    report["pending"] = len(actions)
    return report


def _is_dead(folder):
    """Gone, on a drive that is present. An unplugged drive or a share is not dead."""
    if os.path.isdir(folder) or folder.startswith("\\\\"):
        return False
    home = os.path.normcase(os.path.expanduser("~"))
    if LAZY_PATH.search(folder) and os.path.normcase(folder).startswith(home):
        tail = os.path.normcase(folder)[len(home):].strip("\\/")
        if tail.count(os.sep) <= 3:      # ~/.dotnet/tools, ~/AppData/Roaming/npm: not a cache deep in a project
            return False
    drive = os.path.splitdrive(folder)[0]
    if IS_WIN and (not drive or not os.path.isdir(drive + os.sep)):
        return False
    try:
        os.listdir(os.path.dirname(folder.rstrip("\\/")) or folder)
    except PermissionError:
        return False        # unreadable is not the same as gone
    except OSError:
        pass
    return not os.path.exists(folder)


# --------------------------------------------------------------------- shims ---
def read_table(shim_dir):
    try:
        return uabs_launch.load(shim_dir)[1]
    except (OSError, ValueError):
        return {}


def shims_complete(shim_dir, launchers):
    """Every file is present and every shim is the one write_launchers() would write now.

    Comparing content, not only presence, makes an installer rewrite shims of an
    older format (or for a target that moved) once."""
    wanted = {uabs_launch.TABLE: None, "uabs_launch.py": None}
    for name, entry in launchers.items():
        wanted[name + ".cmd"] = cmd_shim(name, entry)
        wanted[name] = sh_shim(name, entry)
        exe = exe_shim(name)
        if exe:
            wanted[name + ".exe"] = exe
    for item, text in wanted.items():
        path = os.path.join(shim_dir, item)
        if not os.path.isfile(path):
            return False
        if text is not None:
            try:
                with open(path, "rb") as handle:
                    if handle.read() != (text if isinstance(text, bytes) else text.encode("ascii")):
                        return False
            except OSError:
                return False
    return True


# The table form: one interpreter start to read launchers.json, then the target.
# Always correct, and the fallback of the direct form below.
CMD_TABLE = ("set \"UABS_PY=%UABS_PYTHON%\"\r\n"
             "if not defined UABS_PY set \"UABS_PY=python\"\r\n"
             "\"%UABS_PY%\" -I \"%~dp0uabs_launch.py\" {name} %*\r\n"
             "exit /b %ERRORLEVEL%\r\n")
# Every shim marks the process as agent-started unless the caller already named
# one, so a forge launcher can skip its human-only pause (`if defined UABS_AGENT`).
CMD_AGENT = "if not defined UABS_AGENT set \"UABS_AGENT=1\"\r\n"
CMD_SHIM = ("@echo off\r\n"
            "setlocal EnableExtensions DisableDelayedExpansion\r\n" + CMD_AGENT + CMD_TABLE)
SH_SHIM = ("#!/bin/sh\n"
           ": \"${{UABS_AGENT:=1}}\"; export UABS_AGENT\n"
           "d=\"$(dirname \"$0\")\"\n"
           "command -v cygpath >/dev/null 2>&1 && d=\"$(cygpath -m \"$d\")\"\n"
           "exec \"${{UABS_PYTHON:-python}}\" -I \"$d/uabs_launch.py\" {name} \"$@\"\n")


# These two take free text and comparisons (`--expect "ssim>=0.98"`, `--evidence 'said "x > y"'`).
# PowerShell starts a .cmd through cmd.exe, which reads `>`, `&` and a line break in them as its
# own syntax. An .exe gets every argument intact, and wins over the .cmd beside it.
EXE_SHIMS = ("uabs", "eyeproof")
EXE_MAIN = ("import os, runpy, sys\n"
            "os.environ.setdefault('UABS_AGENT', '1')\n"
            "chosen = os.environ.get('UABS_PYTHON', '')\n"
            "if os.path.isfile(chosen):\n"
            "    sys.executable = chosen\n"  # uabs_launch.py starts a .py target with it, as the .cmd does
            "launch = os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), 'uabs_launch.py')\n"
            "sys.argv[:1] = [launch, '%s']\n"
            "runpy.run_path(launch, run_name='__main__')\n")


def exe_shim(name):
    """The console launcher pip writes for its own scripts, starting uabs_launch.py; None without pip's stub."""
    if os.name != "nt" or name not in EXE_SHIMS:
        return None
    spec = importlib.util.find_spec("pip")
    stub = {"amd64": "t64.exe", "arm64": "t64-arm.exe"}.get(platform.machine().lower(), "t32.exe")
    try:
        with open(os.path.join(os.path.dirname(spec.origin), "_vendor", "distlib", stub), "rb") as handle:
            head = handle.read()
    except (AttributeError, OSError, TypeError):
        return None
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w") as archive:  # fixed date: the same bytes on every run
        archive.writestr(zipfile.ZipInfo("__main__.py", (2020, 1, 1, 0, 0, 0)), EXE_MAIN % name)
    return head + b"#!/usr/bin/env python\r\n" + packed.getvalue()


def sh_shim(name, entry):
    """The shell script beside `<name>.cmd`, for Git Bash and other POSIX shells.

    Git Bash rewrites an argument like /nologo into C:/Program Files/Git/nologo. A
    program whose options start with a slash gets its arguments as typed."""
    text = SH_SHIM.format(name=name)
    if entry.get("slash_options"):
        text = text.replace("exec ", "MSYS2_ARG_CONV_EXCL='*'; export MSYS2_ARG_CONV_EXCL\nexec ")
    return text


def _batch_safe(path):
    """A path cmd.exe reads back unchanged inside double quotes in an ASCII batch file.

    `%` would be expanded and a non-ASCII letter depends on the console code page;
    `!` is literal with delayed expansion off, and `&`, `^`, `(`, `)` are literal
    inside quotes. Anything else keeps the table form."""
    return bool(path) and all(32 <= ord(ch) < 127 for ch in path) and not any(ch in path for ch in '%"')


def cmd_shim(name, entry):
    """The `<name>.cmd` for one launchers.json entry.

    When the recorded path is safe to embed, the shim starts the target itself
    (one process fewer than the table form) and falls back to uabs_launch.py, which
    prints the repair hint, when the target is gone. `goto` rather than a
    parenthesised block, so an argument holding `)` cannot end a block early."""
    path = entry.get("path") or ""
    kind = uabs_launch.kind_of(path, entry.get("kind"))
    head = ("@echo off\r\n"
            "setlocal EnableExtensions DisableDelayedExpansion\r\n" + CMD_AGENT +
            "if not exist \"{path}\" goto uabs_table\r\n").format(path=path)
    if not _batch_safe(path):
        return CMD_SHIM.format(name=name)
    if kind == "cmd":
        # No `call`: control passes to the target, so its arguments are not parsed
        # a second time (`call` expands a %NAME% and doubles a ^ the caller typed)
        # and its exit code is the shim's. The `exit /b` after it is never reached
        # in that hand-off; it is there so nothing can ever fall through into
        # :uabs_table below. No endlocal first: it would bring back a caller's
        # delayed expansion before this line runs, which eats a `!` in the path
        # (the table form also starts the target with delayed expansion off).
        body = "\"{path}\" %*\r\nexit /b %ERRORLEVEL%\r\n".format(path=path)
    elif kind == "exe":
        body = "\"{path}\" %*\r\nexit /b %ERRORLEVEL%\r\n".format(path=path)
    elif kind == "ps1":
        shell = entry.get("shell") or "powershell.exe"
        if not _batch_safe(shell):
            return CMD_SHIM.format(name=name)
        body = ("\"{shell}\" -NoProfile -ExecutionPolicy Bypass -File \"{path}\" %*\r\n"
                "exit /b %ERRORLEVEL%\r\n").format(shell=shell, path=path)
    elif kind == "py":
        python = entry.get("python")
        if python:
            if not _batch_safe(python):
                return CMD_SHIM.format(name=name)
            body = ("if not exist \"{python}\" goto uabs_table\r\n"
                    "\"{python}\" \"{path}\" %*\r\n"
                    "exit /b %ERRORLEVEL%\r\n").format(python=python, path=path)
        else:
            # The interpreter uabs_launch.py would use: UABS_PYTHON, else python on PATH.
            body = ("set \"UABS_PY=%UABS_PYTHON%\"\r\n"
                    "if not defined UABS_PY set \"UABS_PY=python\"\r\n"
                    "\"%UABS_PY%\" \"{path}\" %*\r\n"
                    "exit /b %ERRORLEVEL%\r\n").format(path=path)
    else:
        return CMD_SHIM.format(name=name)
    return head + body + ":uabs_table\r\n" + CMD_TABLE.format(name=name)


def _write_if_changed(path, data):
    """Write `data` (bytes) only when the file holds something else. True when written."""
    try:
        with open(path, "rb") as handle:
            if handle.read() == data:
                return False
    except OSError:
        pass
    temp = path + ".tmp"
    with open(temp, "wb") as handle:
        handle.write(data)
    try:
        os.replace(temp, path)
    except OSError:  # the target is running
        os.remove(temp)
        raise
    return True


def write_launchers(shim_dir, launchers, remove=()):
    """Write the table and shims; only files whose content changes are touched.

    Returns the command names whose shims were written or removed, so a caller
    reports what changed rather than every command it knows."""
    os.makedirs(shim_dir, exist_ok=True)
    changed = []
    for name in remove:
        for item in (name + ".cmd", name) + ((name + ".exe",) if name in EXE_SHIMS else ()):
            try:
                os.remove(os.path.join(shim_dir, item))
                if name not in changed:
                    changed.append(name)
            except OSError:
                pass
    with open(os.path.join(HERE, "uabs_launch.py"), "rb") as handle:
        _write_if_changed(os.path.join(shim_dir, "uabs_launch.py"), handle.read())
    table = {"schema": 1, "repair": "python \"%s\" --fix" % os.path.join(HERE, "app_paths.py"),
             "launchers": launchers}
    _write_if_changed(os.path.join(shim_dir, uabs_launch.TABLE),
                      (json.dumps(table, indent=1, sort_keys=True) + "\n").encode("utf-8"))
    for name, entry in launchers.items():
        wrote = _write_if_changed(os.path.join(shim_dir, name + ".cmd"), cmd_shim(name, entry).encode("ascii"))
        wrote = _write_if_changed(os.path.join(shim_dir, name), sh_shim(name, entry).encode("ascii")) or wrote
        exe = exe_shim(name)
        if exe:
            try:
                wrote = _write_if_changed(os.path.join(shim_dir, name + ".exe"), exe) or wrote
            except PermissionError:
                pass  # it is running right now; the next run replaces it
        if wrote and name not in changed:
            changed.append(name)
    return sorted(changed)


def scope_to_owner(report, owner, shim_dir):
    """Narrow a report to one owner's commands (`--owner`, run by a forge installer).

    Other owners' table entries and shims are kept exactly as they are, and no
    app PATH, variable or wrapper change is made; only the command folder itself
    may still be added to PATH, since the owner's command needs it."""
    current = read_table(shim_dir)
    wanted = report.get("launchers") or {}
    mine = {name: entry for name, entry in wanted.items() if entry.get("owner") == owner}
    others = {name: entry for name, entry in current.items() if entry.get("owner") != owner}
    merged = dict(others, **mine)
    remove = sorted(name for name, entry in current.items() if entry.get("owner") == owner and name not in mine)
    actions = []
    if merged != current or (mine and not shims_complete(shim_dir, mine)):
        actions.append({"kind": "launchers", "launchers": merged, "remove": remove, "owner": owner})
    for action in report["actions"]:
        if action["kind"] == "path-add" and mine and same(action["dir"], shim_dir):
            actions.append(action)
    report["actions"] = actions
    report["forges"] = [row for row in report["forges"] if row.get("id") == owner]
    report["owner"] = owner
    report["pending"] = len(actions)
    return report


def rename_wrapper(action, hermes=None):
    """Move a profile wrapper off a real program's name. The profile itself is untouched."""
    path, profile = action["path"], action["profile"]
    target = os.path.join(os.path.dirname(path), "hermes-" + profile + os.path.splitext(path)[1])
    if hermes:
        try:
            removed = subprocess.run([hermes, "profile", "alias", profile, "--remove"],
                                     capture_output=True, timeout=60).returncode == 0
            if removed:
                renamed = subprocess.run([hermes, "profile", "alias", profile, "--name", "hermes-" + profile],
                                         capture_output=True, timeout=60).returncode == 0
                if not renamed:
                    # Never leave the profile without an alias: put the original back.
                    subprocess.run([hermes, "profile", "alias", profile], capture_output=True, timeout=60)
        except (OSError, subprocess.SubprocessError):
            pass
    if os.path.isfile(path):
        if os.path.isfile(target):
            os.remove(path)
        else:
            os.replace(path, target)
    return target


def backup_path(store, backup_dir, reason):
    os.makedirs(backup_dir, exist_ok=True)
    name = os.path.join(backup_dir, "user-path-%s.json" % uuid.uuid4().hex)
    with open(name, "w", encoding="utf-8") as handle:
        json.dump({"schema": 1, "user_path": store.user, "reason": reason}, handle, indent=1)
    with open(name, encoding="utf-8") as handle:
        if json.load(handle)["user_path"] != store.user:
            raise OSError("PATH backup did not read back; PATH was left unchanged")
    return name


def apply(report, store, shim_dir, backup_dir, prune_dead=False, hermes=None):
    """Carry out the report's actions. Returns the lines to show."""
    done = []
    if not store.writable:
        return ["PATH is not rewritten on this system; add the folders above to your shell profile."]
    add = [a["dir"] for a in report["actions"] if a["kind"] == "path-add"]
    entries = split_path(store.user, store.sep)
    kept, seen, dropped = [], set(), []
    for entry in entries:
        folder = expand(entry)
        key = os.path.normcase(os.path.normpath(folder))
        if prune_dead and (key in seen or entry in report["path"]["dead"]):
            dropped.append(entry)
            continue
        seen.add(key)
        kept.append(entry)
    updated = store.sep.join(kept + [d for d in add if os.path.normcase(os.path.normpath(d)) not in seen])
    for action in report["actions"]:
        if action["kind"] == "launchers":
            changed = write_launchers(shim_dir, action["launchers"], action.get("remove") or ())
            done.append("launchers written: " + (", ".join(changed) or "none changed"))
        elif action["kind"] == "rename-wrapper":
            target = rename_wrapper(action, hermes)
            done.append("%s no longer shadows the real program; the Hermes profile '%s' starts with %s (or hermes -p %s)"
                        % (os.path.basename(action["path"]), action["profile"],
                           os.path.splitext(os.path.basename(target))[0], action["profile"]))
        elif action["kind"] == "env-set":
            store.set_env(action["name"], action["value"])
            done.append("%s = %s" % (action["name"], action["value"]))
    if updated != store.user:
        saved = backup_path(store, backup_dir, "app_paths")
        before = store.user
        store.save_path(updated)
        if store.user != updated:
            store.save_path(before)
            raise OSError("PATH did not read back after the change; the original was restored")
        for folder in add:
            done.append("added to user PATH: " + folder)
        for entry in dropped:
            done.append("removed from user PATH (folder is gone or listed twice): " + entry)
        done.append("previous user PATH saved at " + saved)
    return done


# ----------------------------------------------------------------------- cli ---
def render(report):
    lines = []
    for row in report["apps"]:
        if row["status"] == "missing":
            continue
        note = {"ok": "answers by name", "recorded": row.get("note") or "not put on PATH; use this path",
                "not-on-path": "installed, not on PATH", "shadowed": "another file answers first: %s"
                % ((row.get("shadow") or {}).get("path") or "?")}[row["status"]]
        lines.append("%-20s %-12s %s  (%s)" % (row["command"], row["version"] or "-", row["path"], note))
        gap = row.get("addon_gap")
        if gap:
            lines.append("    %s %s runs, but these add-ons are only in its %s profile: %s\n    copy them from %s\n    to %s and enable them under Preferences > Add-ons"
                         % (row["command"], gap["current"], gap["previous"], ", ".join(gap["missing"]), gap["from"], gap["to"]))
    missing = [row["command"] for row in report["apps"] if row["status"] == "missing"]
    if missing:
        lines.append("not installed: " + ", ".join(missing))
    for row in report["forges"]:
        lines.append("%-20s %-12s %s  (%s)" % (row["name"], row["id"], row["path"], row["status"]))
    waiting = [row for row in report.get("skills") or [] if row["state"] not in ("current", "linked")]
    if waiting:
        lines.append("forge skills: " + "; ".join("%s in %s: %s" % (row["skill"], row["host"], owner_skills.WORDS[row["state"]])
                                                  for row in waiting))
    if report["path"]["dead"]:
        lines.append("user PATH folders that are gone: " + "; ".join(report["path"]["dead"]))
    if report["path"]["machine_dead"]:
        lines.append("machine PATH folders that are gone (an administrator can remove them): " + "; ".join(report["path"]["machine_dead"]))
    for name, value in report["path"]["variables_dead"].items():
        lines.append('variable %s points to %s, which is gone; clear it: [Environment]::SetEnvironmentVariable("%s", $null, "User")' % (name, value, name))
    lines.append("%d change(s) pending" % report["pending"] if report["pending"] else "nothing to change")
    return "\n".join(lines)


def _owner_statuses(machine):
    """The forge survey, taken once per run: it reads the project folders, which is slow on a hard disk."""
    try:
        return companion_registry.status(companion_registry.roots(machine.search_roots))
    except (OSError, companion_registry.RegistryError):
        return None


def owner_skill_rows(statuses, owner=None):
    """Each forge's own skill per AI app (owner_skills.py); a problem there never stops the PATH repair."""
    try:
        rows, state = owner_skills.machine_rows(statuses)
    except OSError as exc:
        print("forge skills not checked: %s" % exc, file=sys.stderr)
        return [], None
    return [r for r in rows if owner in (None, r["owner"])], state


def main(argv=None):
    ap = argparse.ArgumentParser(description="Make installed apps and owner forges answer by name")
    ap.add_argument("--fix", action="store_true", help="apply the changes the report lists")
    ap.add_argument("--check", action="store_true", help="exit 1 when --fix would change something")
    ap.add_argument("--json", action="store_true", help="machine-readable report")
    ap.add_argument("--prune-dead", action="store_true", help="with --fix: drop user PATH folders that no longer exist")
    ap.add_argument("--no-version", action="store_true", help="skip running each app for its version")
    ap.add_argument("--path-store", help="JSON file standing in for the registry PATH (tests)")
    ap.add_argument("--shim-dir", help="command folder (default: the bundle state folder's bin)")
    ap.add_argument("--search-root", action="append", default=[], help="extra folder to search for portable apps and forges")
    ap.add_argument("--isolated", action="store_true", help="search only --search-root (tests)")
    ap.add_argument("--owner", help="with --fix/--check: only this companion id's commands; nothing else changes")
    args = ap.parse_args(argv)

    store = open_store(args.path_store)
    shim_dir = args.shim_dir or os.path.join(state_root(), "bin")
    machine = Machine(isolated=args.isolated, search_roots=args.search_root)
    bundle = () if machine.isolated else bundle_commands(shim_dir)
    real = not machine.isolated and not args.path_store
    statuses = _owner_statuses(machine) if real else None
    report = survey(store, machine, shim_dir, versions=not args.no_version, statuses=statuses, bundle=bundle)
    if args.owner:
        report = scope_to_owner(report, args.owner, shim_dir)
    skills, skill_state = owner_skill_rows(statuses, args.owner) if statuses else ([], None)
    if args.prune_dead and not args.owner:
        report["pending"] += len(report["path"]["dead"]) + len(report["path"]["duplicates"])
    applied = []
    if args.fix and report["pending"]:
        hermes = None if args.path_store else shutil.which("hermes")
        backup_dir = os.path.join(os.path.dirname(shim_dir), "backups")
        applied = apply(report, store, shim_dir, backup_dir, prune_dead=args.prune_dead and not args.owner,
                        hermes=hermes)
        store = open_store(args.path_store)
        report = survey(store, machine, shim_dir, versions=not args.no_version, statuses=statuses, bundle=bundle)
        if args.owner:
            report = scope_to_owner(report, args.owner, shim_dir)
    if args.fix and skills:
        applied += ["forge skill " + line for line in owner_skills.fix(skills, skill_state)]
    report["skills"] = [{k: r[k] for k in ("owner", "skill", "host", "path", "state")} for r in skills]
    report["pending"] += sum(r["state"] in owner_skills.PENDING for r in skills)
    report["applied"] = applied
    if args.json:
        print(json.dumps(report, indent=1))
    else:
        print(render(report))
        for line in applied:
            print("  " + line)
        if applied:
            print("Restart AI apps and terminals opened before this change; they keep the PATH they started with.")
    return 1 if args.check and report["pending"] else 0


if __name__ == "__main__":
    sys.exit(main())
