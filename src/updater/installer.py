"""Safe atomic package installer, version state tracker, and Windows Task Scheduler helper."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import PACKAGE_ID

STATE_FILENAME = ".dinidu-srilanka-state.json"
TASK_NAME = "SriLankaSceneryAutoUpdate"


def parse_version_tuple(version: str) -> tuple[int, ...]:
    clean = version.strip().lstrip("v")
    parts = [int(p) for p in re.findall(r"\d+", clean)]
    return tuple(parts) if parts else (0,)


def is_newer_version(latest: str, installed: str | None) -> bool:
    if not installed:
        return True
    return parse_version_tuple(latest) > parse_version_tuple(installed)


def read_installed_state(community_dir: Path) -> dict[str, Any] | None:
    state_path = community_dir / STATE_FILENAME
    pkg_dir = community_dir / PACKAGE_ID
    if not state_path.is_file() or not pkg_dir.exists():
        return None
    try:
        return json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def write_installed_state(
    community_dir: Path,
    version: str,
    sha256: str = "",
    active_cells_count: int = 0,
) -> Path:
    state_path = community_dir / STATE_FILENAME
    payload = {
        "package_id": PACKAGE_ID,
        "version": version.lstrip("v"),
        "sha256": sha256,
        "active_cells_count": active_cells_count,
        "installed_at": datetime.now(timezone.utc).isoformat(),
    }
    state_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return state_path


def _safe_extract_zip(zip_path: Path, staging_dir: Path) -> Path:
    """Safely extract zip into staging_dir, blocking Zip Slip path traversal."""
    staging_resolved = staging_dir.resolve()
    with zipfile.ZipFile(zip_path, "r") as zf:
        for info in zf.infolist():
            member_path = Path(info.filename)
            if member_path.is_absolute() or ".." in member_path.parts:
                raise ValueError(f"Unsafe zip entry path detected: {info.filename}")
            dest = (staging_resolved / member_path).resolve()
            if dest != staging_resolved and staging_resolved not in dest.parents:
                raise ValueError(f"Zip entry escapes staging directory: {info.filename}")

        zf.extractall(staging_resolved)

    candidate = staging_resolved / PACKAGE_ID
    if candidate.is_dir():
        return candidate
    if (staging_resolved / "manifest.json").is_file():
        return staging_resolved
    subdirs = [p for p in staging_resolved.iterdir() if p.is_dir()]
    if len(subdirs) == 1 and (subdirs[0] / "manifest.json").is_file():
        return subdirs[0]
    raise ValueError(f"Archive {zip_path.name} does not contain a valid MSFS package folder.")


def _remove_existing_package(target_dir: Path) -> None:
    if not target_dir.exists() and not target_dir.is_symlink():
        return
    if os.name == "nt":
        try:
            attrs = target_dir.lstat().st_file_attributes
            if attrs & 0x400:  # FILE_ATTRIBUTE_REPARSE_POINT (junction/symlink)
                subprocess.run(["cmd", "/c", "rmdir", str(target_dir)], check=True)
                return
        except OSError:
            pass
    if target_dir.is_symlink():
        target_dir.unlink()
    else:
        shutil.rmtree(target_dir)


def install_zip_to_community(
    zip_path: Path,
    community_dir: Path,
    version: str,
    sha256: str = "",
    active_cells_count: int = 0,
) -> Path:
    """Atomically stage and install scenery zip into community_dir/dinidu-scenery-srilanka."""
    community_dir.mkdir(parents=True, exist_ok=True)
    staging_root = community_dir / f"_staging_{PACKAGE_ID}"
    backup_dir = community_dir / f"_backup_{PACKAGE_ID}"
    target_dir = community_dir / PACKAGE_ID

    shutil.rmtree(staging_root, ignore_errors=True)
    shutil.rmtree(backup_dir, ignore_errors=True)
    staging_root.mkdir(parents=True, exist_ok=True)

    try:
        extracted_pkg = _safe_extract_zip(zip_path, staging_root)
        if target_dir.exists() or target_dir.is_symlink():
            try:
                attrs = target_dir.lstat().st_file_attributes if os.name == "nt" else 0
                if attrs & 0x400 or target_dir.is_symlink():
                    _remove_existing_package(target_dir)
                else:
                    target_dir.rename(backup_dir)
            except OSError:
                _remove_existing_package(target_dir)

        shutil.move(str(extracted_pkg), str(target_dir))
        shutil.rmtree(backup_dir, ignore_errors=True)
        write_installed_state(
            community_dir=community_dir,
            version=version,
            sha256=sha256,
            active_cells_count=active_cells_count,
        )
        return target_dir
    except Exception:
        if not target_dir.exists() and backup_dir.exists():
            backup_dir.rename(target_dir)
        raise
    finally:
        shutil.rmtree(staging_root, ignore_errors=True)


def uninstall_from_community(community_dir: Path) -> bool:
    """Remove installed package and state file from community_dir."""
    target_dir = community_dir / PACKAGE_ID
    state_path = community_dir / STATE_FILENAME
    removed = False
    if target_dir.exists() or target_dir.is_symlink():
        _remove_existing_package(target_dir)
        removed = True
    if state_path.exists():
        state_path.unlink()
        removed = True
    return removed


def is_auto_check_registered() -> bool:
    if os.name != "nt":
        return False
    res = subprocess.run(
        ["schtasks", "/Query", "/TN", TASK_NAME],
        capture_output=True,
        text=True,
    )
    return res.returncode == 0


def register_auto_check_task(main_script_or_exe: Path | None = None) -> None:
    """Register a Windows Task Scheduler task to auto-update at user logon."""
    if os.name != "nt":
        raise RuntimeError("Windows Task Scheduler is only supported on Windows.")
    if getattr(sys, "frozen", False):
        cmd = f'"{sys.executable}" --update --sim both'
    else:
        entry = main_script_or_exe or (Path(__file__).resolve().parents[2] / "main.py")
        cmd = f'"{sys.executable}" "{entry}" --update --sim both'

    res = subprocess.run(
        ["schtasks", "/Create", "/F", "/SC", "ONLOGON", "/TN", TASK_NAME, "/TR", cmd],
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        raise RuntimeError(res.stderr.strip() or res.stdout.strip() or "schtasks /Create failed")


def unregister_auto_check_task() -> None:
    if os.name != "nt":
        return
    subprocess.run(
        ["schtasks", "/Delete", "/F", "/TN", TASK_NAME],
        capture_output=True,
        text=True,
    )
