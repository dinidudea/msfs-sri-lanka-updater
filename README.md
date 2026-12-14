# Sri Lanka Scenery Installer & Auto-Updater (MSFS 2020 & MSFS 2024)

Zero-setup Windows installer & auto-updater (`SriLankaSceneryInstaller.exe`) for **[Sri Lanka Detailed Scenery (`dinidudea/msfs-sri-lanka-scenery`)](https://github.com/dinidudea/msfs-sri-lanka-scenery)**.

---

## For Pilots (3 Simple Steps — No Technical Setup Needed)

1. **Download:** Grab **[SriLankaSceneryInstaller.exe](https://github.com/dinidudea/msfs-sri-lanka-updater/releases/latest/download/SriLankaSceneryInstaller.exe)** from [Releases](https://github.com/dinidudea/msfs-sri-lanka-updater/releases).
2. **Tick & Install:** Double-click `SriLankaSceneryInstaller.exe`—it automatically finds your **MSFS 2020** and **MSFS 2024** `Community` folders and pulls the live list of Sri Lanka scenery packs from GitHub. Tick the packs you want and click **Install / Update Ticked Assets**.
3. **Optional Auto-Updates:** Tick **Start on Windows boot** to get a Windows notification whenever new Sri Lanka locations or updates are released (or optionally auto-install updates on login). You can also click **Install App & Start Menu Shortcut** so it stays in your Windows Start Menu.

---

## Key Features

- **Dynamic Asset Catalog:** Pulls `catalog.json` live from `dinidudea/msfs-sri-lanka-scenery` so newly released Sri Lanka packs appear automatically with tick-boxes, descriptions, sizes, and update status.
- **Dual-Sim Detection:** Finds **MSFS 2020** and **MSFS 2024** (Steam & MS Store) via `UserCfg.opt`, plus custom / MSFS Addons Linker folders.
- **Start on Boot & Native Windows Notifications:** Registers under `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` (no Administrator/UAC prompt needed) and notifies you via Windows tray notifications when new packs or updates arrive.
- **Verified & Atomic Installs:** Verifies `SHA-256` checksums, blocks Zip Slip path traversal, and swaps packages atomically.

---

## Command Line (Optional for Power Users)

```powershell
python main.py --check
python main.py --update --sim both
python main.py --boot-check
python main.py --uninstall --sim 2020
```

---

## Development & Tests

Zero third-party runtime dependencies (pure Python standard library + Tkinter).

```powershell
python -m unittest discover -s tests -v
```

Tagging a release (`vX.Y.Z`) triggers GitHub Actions to build, smoke-test, and publish `SriLankaSceneryInstaller.exe`.
