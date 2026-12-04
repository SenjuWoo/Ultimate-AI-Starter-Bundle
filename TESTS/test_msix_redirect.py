"""MSIX AppData redirect: detection, stranded-PATH report and the writer guards.

A process started by a packaged desktop app (the Claude desktop app is one) can report no
package identity and still have new top-level AppData entries redirected into
%LOCALAPPDATA%\\Packages\\<pkg>\\LocalCache. These tests pin the scanner's verdicts on a fake
tree and the guard wiring in the bundle's writers.
"""
from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load():
    spec = importlib.util.spec_from_file_location("msix_redirect", ROOT / "TOOLS" / "msix_redirect.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def put(path: Path, text: str = "x") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_scan_reports_shadows_and_stranded_path() -> None:
    m = load()
    with tempfile.TemporaryDirectory() as tmp:
        local = Path(tmp) / "Local"; roaming = Path(tmp) / "Roaming"
        cache = local / "Packages" / "App_abc" / "LocalCache"
        put(cache / "Local" / "SomeForge" / "bin" / "tool.cmd")       # stranded: real missing
        put(cache / "Local" / "Shared" / "a.txt")                      # shadow over a real folder
        put(local / "Shared" / "b.txt")
        (cache / "Local" / "EmptyDir").mkdir(parents=True)             # empty: not reported
        put(cache / "Roaming" / "Godot" / "editor_settings-4.7.tres")
        path_dirs = [str(local / "SomeForge" / "bin"), str(local / "Shared"), r"C:\Windows\System32"]
        real = {str(local / "Shared"): True, str(local / "SomeForge" / "bin"): False}
        report = m.scan(local=str(local), roaming=str(roaming), path_dirs=path_dirs,
                        real_exists=lambda paths: {p: real.get(p, False) for p in paths})
        names = {(s["package"], s["side"], s["name"]) for s in report["shadows"]}
        assert names == {("App_abc", "Local", "SomeForge"), ("App_abc", "Local", "Shared"),
                         ("App_abc", "Roaming", "Godot")}, names
        assert report["stranded_path"] == [str(local / "SomeForge" / "bin")], report["stranded_path"]
        line = m.stranded_message(report["stranded_path"][0])
        assert line.startswith("PATH names ") and line.endswith("but it exists only in the MSIX redirect")


def test_package_identity_alone_is_not_trusted() -> None:
    """The measured case: identity says unpackaged, the write still lands in the redirect."""
    m = load()
    src = (ROOT / "TOOLS" / "msix_redirect.py").read_text(encoding="utf-8")
    assert "def is_virtualized" in src and "LocalCache" in src
    assert "GetCurrentPackageFullName" in src, "identity is still reported as a secondary signal"
    with tempfile.TemporaryDirectory() as tmp:
        local = Path(tmp) / "Local"; (local / "Packages" / "App_abc" / "LocalCache" / "Local").mkdir(parents=True)
        # A plain folder tree is not virtualized: the probe must come back False and clean up.
        assert m.is_virtualized(local=str(local)) is False
        assert not [p for p in local.iterdir() if p.name.startswith("uabs-msix-probe-")]


def test_writers_and_doctor_carry_the_guard() -> None:
    common = (ROOT / "TOOLS" / "UABS-Common.ps1").read_text(encoding="utf-8-sig")
    assert "function Initialize-UabsRealAppDataDir" in common and "function Test-UabsAppDataVirtualized" in common
    state = common[common.index("function Get-UabsStateRoot"):common.index("function Refresh-ProcessPath")]
    assert "Initialize-UabsRealAppDataDir" in state, "the bundle state root is created without the guard"
    assert "Win32_Process" in common, "no route to create a real AppData folder from a virtualized process"
    gate = (ROOT / "TOOLS" / "Install-Completeness-Gate.ps1").read_text(encoding="utf-8-sig")
    assert "Join-Path (Get-UabsStateRoot) 'hooks'" in gate, "hooks root bypasses the guarded state root"
    paths = (ROOT / "TOOLS" / "app_paths.py").read_text(encoding="utf-8")
    assert "msix_redirect" in paths and "ensure_real_dir" in paths
    doctor = (ROOT / "TOOLS" / "Test-Installed-State.ps1").read_text(encoding="utf-8-sig")
    assert "msix_redirect.py" in doctor and "exists only in the MSIX redirect" in doctor
    forge_std = (ROOT / "_CANONICAL-SKILLS" / "ai-tooling-stack" / "SKILL.md").read_text(encoding="utf-8")
    assert "MSIX" in forge_std and "LocalCache" in forge_std, "the forge standard does not teach the guard"


def test_real_exists_script_survives_awkward_paths() -> None:
    """T32: ')' '&' '%' in a path must not break the batch probe run outside the container."""
    if os.name != "nt":
        return
    import subprocess
    m = load()
    with tempfile.TemporaryDirectory() as tmp:
        here = [Path(tmp) / "a (x)", Path(tmp) / "b & c", Path(tmp) / "d %PATH% e", Path(tmp) / "f) g"]
        for p in here:
            p.mkdir()
        gone = [Path(tmp) / "missing (y)", Path(tmp) / "nope)"]
        m.is_virtualized = lambda local=None: True
        # WMI reports success once the process starts, whatever the script does after.
        m._wmi_run = lambda command: subprocess.run(command, capture_output=True) is not None
        result = m.real_exists([str(p) for p in here + gone])
        for p in here:
            assert result[str(p)] is True, (p, result)
        for p in gone:
            assert result[str(p)] is False, (p, result)


def test_only_the_calling_package_can_shadow() -> None:
    """Another app's LocalCache copy is invisible to this shell and must not block the install.

    Reproducer: a shell started by Claude desktop installs a forge while Codex left a copy of
    the same top-level folder in its own cache; only Claude's redirect can hide the real one."""
    m = load()
    with tempfile.TemporaryDirectory() as tmp:
        local = Path(tmp) / "Local"; roaming = Path(tmp) / "Roaming"
        claude = local / "Packages" / "Claude_abc" / "LocalCache"
        (claude / "Local").mkdir(parents=True)
        put(local / "Packages" / "OpenAI.Codex_xyz" / "LocalCache" / "Local" / "SomeForge" / "x.txt")
        (local / "SomeForge").mkdir(parents=True)                     # the real top-level folder
        roaming.mkdir()
        target = local / "SomeForge" / "data"
        saved = {k: os.environ.get(k) for k in ("LOCALAPPDATA", "APPDATA")}
        os.environ["LOCALAPPDATA"] = str(local); os.environ["APPDATA"] = str(roaming)
        try:
            m.IS_WIN = True                                             # run the guard off Windows too
            m._VIRTUALIZED[m._norm(str(local))] = "Claude_abc"          # the probe landed in Claude's cache
            m._wmi_run = lambda command: False                          # never leave the fake tree
            assert m.shadow_of(str(target), str(local), str(roaming)) is None, "Codex's copy treated as a shadow"
            assert m.ensure_real_dir(str(target)) == "real"
            assert target.is_dir()
            put(claude / "Local" / "SomeForge" / "y.txt")               # now the caller's own redirect holds a copy
            assert m.shadow_of(str(target), str(local), str(roaming)) == str(claude / "Local" / "SomeForge")
            assert m.ensure_real_dir(str(target)) == "shadowed"
        finally:
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


def main() -> int:
    failed = 0
    tests = (test_scan_reports_shadows_and_stranded_path, test_package_identity_alone_is_not_trusted,
             test_writers_and_doctor_carry_the_guard, test_real_exists_script_survives_awkward_paths,
             test_only_the_calling_package_can_shadow)
    for fn in tests:
        try:
            fn(); print("PASS", fn.__name__)
        except Exception as exc:  # noqa: BLE001 - report every failure, then exit non-zero
            failed += 1; print("FAIL", fn.__name__, "-", exc)
    print(f"{len(tests) - failed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
