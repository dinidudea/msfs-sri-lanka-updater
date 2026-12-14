# Sri Lanka Scenery Auto-Updater (MSFS 2020 & MSFS 2024)

Free, lightweight Windows desktop & CLI auto-updater for **[Sri Lanka Detailed Scenery (`dinidudea/msfs-sri-lanka-scenery`)](https://github.com/dinidudea/msfs-sri-lanka-scenery)**.

---

## Features

- **Automatic Dual-Sim Detection:** Finds both **MSFS 2020** and **MSFS 2024** (Steam & Microsoft Store editions) via `UserCfg.opt` `InstalledPackagesPath`.
- **Addons Linker Support:** Browse or pass any custom `Community` or Addons Linker folder.
- **Verified Downloads:** Downloads directly from public GitHub Releases and verifies `SHA-256` checksums against `release-manifest.json`.
- **Safe Atomic Updates:** Extracts to a staging folder (with Zip Slip path-traversal protection) before replacing `dinidu-scenery-srilanka`.
- **Optional Background Update Checks:** Toggle a Windows Task Scheduler job to check for updates at sign-in (or run `main.py --update` anytime).

---

## Usage

### Desktop App (GUI)
Run the prebuilt `SriLankaSceneryUpdater.exe` from [Releases](https://github.com/dinidudea/msfs-sri-lanka-updater/releases) or launch from source with Python 3.10+:
```powershell
python main.py
```

### Command Line (CLI)
```powershell
python main.py --check
python main.py --update --sim both
python main.py --update --sim 2020
python main.py --update --community-dir "D:\MSFS_Addons\SriLanka"
python main.py --uninstall --sim 2020
```

---

## Development & Tests

Zero third-party runtime dependencies (pure Python standard library + Tkinter).

```powershell
python -m unittest discover -s tests -v
```

Tagging a release (`vX.Y.Z`) triggers GitHub Actions to build and publish a standalone `SriLankaSceneryUpdater.exe`.
