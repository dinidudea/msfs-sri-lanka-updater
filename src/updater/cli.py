"""CLI entry point for Sri Lanka MSFS 2020 & MSFS 2024 Scenery Installer & Auto-Updater."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

from . import APP_NAME, __version__
from .github_client import CatalogAsset, NoReleaseError, download_and_verify, fetch_asset_catalog
from .gui import launch_gui
from .installer import (
    evaluate_catalog_updates,
    install_asset_zip,
    is_newer_version,
    load_user_config,
    read_community_assets_state,
    save_user_config,
    uninstall_asset,
)
from .notifications import send_windows_notification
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


def _filter_assets(catalog: list[CatalogAsset], asset_ids: list[str] | None) -> list[CatalogAsset]:
    if asset_ids:
        wanted = set(asset_ids)
        return [a for a in catalog if a.id in wanted]
    return [a for a in catalog if a.default_selected] or catalog


def _cmd_check(targets: list[tuple[Path, str]], as_json: bool) -> int:
    installed_summary: list[dict[str, Any]] = []
    for comm_path, label in targets:
        assets_state = read_community_assets_state(comm_path)
        installed_summary.append(
            {
                "target": label,
                "community_path": str(comm_path),
                "installed_assets": assets_state,
            }
        )

    catalog_info: list[dict[str, Any]] = []
    no_release = False
    error_msg: str | None = None
    try:
        catalog = fetch_asset_catalog()
        for a in catalog:
            catalog_info.append(
                {
                    "id": a.id,
                    "name": a.name,
                    "category": a.category,
                    "version": a.version,
                    "asset_name": a.asset_name,
                    "size_bytes": a.size_bytes,
                    "cells": a.cells,
                    "sim_compatibility": a.sim_compatibility,
                }
            )
    except NoReleaseError as exc:
        no_release = True
        error_msg = str(exc)
    except Exception as exc:
        error_msg = str(exc)

    payload = {
        "updater_version": __version__,
        "app_name": APP_NAME,
        "targets": installed_summary,
        "available_assets": catalog_info,
        "no_release_published": no_release,
        "error": error_msg,
    }

    if as_json:
        print(json.dumps(payload, indent=2))
    else:
        print(f"Sri Lanka Scenery Installer & Updater v{__version__}")
        for t in installed_summary:
            packs = t["installed_assets"]
            desc = ", ".join(f"{k}=v{v['version']}" for k, v in packs.items()) or "None"
            print(f"  - {t['target']}: {desc} ({t['community_path']})")
        if not installed_summary:
            print("  - No MSFS 2020/2024 Community folders detected.")
        if catalog_info:
            print("Available scenery assets:")
            for a in catalog_info:
                print(f"  * [{a['id']}] {a['name']} (v{a['version']}, {a['size_bytes'] / (1024*1024):.2f} MB)")
        elif no_release:
            print("Available scenery assets: None published yet.")
        else:
            print(f"Catalog check error: {error_msg}")

    return 0 if (catalog_info or no_release) else 1


def _cmd_update(targets: list[tuple[Path, str]], asset_ids: list[str] | None, force: bool) -> int:
    if not targets:
        print("No matching MSFS 2020/2024 Community folder found. Pass --community-dir.", file=sys.stderr)
        return 1
    try:
        catalog = fetch_asset_catalog()
    except NoReleaseError as exc:
        print(str(exc))
        return 0

    selected = _filter_assets(catalog, asset_ids)
    if not selected:
        print("No matching assets found in catalog.", file=sys.stderr)
        return 1

    for asset in selected:
        pending_targets: list[tuple[Path, str]] = []
        for comm, label in targets:
            st = read_community_assets_state(comm).get(asset.id)
            if force or st is None or is_newer_version(asset.version, st.get("version")):
                pending_targets.append((comm, label))

        if not pending_targets:
            print(f"[{asset.id}] Already up to date (v{asset.version}) on all selected targets.")
            continue

        with tempfile.TemporaryDirectory() as tmp:
            zip_path = Path(tmp) / asset.asset_name
            print(f"Downloading {asset.asset_name} ...")
            download_and_verify(asset.download_url, zip_path, expected_sha256=asset.sha256)
            for comm, label in pending_targets:
                install_asset_zip(
                    zip_path=zip_path,
                    community_dir=comm,
                    asset_id=asset.id,
                    version=asset.version,
                    sha256=asset.sha256,
                    active_cells_count=len(asset.cells),
                )
                print(f"Installed {asset.id} v{asset.version} to {label} ({comm}).")
    return 0


def _cmd_uninstall(targets: list[tuple[Path, str]], asset_ids: list[str] | None) -> int:
    if not targets:
        print("No matching MSFS 2020/2024 Community folder found.", file=sys.stderr)
        return 1
    ids = asset_ids or ["dinidu-scenery-srilanka"]
    for aid in ids:
        for comm, label in targets:
            removed = uninstall_asset(comm, aid)
            status = "removed" if removed else "not installed"
            print(f"{label} [{aid}]: {status} ({comm})")
    return 0


def _cmd_boot_check() -> int:
    """Silent startup check: notify user (or auto-install if opted in) when new/updated assets exist."""
    cfg = load_user_config()
    targets = _resolve_targets("both", None)
    for custom in cfg.get("custom_dirs", []):
        p = Path(custom)
        if p.is_dir():
            targets.append((p, "Custom"))

    target_dirs = [p for p, _ in targets]
    if not target_dirs:
        return 0

    try:
        catalog = fetch_asset_catalog()
    except Exception:
        return 0

    selected_ids = set(cfg.get("selected_asset_ids", []))
    known_ids = set(cfg.get("known_asset_ids", []))
    eval_res = evaluate_catalog_updates(catalog, target_dirs, selected_ids, known_ids)

    new_assets: list[CatalogAsset] = eval_res["new_assets"]
    updatable_assets: list[CatalogAsset] = eval_res["updatable_assets"]
    signature: str = eval_res["signature"]

    if cfg.get("auto_install_on_boot") and updatable_assets:
        installed_names: list[str] = []
        for asset in updatable_assets:
            if selected_ids and asset.id not in selected_ids:
                continue
            try:
                with tempfile.TemporaryDirectory() as tmp:
                    zip_path = Path(tmp) / asset.asset_name
                    download_and_verify(asset.download_url, zip_path, expected_sha256=asset.sha256)
                    for comm in target_dirs:
                        st = read_community_assets_state(comm).get(asset.id)
                        if st is not None and is_newer_version(asset.version, st.get("version")):
                            install_asset_zip(
                                zip_path=zip_path,
                                community_dir=comm,
                                asset_id=asset.id,
                                version=asset.version,
                                sha256=asset.sha256,
                                active_cells_count=len(asset.cells),
                            )
                    installed_names.append(f"{asset.name} (v{asset.version})")
            except Exception:
                pass
        if installed_names:
            send_windows_notification(
                "Sri Lanka Scenery Auto-Updated",
                "Updated: " + ", ".join(installed_names),
            )

    elif signature and signature != cfg.get("last_notified_signature", ""):
        msgs: list[str] = []
        if updatable_assets:
            msgs.append(f"{len(updatable_assets)} update(s) ready")
        if new_assets:
            msgs.append(f"{len(new_assets)} new scenery pack(s) available")
        if msgs:
            send_windows_notification(
                "Sri Lanka Scenery Update Available",
                " & ".join(msgs) + ". Open Sri Lanka Scenery Auto-Updater to install.",
            )
            cfg["last_notified_signature"] = signature

    cfg["known_asset_ids"] = sorted(known_ids | {a.id for a in catalog})
    save_user_config(cfg)
    return 0


def _cmd_self_test(out_path: Path) -> int:
    installs = detect_sim_installations()
    report = {
        "app_name": APP_NAME,
        "version": __version__,
        "detected_installs": len(installs),
        "status": "ok",
    }
    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Free public installer & auto-updater for Sri Lanka Detailed Scenery (MSFS 2020 & 2024)."
    )
    parser.add_argument("--version", action="store_true", help="Print version and exit")
    parser.add_argument("--check", action="store_true", help="Check installed & dynamic catalog assets")
    parser.add_argument("--update", action="store_true", help="Download and install selected/default assets")
    parser.add_argument("--uninstall", action="store_true", help="Remove selected assets from target(s)")
    parser.add_argument("--boot-check", action="store_true", help="Silent startup check with Windows notification")
    parser.add_argument("--self-test", type=Path, default=None, help="Run smoke self-test and write JSON report")
    parser.add_argument("--asset", action="append", default=None, help="Specific catalog asset ID (repeatable)")
    parser.add_argument("--force", action="store_true", help="Re-install even if already on latest version")
    parser.add_argument("--sim", choices=["2020", "2024", "both"], default="both")
    parser.add_argument("--community-dir", type=Path, default=None, help="Explicit Community / Addons Linker folder")
    parser.add_argument("--json", action="store_true", help="Output JSON for --check")
    return parser


def main(argv: list[str] | None = None) -> int:
    if sys.platform == "win32":
        if sys.stdout is not None:
            sys.stdout.reconfigure(encoding="utf-8")
        if sys.stderr is not None:
            sys.stderr.reconfigure(encoding="utf-8")

    parser = build_parser()
    args = parser.parse_args(argv)

    if args.version:
        print(__version__)
        return 0
    if args.self_test is not None:
        return _cmd_self_test(args.self_test)
    if args.boot_check:
        return _cmd_boot_check()

    if not (args.check or args.update or args.uninstall):
        return launch_gui()

    targets = _resolve_targets(args.sim, args.community_dir)
    if args.check:
        return _cmd_check(targets, as_json=args.json)
    if args.update:
        return _cmd_update(targets, asset_ids=args.asset, force=args.force)
    if args.uninstall:
        return _cmd_uninstall(targets, asset_ids=args.asset)
    return 0
