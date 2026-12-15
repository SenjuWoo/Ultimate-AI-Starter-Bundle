#!/usr/bin/env python3
"""Content-authoritative parallel provider skill sync and verification."""

from __future__ import annotations

import argparse
import base64
import ctypes
from concurrent.futures import ThreadPoolExecutor
import functools
import hashlib
import json
import os
import re
import shutil
import stat
import sys
import uuid

_FILE_ATTRIBUTE_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
_LEGACY_LEFTOVER_RE = re.compile(r"^\.uabs-skill-(stage|backup)-(.+)-[0-9a-f]{32}$")
_OVERRIDE_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
_HEX64_RE = re.compile(r"^[a-fA-F0-9]{64}$")

if sys.platform == "win32":
    _CompareStringEx = ctypes.windll.kernel32.CompareStringEx
    _CompareStringEx.argtypes = [
        ctypes.c_wchar_p,
        ctypes.c_uint32,
        ctypes.c_wchar_p,
        ctypes.c_int,
        ctypes.c_wchar_p,
        ctypes.c_int,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
    ]
    _CompareStringEx.restype = ctypes.c_int

    def _cmp_culture_ignore_case(a: str, b: str) -> int:
        al = len(a.encode("utf-16-le")) // 2
        bl = len(b.encode("utf-16-le")) // 2
        res = _CompareStringEx(None, 0x00000001, a, al, b, bl, None, None, None)
        if res == 0:
            return -1 if a < b else (1 if a > b else 0)
        return res - 2
else:
    def _cmp_culture_ignore_case(a: str, b: str) -> int:
        la, lb = a.lower(), b.lower()
        if la != lb:
            return -1 if la < lb else 1
        return -1 if a < b else (1 if a > b else 0)


def _is_reparse_point(path: str) -> bool:
    try:
        st = os.lstat(path)
    except OSError:
        return False
    attrs = getattr(st, "st_file_attributes", 0)
    if attrs & _FILE_ATTRIBUTE_REPARSE_POINT:
        return True
    return os.path.islink(path)


def _is_interpreter_cache(rel_posix: str) -> bool:
    lower = rel_posix.lower()
    if lower.endswith((".pyc", ".pyo")):
        return True
    return "__pycache__" in lower.split("/")


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest().upper()


def _digest_rows(files: dict[str, str], *, ordinal: bool) -> str:
    rows = [f"{rel}={digest}" for rel, digest in files.items()]
    if ordinal:
        rows.sort()
    else:
        rows.sort(key=functools.cmp_to_key(_cmp_culture_ignore_case))
    return hashlib.sha256("\n".join(rows).encode("utf-8")).hexdigest().upper()


def _raise_walk_error(error: OSError) -> None:
    raise error


def _tree_files(
    root: str,
    *,
    skip_caches: bool = False,
    reject_reparse: bool = False,
) -> dict[str, str]:
    root_abs = os.path.abspath(root)
    files: dict[str, str] = {}
    for cur_dir, dirnames, filenames in os.walk(root_abs, onerror=_raise_walk_error):
        if skip_caches:
            dirnames[:] = [d for d in dirnames if d.lower() != "__pycache__"]
        for d in dirnames:
            d_path = os.path.join(cur_dir, d)
            if reject_reparse and _is_reparse_point(d_path):
                raise RuntimeError(f"provider skill source contains a reparse point: {d_path}")
        for fn in filenames:
            f_path = os.path.join(cur_dir, fn)
            rel_posix = os.path.relpath(f_path, root_abs).replace("\\", "/")
            if skip_caches and _is_interpreter_cache(rel_posix):
                continue
            if reject_reparse and _is_reparse_point(f_path):
                raise RuntimeError(f"provider skill source contains a reparse point: {f_path}")
            files[rel_posix] = _sha256_file(f_path)

    return files


def compute_tree_digest(
    root: str,
    *,
    ordinal: bool = False,
    skip_caches: bool = False,
    reject_reparse: bool = False,
) -> tuple[str, dict[str, str]]:
    """Return (tree_digest_hex, {rel_posix: file_hex}) matching Get-UabsTreeDigest."""
    files = _tree_files(root, skip_caches=skip_caches, reject_reparse=reject_reparse)
    return _digest_rows(files, ordinal=ordinal), files


def _read_ledger(path: str) -> dict[str, str]:
    """Validate the complete ledger before using any row to retire a directory."""
    with open(path, encoding="utf-8-sig") as fh:
        doc = json.load(fh)
    if not isinstance(doc, dict) or doc.get("schema") != 1 or not isinstance(doc.get("skills"), list):
        raise ValueError("invalid managed-skill ledger")
    digests: dict[str, str] = {}
    names = set()
    for row in doc["skills"]:
        if not isinstance(row, dict):
            raise ValueError("invalid managed-skill row")
        name, digest = row.get("name"), row.get("digest")
        if (
            not isinstance(name, str)
            or not name
            or name != name.rstrip(" .")
            or re.search(r'[<>:"/\\|?*\x00-\x1f]', name)
            or name.casefold() in names
            or not isinstance(digest, str)
            or not _HEX64_RE.fullmatch(digest)
        ):
            raise ValueError("invalid managed-skill name or digest")
        names.add(name.casefold())
        digests[name] = digest.upper()
    return digests


def _load_preserved_skills(
    provider: str,
    skills_dir: str,
    state_root: str,
) -> list[str]:
    override_path = os.path.join(state_root, "skill-overrides.json")
    if not provider or not os.path.isfile(override_path):
        return []
    with open(override_path, "r", encoding="utf-8-sig") as fh:
        doc = json.load(fh)
    if doc.get("schema") != 1 or not isinstance(doc.get("providers"), dict):
        raise RuntimeError(f"Invalid skill override registry: {override_path}")
    entry = doc["providers"].get(provider)
    if not entry:
        return []
    preserved: list[str] = []
    for name, meta in entry.items():
        if not isinstance(meta, dict):
            raise RuntimeError(f"Invalid local skill override for {provider}: {name}")
        digest = str(meta.get("digest") or "")
        reason = str(meta.get("reason") or "")
        if not _OVERRIDE_NAME_RE.match(name) or not _HEX64_RE.match(digest) or not reason.strip():
            raise RuntimeError(f"Invalid local skill override for {provider}: {name}")
        dest_dir = os.path.join(skills_dir, name)
        skill_md = os.path.join(dest_dir, "SKILL.md")
        if not os.path.isfile(skill_md):
            raise RuntimeError(
                f"Local skill override changed or missing: {provider}/{name}. Review before syncing; registry: {override_path}"
            )
        actual_digest, _ = compute_tree_digest(dest_dir, ordinal=True, skip_caches=False)
        if actual_digest.lower() != digest.lower():
            raise RuntimeError(
                f"Local skill override changed or missing: {provider}/{name}. Review before syncing; registry: {override_path}"
            )
        preserved.append(name)
    return preserved


def _atomic_write_json(path: str, data: object) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp-{uuid.uuid4().hex}"
    text = json.dumps(data, indent=2) + "\n"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    os.replace(tmp, path)


def _decode_b64_list(raw_b64: str | None, items: list[str] | None) -> list[str]:
    out: list[str] = list(items or [])
    if raw_b64:
        decoded = base64.b64decode(raw_b64).decode("utf-8")
        if decoded.strip():
            parsed = json.loads(decoded)
            if isinstance(parsed, str):
                out.append(parsed)
            elif isinstance(parsed, list):
                out.extend(str(x) for x in parsed if x is not None)
    return [x for x in out if x]


def _recover_legacy_leftovers(to_dir: str, work_root: str, logs: list[str]) -> None:
    if not os.path.isdir(to_dir):
        return
    for entry in os.scandir(to_dir):
        if not entry.is_dir(follow_symlinks=False):
            continue
        m = _LEGACY_LEFTOVER_RE.match(entry.name)
        if not m:
            continue
        if _is_reparse_point(entry.path):
            raise RuntimeError("Unsafe legacy skill recovery path")
        owner = os.path.join(to_dir, m.group(2))
        recovery = os.path.join(work_root, f"recovered-{entry.name}-{uuid.uuid4().hex}")
        shutil.move(entry.path, recovery)
        if m.group(1) == "backup" and not os.path.exists(owner):
            shutil.copytree(recovery, owner)
            logs.append(f"WARN:restored interrupted skill swap; recovery retained: {recovery}")


def _keep_replaced_copy(backup: str, edits_root: str, provider: str, skill_name: str, nonce: str) -> str:
    """Move a verified swap's prior copy to <state>/backups/skill-edits/<provider>/<skill>."""
    folder = os.path.join(edits_root, provider)
    os.makedirs(folder, exist_ok=True)
    kept = os.path.join(folder, skill_name)
    incoming = kept + ".new-" + nonce[:6]
    shutil.move(backup, incoming)
    if os.path.isdir(kept):
        shutil.rmtree(kept)
    os.replace(incoming, kept)
    return kept


def _copy_stage_and_swap(
    skill_name: str,
    src_skill: str,
    dest_skill: str,
    work_root: str,
    provider: str,
    src_files: dict[str, str],
    ledger_digests: dict[str, str],
    edits_root: str | None = None,
) -> tuple[list[str], str]:
    logs: list[str] = []
    nonce = uuid.uuid4().hex
    stage = os.path.join(work_root, f"stage-{skill_name}-{nonce}")
    backup = os.path.join(work_root, f"backup-{skill_name}-{nonce}")
    moved_existing = False
    keep_replaced = False

    if os.path.isdir(dest_skill):
        if _is_reparse_point(dest_skill):
            raise RuntimeError(f"refusing provider skill target that is a reparse point: {dest_skill}")
        known = ledger_digests.get(skill_name)
        if ledger_digests:
            if not known:
                keep_replaced = True
            else:
                dest_ledger_digest, _ = compute_tree_digest(dest_skill, ordinal=False, skip_caches=False)
                keep_replaced = dest_ledger_digest != known

    try:
        os.makedirs(stage, exist_ok=True)
        for rel_posix, expected_hex in src_files.items():
            src_f = os.path.join(src_skill, rel_posix.replace("/", os.sep))
            stage_f = os.path.join(stage, rel_posix.replace("/", os.sep))
            os.makedirs(os.path.dirname(stage_f), exist_ok=True)
            shutil.copy2(src_f, stage_f)
            actual_stage_hex = _sha256_file(stage_f)
            if actual_stage_hex != expected_hex:
                raise RuntimeError(
                    f"provider skill staging hash mismatch: {skill_name}\\{rel_posix} expected={expected_hex} actual={actual_stage_hex}"
                )

        if not os.path.isfile(os.path.join(stage, "SKILL.md")):
            raise RuntimeError(f"provider skill staging missing SKILL.md: {skill_name}")

        if os.path.exists(dest_skill):
            if _is_reparse_point(dest_skill):
                raise RuntimeError(f"refusing provider skill target that is a reparse point: {dest_skill}")
            shutil.move(dest_skill, backup)
            moved_existing = True

        shutil.move(stage, dest_skill)

        # Verify swapped files and absence of stray files
        actual_files: dict[str, str] = {}
        for cur_dir, _, filenames in os.walk(dest_skill, onerror=_raise_walk_error):
            for fn in filenames:
                f_path = os.path.join(cur_dir, fn)
                rel_posix = os.path.relpath(f_path, dest_skill).replace("\\", "/")
                expected_hex = src_files.get(rel_posix)
                if expected_hex is None:
                    raise RuntimeError(f"provider skill sync left unexpected file after swap: {skill_name}\\{rel_posix}")
                actual_hex = _sha256_file(f_path)
                if actual_hex != expected_hex:
                    raise RuntimeError(
                        f"provider skill sync hash mismatch after swap: {skill_name}\\{rel_posix} expected={expected_hex} actual={actual_hex}"
                    )
                actual_files[rel_posix] = actual_hex
        for rel_posix in src_files:
            if rel_posix not in actual_files:
                raise RuntimeError(f"provider skill sync missing file after swap: {skill_name}\\{rel_posix}")

        if moved_existing and os.path.exists(backup):
            if keep_replaced and edits_root:
                # The replacement is verified: nothing of this swap stays in the
                # provider home. A copy that differed from the ledger leaves the
                # home for the bundle's state folder, newest only per skill; every
                # install used to add another replaced-<skill>-<stamp> folder.
                kept = _keep_replaced_copy(backup, edits_root, provider, skill_name, nonce)
                logs.append(f"WARN:{provider}: {skill_name} had local edits; the replaced copy is kept at {kept} "
                            "(newest only; pin the skill in skill-overrides.json to keep editing it)")
            else:
                shutil.rmtree(backup, ignore_errors=True)
            moved_existing = False
    except Exception:
        if moved_existing and os.path.exists(backup):
            if os.path.exists(dest_skill):
                shutil.rmtree(dest_skill, ignore_errors=True)
            if not os.path.exists(dest_skill):
                try:
                    shutil.move(backup, dest_skill)
                except OSError:
                    pass
            if os.path.exists(dest_skill) and not os.path.exists(backup):
                moved_existing = False
            else:
                logs.append(f"WARN:skill swap failed and could not be undone; original kept at {backup}")
        raise
    finally:
        if os.path.exists(stage):
            shutil.rmtree(stage, ignore_errors=True)
        if not moved_existing and os.path.exists(backup):
            shutil.rmtree(backup, ignore_errors=True)
    return logs, _digest_rows(actual_files, ordinal=False)


def sync_provider_skills(
    *,
    src_root: str,
    to_dir: str,
    provider: str,
    state_root: str,
    exclude_names: list[str],
    external_names: list[str],
    source_cache_path: str | None = None,
) -> list[str]:
    """Sync verified bytes. The old source cache option is accepted for caller compatibility."""
    if not os.path.isdir(src_root):
        raise RuntimeError(f"provider skill source missing: {src_root}")

    logs: list[str] = []
    preserved = _load_preserved_skills(provider, to_dir, state_root)
    linked: list[str] = []
    if os.path.isdir(to_dir):
        for entry in os.scandir(to_dir):
            if entry.is_dir(follow_symlinks=False) and _is_reparse_point(entry.path):
                if os.path.isdir(os.path.join(src_root, entry.name)):
                    linked.append(entry.name)

    exclude_set = set(exclude_names) | set(preserved) | set(external_names) | set(linked)
    external_set = set(external_names)
    preserved_set = set(preserved)
    linked_set = set(linked)

    for name in preserved:
        logs.append(f"OK:{provider}: verified local skill override preserved: {name}")
    for name in linked:
        logs.append(f"OK:{provider}: linked skill kept (installed by its own tool): {name}")

    os.makedirs(to_dir, exist_ok=True)

    candidate_dirs = sorted(
        entry.name
        for entry in os.scandir(src_root)
        if entry.is_dir(follow_symlinks=False) and os.path.isfile(os.path.join(entry.path, "SKILL.md"))
    )
    # Reject any top-level reparse point in source before exclusions bypass it? Match PS: PS skips Excluded first,
    # then rejects reparse point on included dirs.
    active_names = [name for name in candidate_dirs if name not in exclude_set]
    wanted = {name.casefold() for name in (*active_names, *external_set, *preserved_set, *linked_set)}

    ledger_path: str | None = None
    ledger_digests: dict[str, str] = {}
    if provider:
        ledger_dir = os.path.join(state_root, "managed-skills")
        os.makedirs(ledger_dir, exist_ok=True)
        ledger_path = os.path.join(ledger_dir, f"{provider.lower()}.json")
        if os.path.isfile(ledger_path):
            try:
                ledger_digests = _read_ledger(ledger_path)
                for name, digest in ledger_digests.items():
                    if name.casefold() in wanted:
                        continue
                    retired = os.path.join(to_dir, name)
                    if not os.path.isdir(retired) or _is_reparse_point(retired):
                        continue
                    retired_digest, _ = compute_tree_digest(retired, ordinal=False, skip_caches=False)
                    if retired_digest == digest:
                        shutil.rmtree(retired)
                        logs.append(f"OK:retired managed skill removed: {name}")
                    else:
                        logs.append(f"WARN:retired skill was modified; preserved: {retired}")
            except Exception as exc:
                logs.append(f"WARN:managed-skill ledger unreadable; no retired skills removed: {exc}")

    to_abs = os.path.abspath(to_dir).rstrip("\\/")
    work_root = os.path.join(os.path.dirname(to_abs), ".uabs-skill-work")
    os.makedirs(work_root, exist_ok=True)
    _recover_legacy_leftovers(to_dir, work_root, logs)

    workers = min(8, max(2, os.cpu_count() or 4))

    def _scan(name: str) -> tuple[str, dict[str, str], str | None]:
        skill_src = os.path.join(src_root, name)
        if _is_reparse_point(skill_src):
            raise RuntimeError(f"provider skill source is a reparse point: {skill_src}")
        # A restored timestamp and matching length cannot establish source content.
        source = _tree_files(skill_src, skip_caches=True, reject_reparse=True)
        dest_skill = os.path.join(to_dir, name)
        if os.path.isdir(dest_skill) and not _is_reparse_point(dest_skill):
            installed = _tree_files(dest_skill, skip_caches=ledger_path is None, reject_reparse=True)
            comparable = {rel: digest for rel, digest in installed.items() if not _is_interpreter_cache(rel)}
            if comparable == source:
                return name, source, _digest_rows(installed, ordinal=False)
        return name, source, None

    def _sync_one(update: tuple[str, dict[str, str]]) -> tuple[str, list[str], str]:
        name, source = update
        per_logs, digest = _copy_stage_and_swap(
            name,
            os.path.join(src_root, name),
            os.path.join(to_dir, name),
            work_root,
            provider,
            source,
            ledger_digests,
            os.path.join(state_root, "backups", "skill-edits"),
        )
        return name, per_logs, digest

    digests: dict[str, str] = {}
    to_update: list[tuple[str, dict[str, str]]] = []
    if active_names:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for name, source, current_digest in pool.map(_scan, active_names):
                if current_digest is None:
                    to_update.append((name, source))
                else:
                    digests[name] = current_digest
            for name, per_logs, digest in pool.map(_sync_one, to_update):
                logs.extend(per_logs)
                digests[name] = digest

    if ledger_path is not None:
        names = sorted(active_names, key=functools.cmp_to_key(_cmp_culture_ignore_case))
        records = [{"name": name, "digest": digests[name]} for name in names]
        _atomic_write_json(ledger_path, {"schema": 1, "provider": provider, "skills": records})

    # A staging folder with nothing left in it is not kept in the provider home.
    try:
        os.rmdir(work_root)
    except OSError:
        pass
    return logs


def verify_doctor(
    *,
    source_dir: str,
    dest_dir: str,
    provider: str,
    state_root: str,
    pony_off: bool,
    native_deduped: set[str],
    builtin_deduped: set[str],
    skyrim_pack_skills: set[str],
) -> dict[str, object]:
    expected = sorted(
        entry.name
        for entry in os.scandir(source_dir)
        if entry.is_dir(follow_symlinks=False) and os.path.isfile(os.path.join(entry.path, "SKILL.md"))
    )
    if not expected:
        return {
            "verified": 0,
            "native_owned": 0,
            "builtin_owned": 0,
            "local_owned": 0,
            "expected_count": 0,
            "errors": [f"{provider} bundled skill source contains zero skills."],
        }

    preserved = set(_load_preserved_skills(provider, dest_dir, state_root))
    ledger_digests: dict[str, str] = {}
    ledger_path = os.path.join(state_root, "managed-skills", f"{provider.lower()}.json")
    if os.path.isfile(ledger_path):
        try:
            ledger_digests = _read_ledger(ledger_path)
        except Exception:
            pass

    native_ci = {s.lower() for s in native_deduped}
    builtin_ci = {s.lower() for s in builtin_deduped}
    skyrim_ci = {s.lower() for s in skyrim_pack_skills}
    preserved_ci = {s.lower() for s in preserved}

    def _check_one(skill: str) -> tuple[str, str | None]:
        if pony_off and skill.lower().startswith("ponytail"):
            return "skip", None
        if skill.lower() in preserved_ci:
            return "local", None
        src_md = os.path.join(source_dir, skill, "SKILL.md")
        dst_md = os.path.join(dest_dir, skill, "SKILL.md")
        if os.path.isfile(dst_md):
            src_skill_dir = os.path.dirname(src_md)
            dst_skill_dir = os.path.dirname(dst_md)
            try:
                if skill in ledger_digests and not _is_reparse_point(dst_skill_dir):
                    source = _tree_files(src_skill_dir, skip_caches=True, reject_reparse=True)
                    installed = _tree_files(dst_skill_dir, skip_caches=True, reject_reparse=True)
                    if source == installed:
                        return "verified", None
                elif _sha256_file(src_md) == _sha256_file(dst_md):
                    return "verified", None
                if skill.lower() in skyrim_ci and skill in ledger_digests:
                    d, _ = compute_tree_digest(dst_skill_dir, ordinal=False, skip_caches=False)
                    if d == ledger_digests[skill]:
                        return "verified", None
            except (OSError, RuntimeError) as exc:
                return "err", f"{provider} could not verify bundled skill {skill}: {exc}"
            return "err", f"{provider} bundled skill is stale/modified: {skill}"
        if skill.lower() in native_ci:
            return "native", None
        if skill.lower() in builtin_ci:
            return "builtin", None
        return "err", f"{provider} missing bundled skill with no native-plugin ownership record: {skill}"

    workers = min(8, max(2, os.cpu_count() or 4))
    verified = native_owned = builtin_owned = local_owned = 0
    errors: list[str] = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for kind, err in pool.map(_check_one, expected):
            if kind == "verified":
                verified += 1
            elif kind == "native":
                native_owned += 1
            elif kind == "builtin":
                builtin_owned += 1
            elif kind == "local":
                local_owned += 1
            elif err:
                errors.append(err)

    return {
        "verified": verified,
        "native_owned": native_owned,
        "builtin_owned": builtin_owned,
        "local_owned": local_owned,
        "expected_count": len(expected),
        "errors": errors,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Parallel provider skill sync and doctor check")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("sync")
    sp.add_argument("--from", dest="src_dir", required=True)
    sp.add_argument("--to", dest="to_dir", required=True)
    sp.add_argument("--provider", default="")
    sp.add_argument("--state-root", required=True)
    sp.add_argument("--exclude", action="append", default=[])
    sp.add_argument("--external", action="append", default=[])
    sp.add_argument("--exclude-b64", default="")
    sp.add_argument("--external-b64", default="")
    sp.add_argument("--source-cache", default="", help=argparse.SUPPRESS)

    vp = sub.add_parser("verify-doctor")
    vp.add_argument("--source", required=True)
    vp.add_argument("--dest", required=True)
    vp.add_argument("--provider", required=True)
    vp.add_argument("--state-root", required=True)
    vp.add_argument("--pony-off", action="store_true")
    vp.add_argument("--native-b64", default="")
    vp.add_argument("--builtin-b64", default="")
    vp.add_argument("--skyrim-b64", default="")

    args = parser.parse_args(argv)
    if args.cmd == "sync":
        try:
            excludes = _decode_b64_list(args.exclude_b64, args.exclude)
            externals = _decode_b64_list(args.external_b64, args.external)
            logs = sync_provider_skills(
                src_root=args.src_dir,
                to_dir=args.to_dir,
                provider=args.provider,
                state_root=args.state_root,
                exclude_names=excludes,
                external_names=externals,
                source_cache_path=args.source_cache or None,
            )
            for line in logs:
                print(line)
            return 0
        except Exception as exc:
            print(f"ERR:{exc}", file=sys.stderr)
            return 1

    native_set = set(_decode_b64_list(args.native_b64, None))
    builtin_set = set(_decode_b64_list(args.builtin_b64, None))
    skyrim_set = set(_decode_b64_list(args.skyrim_b64, None))
    result = verify_doctor(
        source_dir=args.source,
        dest_dir=args.dest,
        provider=args.provider,
        state_root=args.state_root,
        pony_off=args.pony_off,
        native_deduped=native_set,
        builtin_deduped=builtin_set,
        skyrim_pack_skills=skyrim_set,
    )
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
