# Sri Lanka MSFS Scenery — Native Windows Installer & Auto-Updater

A native **Windows 11/10 (.NET 8 WPF)** desktop application (`SriLankaSceneryInstaller.exe`) for installing and auto-updating public **Sri Lanka MSFS Scenery** packages (`dinidudea/msfs-sri-lanka-scenery`) for **Microsoft Flight Simulator 2020** and **Microsoft Flight Simulator 2024**.

## Features

- **Native Windows UI:** Built with C# / .NET 8 WPF with Windows 11 Mica backdrop, automatic Light & Dark mode matching Windows settings, and crisp Per-Monitor V2 DPI scaling.
- **Zero Prerequisites:** Ships as a single self-contained `.exe` — no .NET runtime, Python, or admin rights needed.
- **Live Scenery Catalog & Tick-Boxes:** Dynamically fetches [`catalog.json`](https://raw.githubusercontent.com/dinidudea/msfs-sri-lanka-scenery/main/catalog.json), displaying tickable cards per scenery pack (`Up to date`, `Update available`, `NEW in catalog`).
- **Auto-Detects MSFS 2020 & MSFS 2024:** Reads Steam and MS Store `UserCfg.opt` automatically, plus lets you browse for custom or MSFS Addons Linker folders via the native Windows folder picker.
- **Start on Windows Boot & Native Notifications:** Optional one-click registration under `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` (`--boot-check`) using native Windows tray notifications (`NotifyIcon`), with optional quiet auto-install.
- **Safe Atomic Installs & Junction Protection:** Streams downloads with SHA-256 verification, blocks Zip Slip paths, and unlinks developer `mklink /J` junctions safely without touching source packages.

## Included Scenery Locations

Browse the full location gallery with coordinates and release notes at **[msfs-sri-lanka-scenery/LOCATIONS.md](https://github.com/dinidudea/msfs-sri-lanka-scenery/blob/main/LOCATIONS.md)** (pulled dynamically from [`catalog.json`](https://raw.githubusercontent.com/dinidudea/msfs-sri-lanka-scenery/main/catalog.json)):

| # | Location | Version | Size | Grid Cells | Sim Compatibility | Highlights |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | **[Barberyn Island (Beruwala Lighthouse)](https://github.com/dinidudea/msfs-sri-lanka-scenery/blob/main/LOCATIONS.md#1-barberyn-island-beruwala-lighthouse)** | `v1` | ~50.6 MB (combined pack) | `LK_R068_C135`, `LK_R068_C136` | MSFS 2020, MSFS 2024 | 34 m Barberyn Island Lighthouse (5+ nm rotating `Fl W 20s` beacon), 7 colonial/landing buildings, stone jetty, `Palm_Tree` tropical foliage, & ZL20 aerial |
| 2 | **[Ruwanweli Maha Seya (Anuradhapura)](https://github.com/dinidudea/msfs-sri-lanka-scenery/blob/main/LOCATIONS.md#2-ruwanweli-maha-seya-anuradhapura)** | `v1` | ~50.6 MB (combined pack) | `LK_R277_C183`, `LK_R276_C183` | MSFS 2020, MSFS 2024 | Canonical *Bubbulakara* 103 m stupa, 344-elephant *Eth Paura*, 4 corner chaityas, *Dhathu Mandiraya*, *North Pond*, stock exclusions, 5+ nm night lights, & ZL20 aerial |

![Barberyn Island (Beruwala Lighthouse) in MSFS](https://raw.githubusercontent.com/dinidudea/msfs-sri-lanka-scenery/main/docs/screenshots/barberyn-island.jpg)
*Barberyn Island (`v0`) in Microsoft Flight Simulator — installed and kept up to date automatically via `SriLankaSceneryInstaller.exe`.*

## Download & Run

Download the latest `SriLankaSceneryInstaller.exe` from [GitHub Releases](https://github.com/dinidudea/msfs-sri-lanka-updater/releases) and double-click it.

### Windows SmartScreen Notice & Checksum Verification

While open-source Authenticode signing / SmartScreen reputation is building, Windows or your browser may show an **Unknown Publisher** / **Windows protected your PC** prompt when you run a newly released `.exe`:

1. Click **More info**.
2. Click **Run anyway**.

*(This app is 100% open source and built reproducibly in GitHub Actions directly from this repository.)*

To verify your download against the published SHA-256 checksum (`SriLankaSceneryInstaller.exe.sha256` on the same release page):

```powershell
Get-FileHash .\SriLankaSceneryInstaller.exe -Algorithm SHA256
Get-Content .\SriLankaSceneryInstaller.exe.sha256
```

## Code Signing

Free code signing provided by SignPath.io, certificate by SignPath Foundation. See [CODE_SIGNING_POLICY.md](CODE_SIGNING_POLICY.md) and [docs/SIGNING_SETUP.md](docs/SIGNING_SETUP.md).

### CLI Modes

```powershell
SriLankaSceneryInstaller.exe --version
SriLankaSceneryInstaller.exe --self-test smoke.json
SriLankaSceneryInstaller.exe --check --json
SriLankaSceneryInstaller.exe --update
SriLankaSceneryInstaller.exe --boot-check
SriLankaSceneryInstaller.exe --uninstall
```

## Build from Source

Requires **.NET 8 SDK** on Windows (`win-x64`):

```powershell
dotnet test SriLankaSceneryInstaller.sln -c Release
dotnet publish src/App/SriLankaSceneryInstaller.csproj -c Release -r win-x64 --self-contained true -p:PublishSingleFile=true -p:IncludeNativeLibrariesForSelfExtract=true -p:EnableCompressionInSingleFile=true -o dist
```
