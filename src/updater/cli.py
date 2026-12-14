"""CLI entry point for the Sri Lanka MSFS 2020 & MSFS 2024 Scenery Auto-Updater."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

from . import PACKAGE_ID, __version__
from .github_client import NoReleaseError, download_and_verify, fetch_latest_scenery_manifest
from .gui import launch_gui
from .installer import (
    install_zip_to_community,
    is_newer_version,
    read_installed_state,
    uninstall_from_community,
)
from .sim_detect import detect_sim_installations


def _resolve_targets(sim: str, community_dir: Path | None) -> list[tuple[Path, str]]:
    if community_dir is not None:
        return [(community_dir, "Custom")]
    installs = detect_sim_installations()
    targets: list[tuple[Path, str]] = []
    for inst in installs:
        if sim == "both" or inst.sim_id == sim:
            targets.append((inst.community_path, f"{inst.sim_name} ({inst.edition})"))
    return targets


def _cmd_check(targets: list[tuple[Path, str]], as_json: bool) -> int:
    installed_summary: list[dict[str, Any]] = []
    for comm_path, label in targets:
        state = read_installed_state(comm_path)
        installed_summary.append(
            {
                "target": label,
                "community_path": str(comm_path),
                "installed_version": state["version"] if state else None,
            }
        )

    latest_info: dict[str, Any] | None = None
    no_release = False
    error_msg: str | None = None
    try:
        manifest = fetch_latest_scenery_manifest()
        latest_info = {
            "version": manifest.version,
            "asset_name": manifest.asset_name,
            "size_bytes": manifest.size_bytes,
            "active_cells_count": manifest.active_cells_count,
            "sim_compatibility": manifest.sim_compatibility,
        }
    except NoReleaseError as exc:
        no_release = True
        error_msg = str(exc)
    except Exception as exc:
        error_msg = str(exc)

    payload = {
        "updater_version": __version__,
        "package_id": PACKAGE_ID,
        "targets": installed_summary,
        "latest_release": latest_info,
        "no_release_published": no_release,
        "error": error_msg,
    }

    if as_json:
        print(json.dumps(payload, indent=2))
    else:
        print(f"Sri Lanka Scenery Auto-Updater v{__version__}")
        for t in installed_summary:
            ver = t["installed_version"] or "Not installed"
            print(f"  - {t['target']}: {ver} ({t['community_path']})")
        if not installed_summary:
            print("  - No MSFS 2020/2024 Community folders detected.")
        if latest_info:
            print(f"Latest GitHub release: v{latest_info['version']} ({latest_info['asset_name']})")
        elif no_release:
            print("Latest GitHub release: None published yet.")
        else:
            print(f"Latest GitHub release check error: {error_msg}")

    return 0 if (latest_info is not None or no_release) else 1


def _cmd_update(targets: list[tuple[Path, str]], force: bool) -> int:
    if not targets:
        print("No matching MSFS 2020/2024 Community folder found. Pass --community-dir.", file=sys.stderr)
        return 1
    try:
        manifest = fetch_latest_scenery_manifest()
    except NoReleaseError as exc:
        print(str(exc))
        return 0

    needs_update = [
        (comm, label, read_installed_state(comm))
        for comm, label in targets
    ]
    if not force and all(
        st is not None and not is_newer_version(manifest.version, st.get("version"))
        for _, _, st in needs_update
    ):
        print(f"All selected targets are already up to date (v{manifest.version}).")
        return 0

    with tempfile.TemporaryDirectory() as tmp:
        zip_path = Path(tmp) / manifest.asset_name
        print(f"Downloading {manifest.asset_name} ...")
        download_and_verify(manifest.download_url, zip_path, expected_sha256=manifest.sha256)
        for comm, label, _ in needs_update:
            install_zip_to_community(
                zip_path=zip_path,
                community_dir=comm,
                version=manifest.version,
                sha256=manifest.sha256,
                active_cells_count=manifest.active_cells_count,
            )
            print(f"Installed v{manifest.version} to {label} ({comm}).")
    return 0


def _cmd_uninstall(targets: list[tuple[Path, str]]) -> int:
    if not targets:
        print("No matching MSFS 2020/2024 Community folder found.", file=sys.stderr)
        return 1
    for comm, label in targets:
        removed = uninstall_from_community(comm)
        status = "removed" if removed else "not installed"
        print(f"{label}: {status} ({comm})")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Free public auto-updater for Sri Lanka Detailed Scenery (MSFS 2020 & 2024)."
    )
    parser.add_argument("--version", action="store_true", help="Print updater version and exit")
    parser.add_argument("--check", action="store_true", help="Check installed & latest release versions")
    parser.add_argument("--update", action="store_true", help="Download and install latest scenery release")
    parser.add_argument("--uninstall", action="store_true", help="Remove scenery package from target(s)")
    parser.add_argument("--force", action="store_true", help="Re-install even if already on latest version")
    parser.add_argument("--sim", choices=["2020", "2024", "both"], default="both")
    parser.add_argument("--community-dir", type=Path, default=None, help="Explicit Community / Addons Linker folder")
    parser.add_argument("--json", action="store_true", help="Output JSON for --check")
    return parser


def main(argv: list[str] | None = None) -> int:
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")

    parser = build_parser()
    args = parser.parse_args(argv)

    if args.version:
        print(__version__)
        return 0

    if not (args.check or args.update or args.uninstall):
        return launch_gui()

    targets = _resolve_targets(args.sim, args.community_dir)
    if args.check:
        return _cmd_check(targets, as_json=args.json)
    if args.update:
        return _cmd_update(targets, force=args.force)
    if args.uninstall:
        return _cmd_uninstall(targets)
    return 0
