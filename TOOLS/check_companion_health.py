#!/usr/bin/env python3
"""Check companion forge skill drift and smoke-test registered forge MCP servers.

Read-only diagnostic invoked by TOOLS/Test-Installed-State.ps1 and standalone:
    python TOOLS/check_companion_health.py --json
    python TOOLS/check_companion_health.py --skip-mcp --json
    python TOOLS/check_companion_health.py --timeout 10 --json

1. Companion SKILL.md drift: for every detected companion forge on disk (except
   skyrim-forge, whose own Install-Skyrim-Pack.ps1 -Check covers it), compare
   SHA-256 of source SKILL.md files under skills/ or skill/ against installed
   copies in each provider's skills directory.
2. Registered forge MCP smoke: scan machine-wide, known project-scoped, and
   Hermes profile MCP configs for enabled stdio entries pointing into a
   detected companion forge root (excluding skyrim-forge/housecarl, which have
   dedicated checks). Run a bounded newline-delimited JSON-RPC initialize +
   tools/list probe using TOOLS/mcp_handshake.py.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import companion_registry  # noqa: E402
import mcp_handshake  # noqa: E402

try:
    import tomllib  # Python 3.11+
except ImportError:  # pragma: no cover
    tomllib = None

try:
    import yaml  # type: ignore
except ImportError:  # pragma: no cover
    yaml = None

SKIP_SKILL_OWNERS = {"skyrim-forge"}
SKIP_MCP_IDS = {"skyrim-forge", "housecarl", "toolbox", "context7", "headroom"}


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _default_provider_skill_dirs() -> dict[str, Path]:
    home = Path.home()
    local = Path(os.environ.get("LOCALAPPDATA") or (home / "AppData" / "Local"))
    hermes_home = Path(os.environ.get("HERMES_HOME") or (local / "hermes"))
    # Resolve true Hermes home root if HERMES_HOME points to profiles/<name>.
    if hermes_home.parent.name.lower() == "profiles":
        hermes_home = hermes_home.parent.parent
    return {
        "Claude": Path(os.environ.get("CLAUDE_CONFIG_DIR") or (home / ".claude")) / "skills",
        "Codex": home / ".agents" / "skills",
        "Grok": Path(os.environ.get("GROK_HOME") or (home / ".grok")) / "skills",
        "GrokBot": Path(os.environ.get("GROKBOT_HOME") or (home / ".grokbot")) / "workspace" / ".agents" / "skills",
        "Kimi": Path(os.environ.get("KIMI_CODE_HOME") or (home / ".kimi-code")) / "skills",
        "Hermes": hermes_home / "skills",
        "Antigravity": home / ".gemini" / "config" / "skills",
    }


def _find_forge_skills(forge_root: Path) -> list[tuple[str, Path]]:
    found: dict[str, Path] = {}
    for sub in ("skills", "skill"):
        base = forge_root / sub
        if not base.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames if d not in {".git", "node_modules", "__pycache__", ".venv"})
            if "SKILL.md" in filenames:
                p = Path(dirpath) / "SKILL.md"
                name = p.parent.name
                found.setdefault(name, p)
    return sorted(found.items())


def check_skill_drift(
    companion_paths: dict[str, Path],
    provider_skill_dirs: dict[str, Path],
) -> list[dict]:
    """Compare source SKILL.md hashes against installed copies across providers."""
    drift: list[dict] = []
    for cid, root in sorted(companion_paths.items()):
        if cid in SKIP_SKILL_OWNERS or not root.is_dir():
            continue
        for skill_name, src_path in _find_forge_skills(root):
            try:
                src_hash = _sha256_file(src_path)
            except OSError:
                continue
            for provider, skills_dir in sorted(provider_skill_dirs.items()):
                dst_path = skills_dir / skill_name / "SKILL.md"
                if not dst_path.is_file():
                    continue
                try:
                    dst_hash = _sha256_file(dst_path)
                except OSError:
                    continue
                if dst_hash != src_hash:
                    drift.append(
                        {
                            "companion": cid,
                            "skill": skill_name,
                            "provider": provider,
                            "source": str(src_path),
                            "installed": str(dst_path),
                            "source_sha256": src_hash[:12],
                            "installed_sha256": dst_hash[:12],
                        }
                    )
    return drift


def _norm_path(value: str) -> str:
    return os.path.normcase(os.path.normpath(os.path.expandvars(value))).rstrip("\\/")


def _entry_matches_companion(command: str, args: list[str], companion_roots: dict[str, str]) -> str | None:
    haystack = " ".join([command] + args).replace("/", "\\").lower()
    for cid, norm_root in companion_roots.items():
        if not norm_root or cid in SKIP_MCP_IDS:
            continue
        if norm_root.lower() in haystack:
            return cid
    return None


def _collect_json_servers(config_path: Path, provider: str, section: str = "mcpServers") -> list[dict]:
    if not config_path.is_file():
        return []
    try:
        data = json.loads(config_path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return []
    out: list[dict] = []
    containers = [(provider, data.get(section))]
    if provider == "Claude" and isinstance(data.get("projects"), dict):
        for proj_path, proj_cfg in data["projects"].items():
            if isinstance(proj_cfg, dict) and isinstance(proj_cfg.get(section), dict):
                containers.append((f"Claude:{Path(proj_path).name}", proj_cfg[section]))
    for label, mapping in containers:
        if not isinstance(mapping, dict):
            continue
        for name, spec in mapping.items():
            if not isinstance(spec, dict):
                continue
            if spec.get("enabled") is False or spec.get("disabled") is True:
                continue
            cmd = spec.get("command")
            if not isinstance(cmd, str) or not cmd.strip():
                continue
            args = [str(a) for a in (spec.get("args") or [])]
            out.append({"provider": label, "server": str(name), "command": cmd, "args": args, "config": str(config_path)})
    return out


def _collect_toml_servers(config_path: Path, provider: str) -> list[dict]:
    if not config_path.is_file() or tomllib is None:
        return []
    try:
        data = tomllib.loads(config_path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return []
    servers = data.get("mcp_servers")
    if not isinstance(servers, dict):
        return []
    out: list[dict] = []
    for name, spec in servers.items():
        if not isinstance(spec, dict) or spec.get("enabled") is False:
            continue
        cmd = spec.get("command")
        if not isinstance(cmd, str) or not cmd.strip():
            continue
        args = [str(a) for a in (spec.get("args") or [])]
        out.append({"provider": provider, "server": str(name), "command": cmd, "args": args, "config": str(config_path)})
    return out


def _collect_hermes_servers(config_path: Path, label: str) -> list[dict]:
    if not config_path.is_file() or yaml is None:
        return []
    try:
        data = yaml.safe_load(config_path.read_text(encoding="utf-8-sig")) or {}
    except Exception:
        return []
    servers = data.get("mcp_servers")
    if not isinstance(servers, dict):
        return []
    out: list[dict] = []
    for name, spec in servers.items():
        if not isinstance(spec, dict) or spec.get("enabled") is False:
            continue
        cmd = spec.get("command")
        if not isinstance(cmd, str) or not cmd.strip():
            continue
        args = [str(a) for a in (spec.get("args") or [])]
        out.append({"provider": label, "server": str(name), "command": cmd, "args": args, "config": str(config_path)})
    return out


def collect_registered_forge_mcps(
    companion_paths: dict[str, Path],
    config_sources: list[tuple[str, str, Path]] | None = None,
) -> list[dict]:
    """Return enabled stdio MCP entries whose command/args point into a companion root."""
    norm_roots = {cid: _norm_path(str(p)) for cid, p in companion_paths.items() if cid not in SKIP_MCP_IDS}
    if config_sources is None:
        home = Path.home()
        local = Path(os.environ.get("LOCALAPPDATA") or (home / "AppData" / "Local"))
        hermes_home = Path(os.environ.get("HERMES_HOME") or (local / "hermes"))
        if hermes_home.parent.name.lower() == "profiles":
            hermes_home = hermes_home.parent.parent
        config_sources = [
            ("json", "Claude", home / ".claude.json"),
            ("json", "GrokBot", Path(os.environ.get("GROKBOT_HOME") or (home / ".grokbot")) / "mcp-connectors.json"),
            ("json", "Kimi", Path(os.environ.get("KIMI_CODE_HOME") or (home / ".kimi-code")) / "mcp.json"),
            ("json", "Antigravity", home / ".gemini" / "config" / "mcp_config.json"),
            ("toml", "Codex", Path(os.environ.get("CODEX_HOME") or (home / ".codex")) / "config.toml"),
            ("toml", "Grok", Path(os.environ.get("GROK_HOME") or (home / ".grok")) / "config.toml"),
            ("yaml", "Hermes", hermes_home / "config.yaml"),
        ]
        profiles_dir = hermes_home / "profiles"
        if profiles_dir.is_dir():
            for child in sorted(profiles_dir.iterdir()):
                if child.is_dir() and not child.name.startswith("."):
                    config_sources.append(("yaml", f"Hermes/{child.name}", child / "config.yaml"))

    seen_cmd: set[tuple[str, tuple[str, ...]]] = set()
    matches: list[dict] = []
    for style, provider, path in config_sources:
        if style == "json":
            entries = _collect_json_servers(path, provider)
        elif style == "toml":
            entries = _collect_toml_servers(path, provider)
        else:
            entries = _collect_hermes_servers(path, provider)
        for entry in entries:
            if entry["server"] in SKIP_MCP_IDS:
                continue
            cid = _entry_matches_companion(entry["command"], entry["args"], norm_roots)
            if not cid:
                continue
            key = (os.path.normcase(entry["command"]), tuple(entry["args"]))
            if key in seen_cmd:
                continue
            seen_cmd.add(key)
            entry["companion"] = cid
            matches.append(entry)
    return matches


def smoke_test_mcps(entries: list[dict], timeout: int = 10) -> list[dict]:
    results: list[dict] = []
    begin = time.monotonic()
    probes, late = [], []
    for index, entry in enumerate(entries):
        asked = time.monotonic()
        probes.append(mcp_handshake.probe(entry["command"], entry["args"], timeout=timeout))
        if not probes[index].get("ok") and time.monotonic() - asked >= timeout * 0.9:
            late.append(index)
    # Right after an install the PC is busy and a sound server can run out of time: it is asked once more.
    # The doctor waits 300 seconds for all of this.
    for index in late:
        if time.monotonic() - begin < 240 - timeout:
            probes[index] = mcp_handshake.probe(entries[index]["command"], entries[index]["args"], timeout=timeout)
    for entry, probe in zip(entries, probes):
        results.append(
            {
                "companion": entry.get("companion", ""),
                "provider": entry["provider"],
                "server": entry["server"],
                "config": entry.get("config", ""),
                "ok": bool(probe.get("ok")),
                "tool_count": probe.get("tool_count", 0) if probe.get("ok") else 0,
                "reason": "" if probe.get("ok") else str(probe.get("reason", "probe failed")),
            }
        )
    return results


def run_check(
    companion_paths: dict[str, Path] | None = None,
    provider_skill_dirs: dict[str, Path] | None = None,
    config_sources: list[tuple[str, str, Path]] | None = None,
    skip_mcp: bool = False,
    timeout: int = 10,
) -> dict:
    if companion_paths is None:
        data = companion_registry.load()
        st = companion_registry.status(companion_registry.roots(), data)
        companion_paths = {
            cid: Path(row["path"])
            for cid, row in st.items()
            if row.get("path") and row.get("state") == "INSTALLED_UNVERIFIED"
        }
    if provider_skill_dirs is None:
        provider_skill_dirs = _default_provider_skill_dirs()
    drift = check_skill_drift(companion_paths, provider_skill_dirs)
    mcp_smoke: list[dict] = []
    if not skip_mcp:
        entries = collect_registered_forge_mcps(companion_paths, config_sources=config_sources)
        mcp_smoke = smoke_test_mcps(entries, timeout=timeout)
    return {
        "companions_checked": len([cid for cid in companion_paths if cid not in SKIP_SKILL_OWNERS]),
        "skill_drift": drift,
        "mcp_smoke": mcp_smoke,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check companion forge skill drift and registered forge MCP health.")
    parser.add_argument("--json", action="store_true", help="Print JSON report")
    parser.add_argument("--skip-mcp", action="store_true", help="Skip MCP handshake probes")
    parser.add_argument("--timeout", type=int, default=10, help="Per-server MCP handshake timeout in seconds")
    args = parser.parse_args(argv)

    report = run_check(skip_mcp=args.skip_mcp, timeout=args.timeout)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"companions checked: {report['companions_checked']}")
        print(f"skill drift: {len(report['skill_drift'])}")
        for row in report["skill_drift"]:
            print(f"  DRIFT {row['companion']}/{row['skill']} ({row['provider']}): {row['source_sha256']} != {row['installed_sha256']}")
        print(f"mcp smoke: {len(report['mcp_smoke'])}")
        for row in report["mcp_smoke"]:
            status = f"OK ({row['tool_count']} tools)" if row["ok"] else f"FAIL ({row['reason']})"
            print(f"  MCP {row['companion']}/{row['server']} ({row['provider']}): {status}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
