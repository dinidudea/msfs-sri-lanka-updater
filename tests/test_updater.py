"""Unit tests for the Sri Lanka Scenery Installer & Dynamic Auto-Updater."""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

UPDATER_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = UPDATER_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from updater.cli import main as cli_main
from updater.github_client import (
    CatalogAsset,
    download_and_verify,
    fetch_asset_catalog,
    parse_catalog_payload,
)
from updater.installer import (
    evaluate_catalog_updates,
    install_asset_zip,
    install_zip_to_community,
    is_newer_version,
    load_user_config,
    read_community_assets_state,
    read_installed_state,
    save_user_config,
    uninstall_from_community,
)
from updater.sim_detect import detect_sim_installations, parse_installed_packages_path


class TestUpdater(unittest.TestCase):
    def test_parse_usercfg_installed_packages_path(self) -> None:
        sample = (
            'Version 66\n'
            '{\n\tAdapter "RTX"\n}\n'
            'InstalledPackagesPath "C:\\Users\\Pilot User\\AppData\\Roaming\\Microsoft Flight Simulator"\n'
        )
        parsed = parse_installed_packages_path(sample)
        self.assertEqual(parsed, Path(r"C:\Users\Pilot User\AppData\Roaming\Microsoft Flight Simulator"))

    def test_detect_both_2020_and_2024_installations(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg2020 = root / "2020" / "UserCfg.opt"
            cfg2024 = root / "2024" / "UserCfg.opt"
            pkg2020 = root / "Packages2020"
            pkg2024 = root / "Packages2024"
            (pkg2020 / "Community").mkdir(parents=True)
            (pkg2024 / "Community").mkdir(parents=True)
            cfg2020.parent.mkdir(parents=True)
            cfg2024.parent.mkdir(parents=True)

            cfg2020.write_text(f'InstalledPackagesPath "{pkg2020}"\n', encoding="utf-8")
            cfg2024.write_text(f'InstalledPackagesPath "{pkg2024}"\n', encoding="utf-8")

            installs = detect_sim_installations(
                candidates=[
                    ("2020", "MSFS 2020", "Steam", cfg2020),
                    ("2024", "MSFS 2024", "MS Store", cfg2024),
                ]
            )
            self.assertEqual(len(installs), 2)
            self.assertEqual({i.sim_id for i in installs}, {"2020", "2024"})
            self.assertTrue(all(i.community_exists for i in installs))

    def test_version_comparison(self) -> None:
        self.assertTrue(is_newer_version("0.2.0", "0.1.0"))
        self.assertTrue(is_newer_version("1", "0"))
        self.assertTrue(is_newer_version("1.0.0", None))
        self.assertFalse(is_newer_version("0.1.0", "0.1.0"))
        self.assertFalse(is_newer_version("0.1.0", "0.2.0"))

    def test_atomic_install_upgrade_and_uninstall(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            comm = tmp_path / "Community"
            comm.mkdir()

            zip_v1 = tmp_path / "pkg_v1.zip"
            with zipfile.ZipFile(zip_v1, "w") as zf:
                zf.writestr("dinidu-scenery-srilanka/manifest.json", '{"package_version":"0.1.0"}')
                zf.writestr("dinidu-scenery-srilanka/layout.json", '{"content":[]}')

            install_zip_to_community(zip_v1, comm, version="0.1.0", sha256="abc", active_cells_count=2)
            state = read_installed_state(comm)
            self.assertIsNotNone(state)
            self.assertEqual(state["version"], "0.1.0")
            self.assertTrue((comm / "dinidu-scenery-srilanka" / "manifest.json").is_file())

            # Upgrade to 0.2.0
            zip_v2 = tmp_path / "pkg_v2.zip"
            with zipfile.ZipFile(zip_v2, "w") as zf:
                zf.writestr("dinidu-scenery-srilanka/manifest.json", '{"package_version":"0.2.0"}')
                zf.writestr("dinidu-scenery-srilanka/layout.json", '{"content":[]}')
                zf.writestr("dinidu-scenery-srilanka/scenery/vcri.bgl", "bgl")

            install_zip_to_community(zip_v2, comm, version="0.2.0", sha256="def", active_cells_count=5)
            state2 = read_installed_state(comm)
            self.assertEqual(state2["version"], "0.2.0")
            self.assertTrue((comm / "dinidu-scenery-srilanka" / "scenery" / "vcri.bgl").is_file())

            # Uninstall
            self.assertTrue(uninstall_from_community(comm))
            self.assertFalse((comm / "dinidu-scenery-srilanka").exists())
            self.assertIsNone(read_installed_state(comm))

    def test_zip_slip_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            comm = tmp_path / "Community"
            comm.mkdir()
            bad_zip = tmp_path / "evil.zip"
            with zipfile.ZipFile(bad_zip, "w") as zf:
                zf.writestr("../escaped.txt", "bad")

            with self.assertRaises(ValueError):
                install_zip_to_community(bad_zip, comm, version="0.1.0")
            self.assertFalse((tmp_path / "escaped.txt").exists())

    def test_download_sha256_verification(self) -> None:
        payload = b"sri-lanka-scenery-zip-bytes"
        good_sha = hashlib.sha256(payload).hexdigest()

        class _FakeResp:
            headers = {"Content-Length": str(len(payload))}

            def __init__(self, data: bytes) -> None:
                self._buf = [data, b""]

            def read(self, _n: int) -> bytes:
                return self._buf.pop(0)

            def __enter__(self) -> "_FakeResp":
                return self

            def __exit__(self, *_args) -> None:
                return None

        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "out.zip"
            with patch("urllib.request.urlopen", return_value=_FakeResp(payload)):
                download_and_verify("https://example.invalid/a.zip", dest, expected_sha256=good_sha)
            self.assertTrue(dest.is_file())

            dest_bad = Path(tmp) / "bad.zip"
            with patch("urllib.request.urlopen", return_value=_FakeResp(payload)):
                with self.assertRaises(ValueError):
                    download_and_verify("https://example.invalid/a.zip", dest_bad, expected_sha256="0" * 64)
            self.assertFalse(dest_bad.exists())

    def test_dynamic_catalog_parse_and_update_evaluation(self) -> None:
        payload = {
            "assets": [
                {
                    "id": "dinidu-scenery-srilanka",
                    "name": "Core Pack",
                    "version": "1",
                    "download_url": "https://example.invalid/core.zip",
                    "sha256": "aaa",
                    "size_bytes": 1000,
                },
                {
                    "id": "dinidu-srilanka-mattala",
                    "name": "Mattala Airport",
                    "version": "0.1.0",
                    "download_url": "https://example.invalid/vcri.zip",
                    "sha256": "bbb",
                    "size_bytes": 2000,
                },
            ]
        }
        assets = parse_catalog_payload(payload)
        self.assertEqual(len(assets), 2)

        with patch("updater.github_client._http_get_json", return_value=payload):
            fetched = fetch_asset_catalog("https://example.invalid/catalog.json")
        self.assertEqual([a.id for a in fetched], ["dinidu-scenery-srilanka", "dinidu-srilanka-mattala"])

        with tempfile.TemporaryDirectory() as tmp:
            comm = Path(tmp) / "Community"
            comm.mkdir()
            zip_core = Path(tmp) / "core.zip"
            with zipfile.ZipFile(zip_core, "w") as zf:
                zf.writestr("dinidu-scenery-srilanka/manifest.json", "{}")
            install_asset_zip(zip_core, comm, asset_id="dinidu-scenery-srilanka", version="0")

            # Legacy/multi-asset state readable
            self.assertIn("dinidu-scenery-srilanka", read_community_assets_state(comm))

            # Known old asset only -> detects core update (0 -> 1) AND mattala as NEW asset
            ev = evaluate_catalog_updates(
                catalog=assets,
                community_dirs=[comm],
                selected_ids={"dinidu-scenery-srilanka"},
                known_ids={"dinidu-scenery-srilanka"},
            )
            self.assertEqual([a.id for a in ev["updatable_assets"]], ["dinidu-scenery-srilanka"])
            self.assertEqual([a.id for a in ev["new_assets"]], ["dinidu-srilanka-mattala"])

    def test_user_config_and_self_test_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.json"
            cfg = load_user_config(cfg_path)
            cfg["selected_asset_ids"] = ["dinidu-scenery-srilanka"]
            cfg["auto_install_on_boot"] = True
            save_user_config(cfg, cfg_path)
            loaded = load_user_config(cfg_path)
            self.assertEqual(loaded["selected_asset_ids"], ["dinidu-scenery-srilanka"])
            self.assertTrue(loaded["auto_install_on_boot"])

            smoke = Path(tmp) / "smoke.json"
            rc = cli_main(["--self-test", str(smoke)])
            self.assertEqual(rc, 0)
            data = json.loads(smoke.read_text(encoding="utf-8"))
            self.assertEqual(data["status"], "ok")


if __name__ == "__main__":
    unittest.main()
