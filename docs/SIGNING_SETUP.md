# Code Signing & SmartScreen Resolution Guide

Windows SmartScreen warns when users download an unsigned `.exe` from GitHub Releases (*"Windows protected your PC"* / browser unverified download prompt). This repository's GitHub Actions workflow (`.github/workflows/ci-and-release.yml`) is pre-wired for **all three** publicly trusted Windows Authenticode signing methods, plus automatic SHA-256 checksum generation.

---

## Option A (Recommended Free OSS): SignPath Foundation

[SignPath Foundation](https://signpath.org/) provides free Authenticode code signing certificates stored in HSMs for qualifying open-source projects.

### 1. Submit Your OSS Application
1. Apply at **https://signpath.org/** (Open Source program).
2. Provide these project details:
   - **Repository:** `https://github.com/dinidudea/msfs-sri-lanka-updater`
   - **License:** MIT (`LICENSE`)
   - **Code Signing Policy URL:** `https://github.com/dinidudea/msfs-sri-lanka-updater/blob/main/CODE_SIGNING_POLICY.md`
   - **GitHub Actions Workflow:** `.github/workflows/ci-and-release.yml`
   - **Artifact Uploaded for Signing:** `SriLankaSceneryInstaller-unsigned-win-x64` (`SriLankaSceneryInstaller.exe`)
3. Ensure GitHub 2FA is enabled on your account (`@dinidudea`).

### 2. Configure GitHub Secrets & Variables (Once Approved)
In `dinidudea/msfs-sri-lanka-updater` → **Settings → Secrets and variables → Actions**:
- **Secrets:**
  - `SIGNPATH_API_TOKEN` — API token from your SignPath project/CI user
  - `SIGNPATH_ORGANIZATION_ID` — Your SignPath Organization ID (GUID)
- **Variables (optional overrides):**
  - `SIGNPATH_PROJECT_SLUG` — defaults to `msfs-sri-lanka-updater` if omitted
  - `SIGNPATH_SIGNING_POLICY_SLUG` — defaults to `release-signing` if omitted

Once `SIGNPATH_API_TOKEN` is set, pushing a `v*` tag automatically signs `SriLankaSceneryInstaller.exe` via `signpath/github-action-submit-signing-request@v3`, verifies `(Get-AuthenticodeSignature ...).Status -eq 'Valid'`, computes `.sha256`, and attaches the signed binary to GitHub Releases.

---

## Option B: Microsoft Artifact Signing (Azure Trusted Signing)

Microsoft Artifact Signing gives immediate SmartScreen reputation from Microsoft's root program.

Configure **Secrets**:
- `AZURE_CLIENT_ID`
- `AZURE_TENANT_ID`
- `AZURE_SUBSCRIPTION_ID`

Configure **Variables**:
- `AZURE_SIGNING_ENDPOINT` (e.g., `https://eus.codesigning.azure.net/`)
- `AZURE_SIGNING_ACCOUNT`
- `AZURE_SIGNING_PROFILE`

*(Leave `SIGNPATH_API_TOKEN` unset so the workflow selects Azure Artifact Signing.)*

---

## Option C: Commercial PFX Certificate (`signtool.exe`)

If you hold a commercial Authenticode PFX certificate:

1. Convert your `.pfx` to base64:
   ```powershell
   [Convert]::ToBase64String([IO.File]::ReadAllBytes("path\to\cert.pfx")) | Set-Clipboard
   ```
2. Add **Secrets** to GitHub Actions:
   - `CODESIGN_PFX_BASE64`
   - `CODESIGN_PFX_PASSWORD`

*(Leave `SIGNPATH_API_TOKEN` and `AZURE_SIGNING_ENDPOINT` unset.)*

---

## Immediate SmartScreen Clearing for Any Release

Whether signed with a fresh open-source certificate or currently unsigned, you can ask Microsoft Defender / SmartScreen to clear a newly released binary immediately:

1. Download `SriLankaSceneryInstaller.exe` from the latest GitHub Release.
2. Open **https://www.microsoft.com/en-us/wdsi/filesubmission**.
3. Select **Software developer** → upload `SriLankaSceneryInstaller.exe` → state it is clean open-source flight simulator scenery tooling (`dinidudea/msfs-sri-lanka-updater`) that is triggering a SmartScreen false positive / unknown publisher warning.
