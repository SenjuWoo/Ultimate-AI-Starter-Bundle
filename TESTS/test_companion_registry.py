"""Registry contract tests: the bundle must never trust a remote manifest blindly.

Runs standalone (`python TESTS/test_companion_registry.py`) and under pytest.
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "TOOLS"))

import companion_registry as reg  # noqa: E402


def _data(**over):
    base = {
        "schema": 1,
        "owner_allowlist": ["github.com/SenjuWoo/"],
        "companions": {
            "demo": {
                "title": "Demo",
                "repo": "https://github.com/SenjuWoo/demo",
                "install": {"kind": "release_zip", "asset": "Demo-*.zip"},
                "markers": ["demo.exe"],
                "platforms": ["windows"],
            }
        },
    }
    base.update(over)
    return base


def test_real_registry_is_valid():
    data = reg.load()
    assert data["companions"], "registry is empty"
    for cid, entry in data["companions"].items():
        if entry.get("local_only"):
            assert entry["repo"] is None, cid  # a machine-local owner, never downloaded
            continue
        assert entry["repo"].startswith("https://github.com/SenjuWoo/"), cid


def test_rejects_foreign_owner():
    data = _data()
    data["companions"]["demo"]["repo"] = "https://github.com/evil/demo"
    try:
        reg.validate(data)
    except reg.RegistryError as exc:
        assert "allowlist" in str(exc)
    else:
        raise AssertionError("a foreign owner was accepted")


def test_rejects_source_only_with_asset():
    data = _data()
    data["companions"]["demo"]["install"] = {"kind": "source_only", "asset": "Demo-*.zip"}
    try:
        reg.validate(data)
    except reg.RegistryError as exc:
        assert "source_only" in str(exc)
    else:
        raise AssertionError("source_only with an asset was accepted")


def test_rejects_unknown_kind():
    data = _data()
    data["companions"]["demo"]["install"] = {"kind": "curl_bash"}
    try:
        reg.validate(data)
    except reg.RegistryError:
        pass
    else:
        raise AssertionError("unknown install kind was accepted")


def test_detects_installed_and_missing():
    with tempfile.TemporaryDirectory() as root:
        installed = os.path.join(root, "Demo")
        os.makedirs(installed)
        open(os.path.join(installed, "demo.exe"), "w").close()
        report = reg.status([root], _data())
        assert report["demo"]["state"] == "INSTALLED_UNVERIFIED", report
        assert report["demo"]["path"] == installed

        empty = tempfile.mkdtemp()
        report = reg.status([empty], _data())
        assert report["demo"]["state"] == "NOT_FOUND", report


def test_owner_pointer_resolves_the_actual_kit_root():
    with tempfile.TemporaryDirectory() as root:
        owner = os.path.join(root, "kit")
        os.makedirs(os.path.join(owner, "sandbox"))
        for marker in ("VERSION", "Install-Modkit.ps1", os.path.join("sandbox", "installed.json")):
            target = os.path.join(owner, marker)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            open(target, "w").close()
        pointer = os.path.join(root, "kit.json")
        with open(pointer, "w", encoding="utf-8") as fh:
            json.dump({"kit_root": owner}, fh)
        data = _data()
        data["companions"]["demo"]["pointer"] = pointer
        data["companions"]["demo"]["markers"] = ["VERSION", "Install-Modkit.ps1", "sandbox/installed.json"]
        report = reg.status([], data)
        assert report["demo"]["state"] == "INSTALLED_UNVERIFIED", report
        assert report["demo"]["path"] == owner


def test_partial_folder_is_discovered_not_installed():
    with tempfile.TemporaryDirectory() as root:
        partial = os.path.join(root, "demo")
        os.makedirs(partial)  # name matches, marker missing
        report = reg.status([root], _data())
        assert report["demo"]["state"] == "DISCOVERED", report


def test_registry_is_never_executed():
    """The module exposes no command runner: a registry cannot make the bundle run something."""
    source = open(os.path.join(ROOT, "TOOLS", "companion_registry.py"), encoding="utf-8").read()
    for forbidden in ("subprocess", "os.system", "os.exec", "os.spawn"):
        assert forbidden not in source, "companion_registry must not execute commands (%s)" % forbidden


def test_every_companion_declares_capabilities_and_platforms():
    data = reg.load()
    for cid, entry in data["companions"].items():
        assert entry.get("capabilities"), cid
        assert entry.get("platforms"), cid
        caps = entry["capabilities"]
        assert any(k in caps for k in ("cli", "mcp", "skills", "gui")), cid


def test_rejects_spoofed_repositories_and_escaping_markers():
    data = _data()
    data["companions"]["demo"]["repo"] = "https://github.com.evil.com/SenjuWoo/demo"
    try:
        reg.validate(data)
    except reg.RegistryError as exc:
        assert "owner" in str(exc).lower() or "repository" in str(exc).lower()
    else:
        raise AssertionError("a spoofed owner was accepted")

    data = _data()
    data["companions"]["demo"]["markers"] = ["../outside.exe"]
    try:
        reg.validate(data)
    except reg.RegistryError as exc:
        assert "escape" in str(exc).lower() or "inside" in str(exc).lower()
    else:
        raise AssertionError("an escaping marker was accepted")


def test_versioned_asset_marker_is_detected_inside_its_owner():
    with tempfile.TemporaryDirectory() as root:
        owner = os.path.join(root, "Demo")
        os.makedirs(owner)
        open(os.path.join(owner, "Demo-1.2.3-STANDALONE.exe"), "w").close()
        data = _data()
        data["companions"]["demo"]["markers"] = ["Demo-*-STANDALONE.exe"]
        report = reg.status([root], data)
        assert report["demo"]["state"] == "INSTALLED_UNVERIFIED", report


def test_recommended_pack_is_data_only_and_detectable():
    """A recommended pack is a pointer: detected, never installed or executed."""
    data = reg.load()
    entry = data["recommended"]["awesome-gamedev-agent-skills"]
    assert entry["license"] == "Apache-2.0"
    assert len(entry["pin"]) == 40
    for banned in ("install", "update", "doctor"):
        assert banned not in entry

    with tempfile.TemporaryDirectory() as tmp:
        root = os.path.join(tmp, "awesome-gamedev-agent-skills")
        os.makedirs(os.path.join(root, "router"))
        os.makedirs(os.path.join(root, "skills"))
        open(os.path.join(root, "router", "SKILL.md"), "w").close()
        open(os.path.join(root, "LICENSE"), "w").close()
        found = reg.recommended_status([tmp], data)["awesome-gamedev-agent-skills"]
        assert found["state"] == "MARKERS_FOUND", (found, "a marker hit must not claim verification")
        assert found["path"].replace("\\", "/").endswith("awesome-gamedev-agent-skills")

        missing = reg.recommended_status([os.path.join(tmp, "nowhere")], data)
        assert missing["awesome-gamedev-agent-skills"]["state"] == "NOT_FOUND"


def test_rejects_a_recommended_entry_that_could_execute():
    data = _data()
    data["recommended"] = {"pack": {"title": "p",
                                    "repo": "https://github.com/gamedev-skills/x",
                                    "pin": "19d93f97c9c1ea0f8b306e77aa81e0d3e352d3e9",
                                    "license": "Apache-2.0",
                                    "markers": ["LICENSE"],
                                    "docs": "docs/X.md",
                                    "install": {"kind": "source_only"}}}
    try:
        reg.validate(data)
    except reg.RegistryError as exc:
        assert "must not declare" in str(exc)
    else:
        raise AssertionError("an executable recommended entry was accepted")

def test_owner_one_level_deeper_is_found_and_a_decoy_is_not():
    """People keep tools in a sub-folder ("Tools/Ai tools"), so a bounded two-level
    search is the difference between "not installed" and the truth."""
    with tempfile.TemporaryDirectory() as root:
        deep = os.path.join(root, "tools", "games", "Demo")
        os.makedirs(deep)
        open(os.path.join(deep, "demo.exe"), "w").close()
        decoy = os.path.join(root, "demo")
        os.makedirs(decoy)  # right name, no marker: not an install
        report = reg.status([root], _data())
        assert report["demo"]["state"] == "INSTALLED_UNVERIFIED", report
        assert report["demo"]["path"] == deep, report


def test_owner_folder_named_after_the_owner_but_empty_is_partial():
    with tempfile.TemporaryDirectory() as root:
        half = os.path.join(root, "Demo")
        os.makedirs(half)
        report = reg.status([root], _data())
        assert report["demo"]["state"] in ("DISCOVERED", "NOT_FOUND"), report


def test_ambiguous_owners_need_a_valid_explicit_pointer():
    from unittest.mock import patch
    with tempfile.TemporaryDirectory() as root:
        owners = [os.path.join(root, group, "Demo") for group in ("live", "archive")]
        for owner in owners:
            os.makedirs(owner)
            open(os.path.join(owner, "demo.exe"), "w").close()
        data = _data()
        data["companions"]["demo"]["root_env"] = "UABS_TEST_DEMO_ROOT"
        with patch.dict(os.environ, {"UABS_TEST_DEMO_ROOT": os.path.join(root, "gone")}):
            row = reg.status([root], data)["demo"]
            assert row["state"] == "AMBIGUOUS" and row["path"] is None, row
        with patch.dict(os.environ, {"UABS_TEST_DEMO_ROOT": owners[0]}):
            row = reg.status([root], data)["demo"]
            assert row["path"] == owners[0] and row["source"] == "environment", row


def test_discovery_does_not_scan_dependencies_or_count_overlapping_roots_twice():
    with tempfile.TemporaryDirectory() as root:
        owner = os.path.join(root, "Demo")
        ignored = os.path.join(root, "node_modules", "Demo")
        for path in (owner, ignored):
            os.makedirs(path)
            open(os.path.join(path, "demo.exe"), "w").close()
        row = reg.status([root, owner], _data())["demo"]
        assert row["state"] == "INSTALLED_UNVERIFIED" and row["candidates"] == [owner], row


# Folder names an owner really lives under: '!' breaks cmd delayed expansion, the
# space and parentheses break unquoted shells, and the accent breaks byte-wise code.
AWKWARD = "!Sky tools (x) \u00e9"


def _owner(parent, name="Demo", checkout=False):
    owner = os.path.join(parent, name)
    os.makedirs(owner)
    open(os.path.join(owner, "demo.exe"), "w").close()
    if checkout:
        os.makedirs(os.path.join(owner, ".git"))
    return owner


def test_checkout_plus_runtime_is_one_owner_not_an_ambiguity():
    with tempfile.TemporaryDirectory() as root:
        source = _owner(os.path.join(root, AWKWARD), checkout=True)
        runtime = _owner(os.path.join(root, "installed"))
        row = reg.status([root], _data())["demo"]
        assert row["state"] == "INSTALLED_UNVERIFIED" and row["path"] == runtime, row
        assert row["source_path"] == source, row


def test_two_checkouts_without_a_runtime_stay_ambiguous():
    with tempfile.TemporaryDirectory() as root:
        first = _owner(os.path.join(root, "a"), checkout=True)
        second = _owner(os.path.join(root, "b"), checkout=True)
        row = reg.status([root], _data())["demo"]
        assert row["state"] == "AMBIGUOUS" and row["path"] is None, row
        assert row["source_path"] is None and sorted(row["source_candidates"]) == [first, second], row


def test_moved_source_is_found_at_its_new_awkward_path():
    """The source follows the folder: no record of the old location is consulted."""
    import shutil
    with tempfile.TemporaryDirectory() as root:
        old = _owner(os.path.join(root, "general tools"), checkout=True)
        new_parent = os.path.join(root, AWKWARD)
        os.makedirs(new_parent)
        moved = shutil.move(old, os.path.join(new_parent, "Demo"))
        row = reg.status([root], _data())["demo"]
        assert row["path"] == moved and row["source_path"] == moved, row


def test_doctor_command_is_argv_with_the_owner_interpreter():
    with tempfile.TemporaryDirectory() as root:
        owner = _owner(os.path.join(root, AWKWARD))
        scripts = os.path.join(owner, ".venv", "Scripts")
        os.makedirs(scripts)
        open(os.path.join(scripts, "python.exe"), "w").close()
        entry = dict(_data()["companions"]["demo"], doctor={"entrypoint": ["python", "-m", "demo", "doctor"]})
        plan = reg.doctor_command(entry, owner)
        assert plan["cwd"] == owner and plan["argv"][1:] == ["-m", "demo", "doctor"], plan
        assert plan["argv"][0] == os.path.join(scripts, "python.exe"), plan
        assert reg.doctor_command(_data()["companions"]["demo"], owner) is None
        assert reg.doctor_command(entry, None) is None


def test_awkward_owner_path_survives_a_real_process_boundary():
    """argv plus cwd must reach a child process byte-for-byte, with no shell in between."""
    import subprocess
    with tempfile.TemporaryDirectory() as root:
        owner = _owner(os.path.join(root, AWKWARD))
        with open(os.path.join(owner, "doctor.py"), "w", encoding="utf-8") as fh:
            fh.write("import os, sys\nsys.stdout.buffer.write(os.getcwd().encode('utf-8'))\n")
        entry = dict(_data()["companions"]["demo"], doctor={"entrypoint": ["python", "doctor.py"]})
        plan = reg.doctor_command(entry, owner)
        argv = [sys.executable] + plan["argv"][1:]
        done = subprocess.run(argv, cwd=plan["cwd"], capture_output=True, timeout=60)
        assert done.returncode == 0, done.stderr
        assert os.path.normcase(done.stdout.decode("utf-8")) == os.path.normcase(os.path.realpath(owner)) \
            or os.path.normcase(done.stdout.decode("utf-8")) == os.path.normcase(owner), done.stdout


def test_print_doctor_handles_an_owner_that_declares_none():
    """An owner without a doctor is written as null or as a null entrypoint; neither may crash."""
    import contextlib
    import io
    from unittest.mock import patch
    for shape in (None, {"entrypoint": None}):
        data = _data()
        data["companions"]["demo"]["doctor"] = shape
        for flags in ([], ["--json"]):
            out = io.StringIO()
            with patch.object(reg, "load", lambda data=data: data), contextlib.redirect_stdout(out):
                assert reg.main(["--print-doctor", "demo"] + flags) == 0
            assert ("no doctor declared" in out.getvalue()) or ('"argv": null' in out.getvalue()), out.getvalue()



def test_a_github_download_zip_folder_is_still_the_owner():
    """`Download ZIP` names the folder <repo>-main; that must not hide an installed pack."""
    assert reg._folder_key("awesome-gamedev-agent-skills-main") == reg._norm("awesome-gamedev-agent-skills")
    assert reg._folder_key("Roblox-Forge-master") == reg._norm("Roblox-Forge")
    assert reg._folder_key("mainframe") == "mainframe", "only a trailing -main suffix is dropped"
    # A checkout cloned into a folder with a space instead of the repo's dash is the same owner.
    assert reg._folder_key("Cyberpunk Forge") in reg.owner_names(reg.load()["companions"]["cyberpunk-forge"])
    data = _data()
    data["recommended"] = {"pack": {"title": "Pack", "repo": "https://github.com/gamedev-skills/awesome-pack",
                                    "pin": "c6ca6c41c839b68319ffc08430b99ab768debc32", "license": "Apache-2.0",
                                    "markers": ["router/SKILL.md"], "docs": "docs/X.md"}}
    reg.validate(data)
    with tempfile.TemporaryDirectory() as tmp:
        root = os.path.join(tmp, "awesome-pack-main")
        os.makedirs(os.path.join(root, "router"))
        open(os.path.join(root, "router", "SKILL.md"), "w").close()
        found = reg.recommended_status([tmp], data)
        assert found["pack"]["state"] == "MARKERS_FOUND", found


def _forge(tmp, folder="Demo-Forge", manifest=None, git=False):
    root = os.path.join(tmp, folder)
    os.makedirs(os.path.join(root, "src"))
    open(os.path.join(root, "demo.cmd"), "w").close()
    if git:
        os.makedirs(os.path.join(root, ".git"))
    if manifest is not None:
        with open(os.path.join(root, reg.MANIFEST), "w", encoding="utf-8") as fh:
            json.dump(manifest, fh)
    return root


def _manifest(**over):
    entry = {"title": "Demo Forge", "repo": "https://github.com/SenjuWoo/Demo-Forge",
             "install": {"kind": "source_only", "asset": None, "entrypoint": "Install.ps1"},
             "markers": ["demo.cmd", "src"], "platforms": ["windows"],
             "doctor": {"entrypoint": ["python", "-m", "demoforge", "doctor"]},
             "launch": [{"name": "demoforge", "launcher": "demo.cmd"}]}
    entry.update(over)
    return {"schema": 1, "id": "demo-forge", "entry": entry}


def test_extra_roots_reach_self_registration_and_json_reports_it():
    """--roots feeds the manifest merge, not only detection, and --json carries
    self_registered/local_skipped, so a forge can be verified before TOOL-ROOTS
    names its folder."""
    import contextlib
    import io
    from unittest.mock import patch
    with tempfile.TemporaryDirectory() as tmp:
        root = _forge(tmp, folder="Roots-Probe-Forge", manifest={
            "schema": 1, "id": "roots-probe-forge",
            "entry": dict(_manifest()["entry"], title="Roots Probe Forge",
                          repo="https://github.com/SenjuWoo/Roots-Probe-Forge",
                          launch=[{"name": "rootsprobeforge", "launcher": "demo.cmd"}])})
        out = io.StringIO()
        with patch.dict(os.environ, {"UABS_NO_LOCAL_COMPANIONS": ""}), contextlib.redirect_stdout(out):
            assert reg.main(["--roots", tmp, "--verify", "--json"]) == 0
        doc = json.loads(out.getvalue())
        assert doc["self_registered"].get("roots-probe-forge") == root, doc.get("local_skipped")
        assert "roots-probe-forge" in doc["companions"]
        assert isinstance(doc["local_skipped"], list)


def test_a_forge_registers_itself_without_a_bundle_release():
    """A forge that ships uabs-companion.json is detected, launchable and doctored
    with no row in the bundle's own registry."""
    with tempfile.TemporaryDirectory() as tmp:
        root = _forge(tmp, manifest=_manifest())
        data = reg.merge_local(_data(), [tmp])
        assert "demo-forge" in data["companions"], data.get("local_skipped")
        assert data["self_registered"]["demo-forge"] == root
        report = reg.status([tmp], data)
        assert report["demo-forge"]["state"] == "INSTALLED_UNVERIFIED", report["demo-forge"]
        assert reg.doctor_command(data["companions"]["demo-forge"], root)["argv"][1:] == ["-m", "demoforge", "doctor"]


def test_a_hand_written_shorthand_manifest_still_registers():
    """2026-11-24: GTA-Forge wrote `repository`, `install` as a sentence, `doctor`
    as a bare command and `launchers` as file names, with no title. The bundle
    rejected it ("missing title") and its command never reached the machine map.
    The shape adapts; the trust rules do not."""
    shorthand = {"schema": 1, "id": "demo-forge", "entry": {
        "repository": "https://github.com/SenjuWoo/Demo-Forge",
        "install": "Install.ps1 (venv + launcher on PATH + skill)",
        "markers": ["demo.cmd", "src"], "doctor": ["demoforge", "doctor"],
        "launchers": ["demo.cmd", "START-HERE.bat"], "capabilities": ["demoforge", "capabilities"],
        "platforms": ["windows"]}}
    with tempfile.TemporaryDirectory() as tmp:
        root = _forge(tmp, manifest=shorthand)
        os.makedirs(os.path.join(root, "src", "demoforge"))
        open(os.path.join(root, "src", "demoforge", "__main__.py"), "w").close()
        data = reg.merge_local(_data(), [tmp])
        assert data["self_registered"].get("demo-forge") == root, data["local_skipped"]
        entry = data["companions"]["demo-forge"]
        assert entry["install"] == {"kind": "owner_installer", "entrypoint": "Install.ps1",
                                    "note": "Install.ps1 (venv + launcher on PATH + skill)"}
        assert entry["launch"] == [{"name": "demo", "launcher": "demo.cmd"}], "START-HERE must never become a command"
        assert reg.doctor_command(entry, root)["argv"][1:] == ["-m", "demoforge", "doctor"]
    with tempfile.TemporaryDirectory() as tmp:
        _forge(tmp, manifest=dict(shorthand, entry=dict(shorthand["entry"], repository="https://github.com/evil/Demo-Forge")))
        data = reg.merge_local(_data(), [tmp])
        assert "demo-forge" not in data["companions"], "shorthand bypassed the owner allowlist"


def test_a_local_only_forge_without_a_repository_registers():
    """2026-12-04: a source_only forge with no GitHub repository yet (repo null) was skipped
    ("repo must be https://github.com/..."), so it never got a by-name command. It is found in
    the user's own roots and never downloaded; it registers, but cannot claim a bundled id."""
    with tempfile.TemporaryDirectory() as tmp:
        root = _forge(tmp, manifest=_manifest(repo=None))
        data = reg.merge_local(_data(), [tmp])
        assert data["self_registered"].get("demo-forge") == root, data["local_skipped"]
        assert data["companions"]["demo-forge"]["local_only"] is True
        assert reg.status([tmp], data)["demo-forge"]["state"] == "INSTALLED_UNVERIFIED"
    with tempfile.TemporaryDirectory() as tmp:
        # 2026-12-29: miforge sits in "Mugen Ikemen Character Forge", so no folder name matched
        # and it never got a launcher.
        root = _forge(tmp, folder="Some Other Name", manifest=_manifest(repo=None))
        row = reg.status([tmp], reg.merge_local(_data(), [tmp]))["demo-forge"]
        assert (row["state"], row["path"], row["source"]) == ("INSTALLED_UNVERIFIED", root, "self-registered"), row
    with tempfile.TemporaryDirectory() as tmp:
        _forge(tmp, manifest=_manifest(repo=None, install={"kind": "release_zip", "asset": "x.zip"}))
        assert "demo-forge" not in reg.merge_local(_data(), [tmp])["companions"], "only source_only may omit the repo"
    with tempfile.TemporaryDirectory() as tmp:
        _forge(tmp, folder="Demo", manifest=dict(_manifest(repo=None, title="Demo"), id="demo"))
        data = reg.merge_local(_data(), [tmp])
        assert data["companions"]["demo"].get("local_only") is None, "a local-only manifest took a bundled id"


def test_a_doctor_named_by_launcher_file_registers():
    """2026-12-07: miforge declares doctor ["miforge.cmd", "doctor", "--json"] - the
    launcher FILE, while its command name is `miforge`. The registry only accepted
    the command name, so the owner was skipped ("doctor interpreter is not allowed")
    and invisible. Both spellings now normalize to the command name."""
    for doctor, tail in (({"entrypoint": ["demo.cmd", "doctor", "--json"]}, ["doctor", "--json"]),
                         (["demo.cmd", "doctor"], ["doctor"])):
        with tempfile.TemporaryDirectory() as tmp:
            root = _forge(tmp, manifest=_manifest(repo=None, doctor=doctor))
            data = reg.merge_local(_data(), [tmp])
            assert data["self_registered"].get("demo-forge") == root, data["local_skipped"]
            entry = data["companions"]["demo-forge"]
            assert entry["doctor"]["entrypoint"][0] == "demoforge", entry["doctor"]
            argv = reg.doctor_command(entry, root)["argv"]
            assert argv[0].endswith("demo.cmd") and argv[1:] == tail, argv
    # A local-only owner has no repository to name its folder after: a descriptive
    # folder ("Mugen Ikemen Character Forge" for id miforge) must not skip it.
    with tempfile.TemporaryDirectory() as tmp:
        root = _forge(tmp, folder="Mugen Ikemen Character Forge",
                      manifest=_manifest(repo=None, doctor={"entrypoint": ["demo.cmd", "doctor", "--json"]}))
        data = reg.merge_local(_data(), [tmp])
        assert data["self_registered"].get("demo-forge") == root, data["local_skipped"]


def test_a_self_registered_forge_must_be_an_allowlisted_owner_in_its_own_folder():
    with tempfile.TemporaryDirectory() as tmp:
        _forge(tmp, manifest=_manifest(repo="https://github.com/evil/Demo-Forge"))
        data = reg.merge_local(_data(), [tmp])
        assert "demo-forge" not in data["companions"]
        assert any("allowlist" in line for line in data["local_skipped"]), data["local_skipped"]
    with tempfile.TemporaryDirectory() as tmp:
        # The manifest copied into a folder that is not this owner's: a backup, another tool.
        _forge(tmp, folder="Some-Backup", manifest=_manifest())
        data = reg.merge_local(_data(), [tmp])
        assert "demo-forge" not in data["companions"]
        assert any("folder" in line for line in data["local_skipped"]), data["local_skipped"]


def test_a_manifest_cannot_take_an_id_or_a_command_from_another_owner():
    base = _data()
    base["companions"]["demo"]["launch"] = [{"name": "demoforge", "launcher": "demo.exe"}]
    with tempfile.TemporaryDirectory() as tmp:
        _forge(tmp, manifest=_manifest())
        data = reg.merge_local(base, [tmp])
        assert "demo-forge" not in data["companions"], "a taken launch name was accepted"
        assert any("demoforge" in line for line in data["local_skipped"]), data["local_skipped"]
    with tempfile.TemporaryDirectory() as tmp:
        hijack = _manifest()
        hijack["id"] = "demo"                      # the built-in id, but another repository
        _forge(tmp, manifest=hijack)
        data = reg.merge_local(_data(), [tmp])
        assert data["companions"]["demo"]["repo"].endswith("/demo"), "a manifest replaced another repository's entry"
        assert data["local_skipped"], "the refused takeover was not reported"


def test_the_owner_manifest_is_fresher_than_the_bundled_row():
    """Same id, same repository: the forge's own description wins, so a forge
    release does not need a bundle release to change its doctor or launchers."""
    base = _data()
    base["companions"]["demo-forge"] = dict(_manifest()["entry"], notes="old notes",
                                            launch=[{"name": "demoforge", "launcher": "old.cmd"}])
    with tempfile.TemporaryDirectory() as tmp:
        _forge(tmp, manifest=_manifest(notes="new notes"))
        data = reg.merge_local(base, [tmp])
        assert data["companions"]["demo-forge"]["notes"] == "new notes"
        assert data["companions"]["demo-forge"]["launch"][0]["launcher"] == "demo.cmd"
    # Nothing is written back into the caller's registry.
    assert base["companions"]["demo-forge"]["notes"] == "old notes"


def test_a_broken_manifest_is_reported_not_fatal():
    with tempfile.TemporaryDirectory() as tmp:
        root = _forge(tmp)
        with open(os.path.join(root, reg.MANIFEST), "w", encoding="utf-8") as fh:
            fh.write("{not json")
        data = reg.merge_local(_data(), [tmp])
        assert list(data["companions"]) == ["demo"]
        assert any(reg.MANIFEST in line for line in data["local_skipped"]), data["local_skipped"]


def test_directory_index_reports_truncation():
    """T32: hitting the folder cap is reported, not silent; the default cap is unchanged."""
    import contextlib
    import io
    assert reg.DIRECTORY_CAP == 5000
    with tempfile.TemporaryDirectory() as root:
        for n in range(6):
            os.makedirs(os.path.join(root, "d%d" % n))
        saved = reg.DIRECTORY_CAP
        reg.DIRECTORY_CAP = 3
        reg._INDEX_CACHE.clear()
        err = io.StringIO()
        try:
            with contextlib.redirect_stderr(err):
                found = reg.directory_index([root])
        finally:
            reg.DIRECTORY_CAP = saved
            reg._INDEX_CACHE.clear()
        assert len(found) == 3, found
        assert reg.index_truncated([root])
        assert "stopped at 3" in err.getvalue(), err.getvalue()


def test_one_launcher_listed_in_several_forms_is_one_command():
    """Minecraft Forge 1.10 lists `launchers: [Minecraft-Forge.ps1, Minecraft-Forge.cmd]`;
    both normalised to the name `minecraft-forge` and the manifest was refused as
    "declared twice". The form present in the folder wins, then .cmd over .ps1."""
    entry = {"launchers": ["Demo-Forge.ps1", "Demo-Forge.cmd", "demo-forge.py"]}
    assert reg.normalize_entry("demo-forge", entry)["launch"] == [
        {"name": "demo-forge", "launcher": "Demo-Forge.cmd"}]
    with tempfile.TemporaryDirectory() as tmp:
        root = _forge(tmp)
        open(os.path.join(root, "Demo-Forge.ps1"), "w").close()   # a checkout ships only the script
        assert reg.normalize_entry("demo-forge", entry, root)["launch"] == [
            {"name": "demo-forge", "launcher": "Demo-Forge.ps1"}]
        open(os.path.join(root, "Demo-Forge.cmd"), "w").close()   # the install adds the batch file
        assert reg.normalize_entry("demo-forge", entry, root)["launch"] == [
            {"name": "demo-forge", "launcher": "Demo-Forge.cmd"}]
        manifest = {"schema": 1, "id": "demo-forge", "entry": {
            "repository": "https://github.com/SenjuWoo/Demo-Forge", "install": "see README",
            "markers": ["demo.cmd"], "doctor": ["python", "-m", "demoforge", "doctor"],
            "launchers": ["Demo-Forge.ps1", "Demo-Forge.cmd"], "platforms": ["windows"]}}
        with open(os.path.join(root, reg.MANIFEST), "w", encoding="utf-8") as fh:
            json.dump(manifest, fh)
        data = reg.merge_local(_data(), [tmp])
        assert data["self_registered"].get("demo-forge") == root, data["local_skipped"]


def test_a_doctor_may_be_the_forge_own_launcher_and_runs_from_an_awkward_path():
    """AssetForge declares `doctor: ["assetforge", "doctor", "--json"]`; the registry
    refused it ("doctor interpreter is not allowed"). Its own launcher name is
    allowed and resolved inside the owner; any other program stays refused."""
    import subprocess
    entry = dict(_manifest()["entry"], doctor={"entrypoint": ["demoforge", "doctor", "--json"]})
    reg.validate(_data(companions={"demo-forge": entry}))
    for argv in (["cmd.exe", "/c", "doctor"], ["otherforge", "doctor"], ["C:/Windows/notepad.exe"]):
        try:
            reg.validate(_data(companions={"demo-forge": dict(entry, doctor={"entrypoint": argv})}))
        except reg.RegistryError as exc:
            assert "interpreter" in str(exc), exc
        else:
            raise AssertionError("an arbitrary doctor program was accepted: %r" % argv)
    with tempfile.TemporaryDirectory() as tmp:
        root = _forge(tmp, folder=os.path.join(AWKWARD, "Demo-Forge"))
        with open(os.path.join(root, "demo.cmd"), "w", encoding="ascii", newline="\r\n") as fh:
            fh.write("@echo off\necho ran:%~1:%~2:%CD%\nexit /b 3\n")
        plan = reg.doctor_command(entry, root)
        assert plan["argv"] == [os.path.join(root, "demo.cmd"), "doctor", "--json"], plan
        if os.name == "nt":
            done = subprocess.run(plan["argv"], cwd=plan["cwd"], capture_output=True, timeout=60)
            assert done.returncode == 3, done
            out = done.stdout.decode("utf-8", "replace").strip()
            assert out.startswith("ran:doctor:--json:"), out
        # Shorthand: the forge's own launcher wins over a module of that name
        # (lesson 2026-12-15: `python -m wpforge` from a src-layout root without a
        # venv failed with ModuleNotFoundError; the launcher sets up its env).
        shorthand = {"launchers": ["demo.cmd"], "doctor": ["demo", "doctor"]}
        assert reg.normalize_entry("demo-forge", shorthand, root)["doctor"] == {"entrypoint": ["demo", "doctor"]}
        os.makedirs(os.path.join(root, "src", "demo"))
        open(os.path.join(root, "src", "demo", "__main__.py"), "w").close()
        assert reg.normalize_entry("demo-forge", shorthand, root)["doctor"] == {"entrypoint": ["demo", "doctor"]}
        # With no launcher of that name the module form is still used.
        bare = {"doctor": ["demo", "doctor"]}
        assert reg.normalize_entry("demo-forge", bare, root)["doctor"] == {
            "entrypoint": ["python", "-m", "demo", "doctor"]}
        ps1 = dict(entry, launch=[{"name": "demoforge", "launcher": "tools/demo.ps1"}])
        plan = reg.doctor_command(ps1, root)
        assert plan["argv"][:5] == ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File"], plan
        assert plan["argv"][5:] == [os.path.join(root, "tools", "demo.ps1"), "doctor", "--json"], plan


def test_system_roots_cannot_exhaust_the_budget_before_a_named_root():
    """F5: AppData\\Local alone holds about 9,400 folders and ate the whole cap. The
    named roots walk first on their own budget; the cut names the root it stopped in."""
    import contextlib
    import io
    from unittest.mock import patch
    with tempfile.TemporaryDirectory() as tmp:
        wide = os.path.join(tmp, "profile")
        for n in range(8):
            os.makedirs(os.path.join(wide, "app%d" % n, "sub"))
        named = os.path.join(tmp, "tools")
        owner = os.path.join(named, "deep", "Demo")
        os.makedirs(owner)
        open(os.path.join(owner, "demo.exe"), "w").close()
        saved = reg.DIRECTORY_CAP
        reg.DIRECTORY_CAP = 4
        reg._INDEX_CACHE.clear()
        err = io.StringIO()
        try:
            with patch.object(reg, "SYSTEM_ROOTS", (wide,)), contextlib.redirect_stderr(err):
                # The profile folder listed first, as DEFAULT_ROOTS used to be ordered.
                row = reg.status([wide, named], _data())["demo"]
                cut = reg.index_cut([wide, named])
        finally:
            reg.DIRECTORY_CAP = saved
            reg._INDEX_CACHE.clear()
        assert row["path"] == owner, row
        assert cut == [wide], cut
        # A cut whole-profile folder is reported through index_cut() and the JSON
        # warning; stderr stays quiet, since every real machine is over that budget.
        assert err.getvalue() == "", err.getvalue()


def test_print_manifest_round_trips():
    import contextlib
    import io
    data = reg.load(local=False)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        assert reg.main(["--print-manifest", "roblox-forge"]) == 0
    doc = json.loads(out.getvalue())
    assert doc["schema"] == 1 and doc["id"] == "roblox-forge"
    assert doc["entry"]["repo"] == data["companions"]["roblox-forge"]["repo"]


def test_test_and_release_folders_are_not_walked():
    """Backroom-Forge\\tests_out\\rel025 (a release extract) was walked and its manifest
    reported as skipped; test, test-output, release and staging folders hold copies."""
    for junk in ("tests_out", "tests", "release", "staging"):
        with tempfile.TemporaryDirectory() as root:
            owner = _owner(root)
            _owner(os.path.join(root, junk, "rel025"))  # a second copy of the owner, two levels down
            found = reg._directory_index([root])[0]
            assert not [p for p in found if junk in p.split(os.sep)], (junk, found)
            row = reg.status([root], _data())["demo"]
            assert row["state"] == "INSTALLED_UNVERIFIED" and row["path"] == owner, (junk, row)


def test_a_src_layout_module_doctor_gets_its_import_path():
    """`python -m pkg` from the root of a src-layout owner without a venv: src goes on PYTHONPATH."""
    with tempfile.TemporaryDirectory() as tmp:
        root = _forge(tmp)
        os.makedirs(os.path.join(root, "src", "demoforge"))
        entry = _manifest()["entry"]
        plan = reg.doctor_command(entry, root)
        assert plan["argv"][1:] == ["-m", "demoforge", "doctor"], plan
        assert plan["env"] == {"PYTHONPATH": os.path.join(root, "src")}, plan
        # cwd src (rimworld-forge declares it) imports the package already: no env.
        plan = reg.doctor_command(dict(entry, doctor={"entrypoint": ["python", "-m", "demoforge"], "cwd": "src"}), root)
        assert "env" not in plan and plan["cwd"] == os.path.join(root, "src"), plan


def test_verify_names_the_evidence_that_would_verify_an_owner():
    with tempfile.TemporaryDirectory() as root:
        _owner(root)
        data = _data()
        row = reg.status([root], data)["demo"]
        assert row["evidence"] == "markers-only" and "no doctor declared" in row["verify_with"], row
        data["companions"]["demo"]["doctor"] = {"entrypoint": ["python", "tools/doctor.py", "--json"]}
        row = reg.status([root], data)["demo"]
        assert row["verify_with"].startswith("exit 0 from: python tools/doctor.py --json"), row
        assert "companion_doctor.py demo" in row["verify_with"], row


def test_git_or_source_zip_install_kind_normalizes():
    """Shorthand install.kind 'git_or_source_zip' maps to source_zip (with asset) or source_only."""
    with tempfile.TemporaryDirectory() as tmp:
        manifest = _manifest(install={"kind": "git_or_source_zip", "entrypoint": None, "note": "git or zip"})
        root = _forge(tmp, manifest=manifest)
        data = reg.merge_local(_data(), [tmp])
        assert data["self_registered"].get("demo-forge") == root, data["local_skipped"]
        assert data["companions"]["demo-forge"]["install"]["kind"] == "source_only"
    with tempfile.TemporaryDirectory() as tmp:
        manifest = _manifest(install={"kind": "git_or_source_zip", "asset": "Demo-*.zip", "entrypoint": None})
        root = _forge(tmp, manifest=manifest)
        data = reg.merge_local(_data(), [tmp])
        assert data["self_registered"].get("demo-forge") == root, data["local_skipped"]
        assert data["companions"]["demo-forge"]["install"]["kind"] == "source_zip"
    with tempfile.TemporaryDirectory() as tmp:
        manifest = _manifest(repo="https://github.com/evil/Demo-Forge", install={"kind": "git_or_source_zip"})
        _forge(tmp, manifest=manifest)
        data = reg.merge_local(_data(), [tmp])
        assert "demo-forge" not in data["companions"]


def test_companion_doctor_runs_only_found_owners_and_reports_a_failure():
    import subprocess
    import companion_doctor
    with tempfile.TemporaryDirectory() as root:
        owner = _owner(root)
        data = _data()
        data["companions"]["demo"]["doctor"] = {"entrypoint": ["python", "-m", "demo", "doctor"]}
        data["companions"]["ghost"] = dict(data["companions"]["demo"], repo="https://github.com/SenjuWoo/ghost",
                                           title="Ghost", markers=["ghost.exe"])
        calls = []

        def fake(argv, **kw):
            calls.append((argv, kw["cwd"], kw["env"].get("UABS_AGENT")))
            return subprocess.CompletedProcess(argv, 3, b"", b"ModuleNotFoundError: No module named 'demo'")

        rows = companion_doctor.check(data, [root], runner=fake)
        assert rows["ghost"] == {"result": "skipped", "why": "not found on this machine"}, rows
        assert rows["demo"]["result"] == "defect" and rows["demo"]["exit"] == 3, rows
        assert "ModuleNotFoundError" in rows["demo"]["tail"], rows
        assert len(calls) == 1 and calls[0][1] == owner and calls[0][2], calls
        ok = lambda argv, **kw: subprocess.CompletedProcess(argv, 0, b"{}", b"")
        assert companion_doctor.check(data, [root], ["demo"], runner=ok)["demo"]["result"] == "pass"
        assert companion_doctor.check(data, [root], ["nope"], runner=ok) == {"nope": {"result": "unknown-id"}}


if __name__ == "__main__":
    failures = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("ok  ", name)
            except Exception as exc:
                failures += 1
                print("FAIL", name, "->", exc)
    print("\n%d failed" % failures)
    sys.exit(1 if failures else 0)
