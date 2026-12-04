#!/usr/bin/env python3
"""Find and avoid the MSIX AppData redirect.

A process started by a packaged desktop app (the Claude desktop app is an MSIX package) gets
new top-level entries under %LOCALAPPDATA% and %APPDATA% silently redirected into
%LOCALAPPDATA%\\Packages\\<package>\\LocalCache\\(Local|Roaming). Inside that app the views
merge, so an install looks fine; every other app, terminal and scheduled task sees only the
real folder. Measured on Windows 11 (2026-12-01):

- a new top-level folder or file is redirected; a write inside a top-level folder that
  already exists in real AppData goes to real AppData;
- once a redirected copy of a folder exists, it shadows the real one for that process;
- GetCurrentPackageFullName can report "no package" (15700) in a child shell that is still
  virtualized, so identity alone is not a detector. A probe write is.
- a process created through WMI (Win32_Process.Create) runs outside the container, so a
  folder it creates is real; writes inside it then stay real.

    python msix_redirect.py --json            # shadows + stranded PATH entries (the doctor)
    python msix_redirect.py --ensure <dir>    # create a top-level AppData folder for real
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import subprocess
import sys
import tempfile
import time
import uuid

IS_WIN = os.name == "nt"
APPMODEL_ERROR_NO_PACKAGE = 15700
_VIRTUALIZED: dict = {}


def _norm(p: str) -> str:
    return os.path.normcase(os.path.normpath(p))


def caches(local: str | None = None):
    """(package, LocalCache dir) for every package that has one."""
    local = local or os.environ.get("LOCALAPPDATA", "")
    root = os.path.join(local, "Packages")
    out = []
    try:
        for e in os.scandir(root):
            c = os.path.join(e.path, "LocalCache")
            if e.is_dir() and os.path.isdir(c):
                out.append((e.name, c))
    except OSError:
        pass
    return out


def package_identity() -> str:
    """Secondary signal only: 'packaged', 'unpackaged' or 'unknown'."""
    if not IS_WIN:
        return "unknown"
    try:
        n = ctypes.c_uint32(0)
        rc = ctypes.windll.kernel32.GetCurrentPackageFullName(ctypes.byref(n), None)
        return "unpackaged" if rc == APPMODEL_ERROR_NO_PACKAGE else "packaged"
    except Exception:
        return "unknown"


def redirect_package(local: str | None = None) -> str:
    """Probe: create a uniquely named top-level folder and return the package whose cache got
    it - this process's own redirect - or '' when the process is not virtualized."""
    local = local or os.environ.get("LOCALAPPDATA", "")
    if not local or not os.path.isdir(os.path.join(local, "Packages")):
        return ""
    key = _norm(local)
    if key in _VIRTUALIZED:
        return _VIRTUALIZED[key]
    name = "uabs-msix-probe-" + uuid.uuid4().hex
    probe = os.path.join(local, name)
    hit = ""
    try:
        os.mkdir(probe)
    except OSError:
        return ""
    try:
        for pkg, cache in caches(local):
            red = os.path.join(cache, "Local", name)
            if os.path.isdir(red):
                hit = hit or pkg
                try:
                    os.rmdir(red)
                except OSError:
                    pass
    finally:
        try:
            os.rmdir(probe)
        except OSError:
            pass
    _VIRTUALIZED[key] = hit
    return hit


def is_virtualized(local: str | None = None) -> bool:
    """True when new top-level AppData entries of this process land in a package cache."""
    return bool(redirect_package(local))


def _side(path: str, local: str, roaming: str):
    """('Local'|'Roaming', top-level name, rest) when path is under AppData, else None."""
    p = _norm(path)
    for side, base in (("Roaming", roaming), ("Local", local)):  # Roaming lives outside Local
        if not base:
            continue
        b = _norm(base)
        if p == b or not p.startswith(b + os.sep):
            continue
        rel = os.path.relpath(path, base)
        parts = rel.split(os.sep)
        if parts[0] in ("Packages", "..") or parts[0] == ".":
            return None
        return side, parts[0], rel
    return None


def real_exists(paths, local: str | None = None):
    """Existence in REAL AppData. Outside the container a plain check is exact; inside it the
    merged view would lie, so the check runs in a WMI-created process."""
    paths = list(paths)
    if not paths:
        return {}
    if not IS_WIN or not is_virtualized(local):
        return {p: os.path.exists(p) for p in paths}
    tmp = os.environ.get("TEMP") or tempfile.gettempdir()
    out = os.path.join(tmp, "uabs-real-exists-%s.txt" % uuid.uuid4().hex)
    script = os.path.join(tmp, "uabs-real-exists-%s.cmd" % uuid.uuid4().hex)
    # One unparenthesised `if` per path, and only the path's index is echoed: a ')'
    # in a path closed the old `( ... ) else ( ... )` block, and '&' split the echo.
    # Inside the quotes only '%' is still special in a batch file, so it is doubled.
    # Redirection comes first so a digit before '>>' is never read as a handle number.
    lines = ["@echo off"] + ['if exist "%s" >>"%s" echo %d' % (p.replace("%", "%%"), out, i)
                             for i, p in enumerate(paths)]
    lines.append('echo done>"%s.done"' % out)
    with open(script, "w", encoding="mbcs" if IS_WIN else "utf-8") as fh:
        fh.write("\r\n".join(lines) + "\r\n")
    if not _wmi_run('cmd.exe /c "%s"' % script):
        return {p: os.path.exists(p) for p in paths}
    for _ in range(100):
        if os.path.exists(out + ".done"):
            break
        time.sleep(0.1)
    result = {p: False for p in paths}
    try:
        with open(out, encoding="mbcs" if IS_WIN else "utf-8", errors="replace") as fh:
            for line in fh:
                index = line.strip()
                if index.isdigit() and int(index) < len(paths):
                    result[paths[int(index)]] = True
    except OSError:
        pass
    for f in (out, out + ".done", script):
        try:
            os.remove(f)
        except OSError:
            pass
    return result


def _wmi_run(command: str) -> bool:
    """Start a process through WMI, which places it outside the package container."""
    ps = ("$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments "
          "@{ CommandLine = $env:UABS_WMI_CMD }; exit [int]$r.ReturnValue")
    env = dict(os.environ, UABS_WMI_CMD=command)
    try:
        rc = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                            env=env, capture_output=True, timeout=60).returncode
        return rc == 0
    except Exception:
        return False


def shadow_of(path: str, local: str | None = None, roaming: str | None = None):
    """The redirected copy that shadows this top-level AppData folder, if any.

    Only this process's own package redirect can hide the real folder from it; a copy another
    packaged app left in its own LocalCache is invisible here and never blocks a write."""
    local = local or os.environ.get("LOCALAPPDATA", "")
    roaming = roaming or os.environ.get("APPDATA", "")
    s = _side(path, local, roaming)
    own = redirect_package(local)
    if not s or not own:
        return None
    side, top, _ = s
    red = os.path.join(local, "Packages", own, "LocalCache", side, top)
    return red if os.path.exists(red) else None


def ensure_real_dir(path: str) -> str:
    """Create `path` (and its top-level AppData folder) in REAL AppData.

    Returns 'real' when it is (or now is) real, 'shadowed' when a redirected copy of its
    top-level folder exists (the caller must report it; writes would land in the copy), or
    'plain' when the path is not under AppData or the process is not virtualized."""
    local = os.environ.get("LOCALAPPDATA", ""); roaming = os.environ.get("APPDATA", "")
    s = _side(path, local, roaming)
    if not s or not IS_WIN or not is_virtualized(local):
        os.makedirs(path, exist_ok=True)
        return "plain"
    side, top, _ = s
    if shadow_of(path, local, roaming):
        return "shadowed"
    top_dir = os.path.join(local if side == "Local" else roaming, top)
    if not os.path.isdir(top_dir):  # no shadow, so the merged view equals the real one
        _wmi_run('cmd.exe /c mkdir "%s"' % top_dir)
        for _ in range(50):
            if os.path.isdir(top_dir):
                break
            time.sleep(0.1)
        if shadow_of(path, local, roaming) or not os.path.isdir(top_dir):
            return "shadowed"
    os.makedirs(path, exist_ok=True)  # inside a real top-level folder: stays real
    return "real"


def _path_dirs():
    dirs = []
    if IS_WIN:
        try:
            import winreg
            for hive, key in ((winreg.HKEY_CURRENT_USER, "Environment"),
                              (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment")):
                try:
                    with winreg.OpenKey(hive, key) as k:
                        value, _ = winreg.QueryValueEx(k, "Path")
                        dirs += [os.path.expandvars(d) for d in str(value).split(";")]
                except OSError:
                    pass
        except ImportError:
            pass
    dirs += os.environ.get("PATH", "").split(os.pathsep)
    seen, out = set(), []
    for d in dirs:
        d = d.strip().strip('"')
        if d and _norm(d) not in seen:
            seen.add(_norm(d)); out.append(d)
    return out


# Packaged apps that start agent shells. Other packages (games, Spotify) keep their own
# private data in LocalCache by design; that is not a stranded install.
AGENT_HOSTS = ("claude", "openai.codex", "openai.chatgpt", "github.copilot", "microsoft.copilot")


def scan(local: str | None = None, roaming: str | None = None, path_dirs=None, real_exists=real_exists,
         hosts_only: bool = False):
    local = local or os.environ.get("LOCALAPPDATA", "")
    roaming = roaming or os.environ.get("APPDATA", "")
    path_dirs = _path_dirs() if path_dirs is None else list(path_dirs)
    shadows = []
    for pkg, cache in caches(local):
        family = pkg.split("_")[0].lower()
        if hosts_only and not family.startswith(AGENT_HOSTS):
            continue
        own = family.split(".")[-1]
        for side in ("Local", "Roaming"):
            base = os.path.join(cache, side)
            try:
                entries = list(os.scandir(base))
            except OSError:
                continue
            for e in entries:
                if e.name.lower() == own or e.name.startswith(".user-data-ids"):
                    continue  # the package's own private data
                if e.is_dir():
                    files = sum(len(f) for _, _, f in os.walk(e.path))
                    if not files:
                        continue
                    shadows.append({"package": pkg, "side": side, "name": e.name, "kind": "dir",
                                    "files": files, "path": e.path})
                else:
                    shadows.append({"package": pkg, "side": side, "name": e.name, "kind": "file",
                                    "files": 1, "path": e.path})
    candidates = []
    for d in path_dirs:
        s = _side(d, local, roaming)
        if not s:
            continue
        side, _, rel = s
        if any(os.path.exists(os.path.join(c, side, rel)) for _, c in caches(local)):
            candidates.append(d)
    known = real_exists(candidates) if candidates else {}
    stranded = [d for d in candidates if not known.get(d, False)]
    return {"virtualized": None, "identity": None, "shadows": shadows, "stranded_path": stranded}


def stranded_message(d: str) -> str:
    return "PATH names %s but it exists only in the MSIX redirect" % d


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--ensure", metavar="DIR")
    ap.add_argument("--all", action="store_true", help="include every package, not only agent hosts")
    args = ap.parse_args(argv)
    if args.ensure:
        state = ensure_real_dir(args.ensure)
        print(state)
        return 0 if state in ("real", "plain") else 3
    report = scan(hosts_only=not args.all)
    report["virtualized"] = is_virtualized()
    report["identity"] = package_identity()
    if args.json:
        print(json.dumps(report))
        return 0
    print("this process: virtualized=%s identity=%s" % (report["virtualized"], report["identity"]))
    for s in report["shadows"]:
        print("redirected: %s %s\\%s (%d file(s))" % (s["package"], s["side"], s["name"], s["files"]))
    for d in report["stranded_path"]:
        print(stranded_message(d))
    if not report["shadows"] and not report["stranded_path"]:
        print("no MSIX AppData redirect in use")
    return 0


if __name__ == "__main__":
    sys.exit(main())
