# Code Signing Policy

Free code signing provided by SignPath.io, certificate by SignPath Foundation.

## Publisher Notice

Because the open-source code signing certificate is issued to the **SignPath Foundation**, Windows SmartScreen and File Properties will display **SignPath Foundation** as the digital signature publisher on signed releases rather than an individual developer name.

## What Gets Signed

- **Signed Binary:** `SriLankaSceneryInstaller.exe` — the native Windows `.NET 8` WPF installer and auto-updater built from this public repository (`https://github.com/dinidudea/msfs-sri-lanka-updater`).
- **Exclusions:** Third-party runtime libraries embedded inside the official `.NET 8` self-contained runtime host are not separately re-signed outside the single-file bundle output, and no unrelated third-party binaries or installers are submitted for signing.

## Build and Release Provenance

- **Automated CI Only:** Official release binaries are built exclusively on clean GitHub-hosted Windows runners (`windows-latest`) using `.github/workflows/ci-and-release.yml` with deterministic compilation (`<Deterministic>true</Deterministic>` and `<ContinuousIntegrationBuild>true</ContinuousIntegrationBuild>`).
- **No Local Release Builds:** Locally built developer binaries are never submitted for SignPath Foundation signing or uploaded to public GitHub Releases.
- **Hardware Key Isolation:** Private signing keys are stored and managed strictly inside SignPath Hardware Security Modules (HSMs). Project maintainers never have access to exportable private key material.

## Team Roles & Permissions

All contributors with commit, review, or signing approval privileges are required to protect their GitHub and SignPath accounts with Two-Factor Authentication (2FA).

- **Committers and Reviewers:** `@dinidudea`
- **Approvers:** `@dinidudea`

External pull requests are reviewed and approved by a maintainer before being merged into `main` or tagged for release.

## Privacy Policy

`SriLankaSceneryInstaller.exe` does **not** collect telemetry, analytics, crash reports, advertising identifiers, or personal user data.

All network requests made by the application are read-only HTTPS calls to public GitHub endpoints (`raw.githubusercontent.com`, `api.github.com`, and `github.com`) solely to fetch the scenery catalog (`dinidudea/msfs-sri-lanka-scenery`) and verify/download scenery packages. Configuration preferences (selected packs, custom MSFS Community folder paths, and auto-update preferences) are stored exclusively on the user's local machine under `%LOCALAPPDATA%\SriLankaSceneryUpdater\config.json`.

## Verification

Users can verify the authenticity and integrity of any release download:

1. **Digital Signature:** Right-click `SriLankaSceneryInstaller.exe` → **Properties** → **Digital Signatures** tab and inspect the signer certificate (**SignPath Foundation**).
2. **SHA-256 Checksum:** Download `SriLankaSceneryInstaller.exe.sha256` from the same GitHub Release and verify in PowerShell:
   ```powershell
   Get-FileHash .\SriLankaSceneryInstaller.exe -Algorithm SHA256
   Get-Content .\SriLankaSceneryInstaller.exe.sha256
   ```
