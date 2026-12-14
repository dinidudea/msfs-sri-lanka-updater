"""Safe atomic multi-asset installer, config persistence, Start Menu & Start-on-Boot."""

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

from . import APP_NAME, PACKAGE_ID
from .github_client import CatalogAsset

if os.name == "nt":
    import winreg
else:
    winreg = None  # type: ignore[assignment]

LEGACY_STATE_FILENAME = ".dinidu-srilanka-state.json"
ASSETS_STATE_FILENAME = ".dinidu-srilanka-assets.json"
RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE_NAME = APP_NAME


def parse_version_tuple(version: str) -> tuple[int, ...]:
    clean = version.strip().lstrip("v")
    parts = [int(p) for p in re.findall(r"\d+", clean)]
    return tuple(parts) if parts else (0,)


def is_newer_version(latest: str, installed: str | None) -> bool:
    if not installed:
        return True
    return parse_version_tuple(latest) > parse_version_tuple(installed)


def app_data_dir() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    return base / "SriLankaSceneryUpdater"


def config_file_path(base_dir: Path | None = None) -> Path:
    return (base_dir or app_data_dir()) / "config.json"


def installed_exe_path(base_dir: Path | None = None) -> Path:
    return (base_dir or app_data_dir()) / f"{APP_NAME}.exe"


def load_user_config(cfg_path: Path | None = None) -> dict[str, Any]:
    path = cfg_path or config_file_path()
    defaults: dict[str, Any] = {
        "selected_asset_ids": [],
        "known_asset_ids": [],
        "custom_dirs": [],
        "auto_install_on_boot": False,
        "last_notified_signature": "",
    }
    if not path.is_file():
        return defaults
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            defaults.update(loaded)
    except (OSError, json.JSONDecodeError):
        pass
    return defaults


def save_user_config(config: dict[str, Any], cfg_path: Path | None = None) -> Path:
    path = cfg_path or config_file_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    return path


def read_community_assets_state(community_dir: Path) -> dict[str, dict[str, Any]]:
    """Read per-asset installed state from community_dir (with legacy fallback)."""
    assets: dict[str, dict[str, Any]] = {}
    multi_path = community_dir / ASSETS_STATE_FILENAME
    if multi_path.is_file():
        try:
            raw = json.loads(multi_path.read_text(encoding="utf-8"))
            for aid, info in raw.get("assets", {}).items():
                if (community_dir / aid).exists():
                    assets[aid] = info
        except (OSError, json.JSONDecodeError):
            pass

    legacy_path = community_dir / LEGACY_STATE_FILENAME
    if PACKAGE_ID not in assets and legacy_path.is_file() and (community_dir / PACKAGE_ID).exists():
        try:
            legacy = json.loads(legacy_path.read_text(encoding="utf-8"))
            assets[PACKAGE_ID] = legacy
        except (OSError, json.JSONDecodeError):
            pass
    return assets


def _write_community_assets_state(community_dir: Path, assets: dict[str, dict[str, Any]]) -> None:
    multi_path = community_dir / ASSETS_STATE_FILENAME
    payload = {
        "schema_version": "1.0.0",
        "assets": assets,
    }
    multi_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def read_installed_state(community_dir: Path) -> dict[str, Any] | None:
    """Backward-compatible single-package state reader for PACKAGE_ID."""
    return read_community_assets_state(community_dir).get(PACKAGE_ID)


def write_installed_state(
    community_dir: Path,
    version: str,
    sha256: str = "",
    active_cells_count: int = 0,
    asset_id: str = PACKAGE_ID,
) -> Path:
    assets = read_community_assets_state(community_dir)
    entry = {
        "package_id": asset_id,
        "version": version.lstrip("v"),
        "sha256": sha256,
        "active_cells_count": active_cells_count,
        "installed_at": datetime.now(timezone.utc).isoformat(),
    }
    assets[asset_id] = entry
    _write_community_assets_state(community_dir, assets)
    if asset_id == PACKAGE_ID:
        legacy_path = community_dir / LEGACY_STATE_FILENAME
        legacy_path.write_text(json.dumps(entry, indent=2) + "\n", encoding="utf-8")
    return community_dir / ASSETS_STATE_FILENAME


def _safe_extract_zip(zip_path: Path, staging_dir: Path, asset_id: str = PACKAGE_ID) -> Path:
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

    candidate = staging_resolved / asset_id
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


def install_asset_zip(
    zip_path: Path,
    community_dir: Path,
    asset_id: str,
    version: str,
    sha256: str = "",
    active_cells_count: int = 0,
) -> Path:
    """Atomically stage and install a scenery asset zip into community_dir/<asset_id>."""
    community_dir.mkdir(parents=True, exist_ok=True)
    staging_root = community_dir / f"_staging_{asset_id}"
    backup_dir = community_dir / f"_backup_{asset_id}"
    target_dir = community_dir / asset_id

    shutil.rmtree(staging_root, ignore_errors=True)
    shutil.rmtree(backup_dir, ignore_errors=True)
    staging_root.mkdir(parents=True, exist_ok=True)

    try:
        extracted_pkg = _safe_extract_zip(zip_path, staging_root, asset_id=asset_id)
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
            asset_id=asset_id,
        )
        return target_dir
    except Exception:
        if not target_dir.exists() and backup_dir.exists():
            backup_dir.rename(target_dir)
        raise
    finally:
        shutil.rmtree(staging_root, ignore_errors=True)


def install_zip_to_community(
    zip_path: Path,
    community_dir: Path,
    version: str,
    sha256: str = "",
    active_cells_count: int = 0,
) -> Path:
    """Backward-compatible wrapper installing the default PACKAGE_ID."""
    return install_asset_zip(
        zip_path=zip_path,
        community_dir=community_dir,
        asset_id=PACKAGE_ID,
        version=version,
        sha256=sha256,
        active_cells_count=active_cells_count,
    )


def uninstall_asset(community_dir: Path, asset_id: str) -> bool:
    """Remove a specific scenery asset and update community state."""
    target_dir = community_dir / asset_id
    removed = False
    if target_dir.exists() or target_dir.is_symlink():
        _remove_existing_package(target_dir)
        removed = True

    assets = read_community_assets_state(community_dir)
    if asset_id in assets:
        del assets[asset_id]
        if assets:
            _write_community_assets_state(community_dir, assets)
        else:
            (community_dir / ASSETS_STATE_FILENAME).unlink(missing_ok=True)
        removed = True

    if asset_id == PACKAGE_ID:
        legacy = community_dir / LEGACY_STATE_FILENAME
        if legacy.exists():
            legacy.unlink()
            removed = True
    return removed


def uninstall_from_community(community_dir: Path) -> bool:
    """Backward-compatible wrapper removing PACKAGE_ID."""
    return uninstall_asset(community_dir, PACKAGE_ID)


def is_self_installed() -> bool:
    return installed_exe_path().is_file()


def _create_shortcut(shortcut_path: Path, target_path: Path, description: str) -> None:
    shortcut_path.parent.mkdir(parents=True, exist_ok=True)
    ps_cmd = (
        "$ws = New-Object -ComObject WScript.Shell; "
        f"$sc = $ws.CreateShortcut('{str(shortcut_path).replace(chr(39), chr(39)*2)}'); "
        f"$sc.TargetPath = '{str(target_path).replace(chr(39), chr(39)*2)}'; "
        f"$sc.WorkingDirectory = '{str(target_path.parent).replace(chr(39), chr(39)*2)}'; "
        f"$sc.Description = '{description.replace(chr(39), chr(39)*2)}'; "
        "$sc.Save()"
    )
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps_cmd],
        check=True,
        capture_output=True,
        text=True,
    )


def install_self_and_shortcut(create_desktop_shortcut: bool = False) -> Path:
    """Copy frozen EXE into %LOCALAPPDATA%\\SriLankaSceneryUpdater and add Start Menu shortcut."""
    if os.name != "nt":
        raise RuntimeError("Self-installation is only supported on Windows.")

    dest_exe = installed_exe_path()
    dest_exe.parent.mkdir(parents=True, exist_ok=True)
    if getattr(sys, "frozen", False):
        src_exe = Path(sys.executable).resolve()
        if src_exe != dest_exe.resolve():
            shutil.copy2(src_exe, dest_exe)
        shortcut_target = dest_exe
    else:
        shortcut_target = Path(sys.executable)

    start_menu_dir = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    _create_shortcut(
        start_menu_dir / "Sri Lanka Scenery Auto-Updater.lnk",
        shortcut_target,
        "Install and auto-update Sri Lanka Detailed Scenery for MSFS 2020 & 2024",
    )
    if create_desktop_shortcut:
        desktop_dir = Path.home() / "Desktop"
        _create_shortcut(
            desktop_dir / "Sri Lanka Scenery Auto-Updater.lnk",
            shortcut_target,
            "Install and auto-update Sri Lanka Detailed Scenery for MSFS 2020 & 2024",
        )
    return dest_exe if getattr(sys, "frozen", False) else shortcut_target


def is_start_on_boot_enabled() -> bool:
    if os.name != "nt" or winreg is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, RUN_VALUE_NAME)
            return bool(val)
    except OSError:
        return False


def is_auto_check_registered() -> bool:
    """Alias for backward compatibility."""
    return is_start_on_boot_enabled()


def enable_start_on_boot(main_script_or_exe: Path | None = None) -> str:
    """Register HKCU\\...\\Run startup command (no UAC/Admin required)."""
    if os.name != "nt" or winreg is None:
        raise RuntimeError("Start-on-boot is only supported on Windows.")

    if getattr(sys, "frozen", False):
        dest_exe = install_self_and_shortcut(create_desktop_shortcut=False)
        cmd = f'"{dest_exe}" --boot-check'
    else:
        entry = main_script_or_exe or (Path(__file__).resolve().parents[2] / "main.py")
        py_exe = Path(sys.executable)
        pyw = py_exe.with_name("pythonw.exe")
        runner = pyw if pyw.is_file() else py_exe
        cmd = f'"{runner}" "{entry}" --boot-check'

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH) as key:
        winreg.SetValueEx(key, RUN_VALUE_NAME, 0, winreg.REG_SZ, cmd)
    return cmd


def disable_start_on_boot() -> None:
    if os.name != "nt" or winreg is None:
        return
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, RUN_VALUE_NAME)
    except FileNotFoundError:
        pass


def register_auto_check_task(main_script_or_exe: Path | None = None) -> None:
    enable_start_on_boot(main_script_or_exe)


def unregister_auto_check_task() -> None:
    disable_start_on_boot()


def evaluate_catalog_updates(
    catalog: list[CatalogAsset],
    community_dirs: list[Path],
    selected_ids: set[str],
    known_ids: set[str],
) -> dict[str, Any]:
    """Identify newly published assets and version updates across target Community folders."""
    states_by_dir = [read_community_assets_state(d) for d in community_dirs]
    new_assets: list[CatalogAsset] = []
    updatable_assets: list[CatalogAsset] = []

    for asset in catalog:
        is_installed_somewhere = any(asset.id in st for st in states_by_dir)
        needs_update = False
        for st in states_by_dir:
            if asset.id in st and is_newer_version(asset.version, st[asset.id].get("version")):
                needs_update = True
                break

        if known_ids and asset.id not in known_ids and not is_installed_somewhere:
            new_assets.append(asset)
        elif needs_update:
            updatable_assets.append(asset)
        elif not known_ids and not is_installed_somewhere and (
            asset.id in selected_ids or (not selected_ids and asset.default_selected)
        ):
            # First-ever run with no installed packs yet -> notify available pack
            new_assets.append(asset)

    sig_parts = sorted(
        [f"new:{a.id}:{a.version}" for a in new_assets]
        + [f"upd:{a.id}:{a.version}" for a in updatable_assets]
    )
    return {
        "new_assets": new_assets,
        "updatable_assets": updatable_assets,
        "signature": "|".join(sig_parts),
    }
