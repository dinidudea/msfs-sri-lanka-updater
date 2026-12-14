# Sri Lanka MSFS Scenery — Native Windows Installer & Auto-Updater

A native **Windows 11/10 (.NET 8 WPF)** desktop application (`SriLankaSceneryInstaller.exe`) for installing and auto-updating public **Sri Lanka MSFS Scenery** packages (`dinidudea/msfs-sri-lanka-scenery`) for **Microsoft Flight Simulator 2020** and **Microsoft Flight Simulator 2024**.

## Features

- **Native Windows UI:** Built with C# / .NET 8 WPF with Windows 11 Mica backdrop, automatic Light & Dark mode matching Windows settings, and crisp Per-Monitor V2 DPI scaling.
- **Zero Prerequisites:** Ships as a single self-contained `.exe` — no .NET runtime, Python, or admin rights needed.
- **Live Scenery Catalog & Tick-Boxes:** Dynamically fetches [`catalog.json`](https://raw.githubusercontent.com/dinidudea/msfs-sri-lanka-scenery/main/catalog.json), displaying tickable cards per scenery pack (`Up to date`, `Update available`, `NEW in catalog`).
- **Auto-Detects MSFS 2020 & MSFS 2024:** Reads Steam and MS Store `UserCfg.opt` automatically, plus lets you browse for custom or MSFS Addons Linker folders via the native Windows folder picker.
- **Start on Windows Boot & Native Notifications:** Optional one-click registration under `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` (`--boot-check`) using native Windows tray notifications (`NotifyIcon`), with optional quiet auto-install.
- **Safe Atomic Installs & Junction Protection:** Streams downloads with SHA-256 verification, blocks Zip Slip paths, and unlinks developer `mklink /J` junctions safely without touching source packages.

## Download & Run

Download the latest `SriLankaSceneryInstaller.exe` from [GitHub Releases](https://github.com/dinidudea/msfs-sri-lanka-updater/releases) and double-click it.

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
