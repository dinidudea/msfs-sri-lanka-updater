"""GitHub Releases + dynamic catalog client and streaming SHA256-verified downloader."""

from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from . import CATALOG_URL, SCENERY_REPO, UPDATER_REPO, __version__

USER_AGENT = f"SriLankaSceneryInstaller/{__version__}"


@dataclass(frozen=True)
class ReleaseManifest:
    version: str
    released_at: str
    asset_name: str
    download_url: str
    sha256: str
    size_bytes: int
    active_cells_count: int
    sim_compatibility: list[str]
    changelog: str


@dataclass(frozen=True)
class CatalogAsset:
    id: str
    name: str
    category: str
    description: str
    version: str
    release_tag: str
    asset_name: str
    download_url: str
    sha256: str
    size_bytes: int
    sim_compatibility: list[str] = field(default_factory=lambda: ["msfs2020", "msfs2024"])
    cells: list[str] = field(default_factory=list)
    locations: list[str] = field(default_factory=list)
    default_selected: bool = True


class NoReleaseError(RuntimeError):
    """Raised when no published GitHub release exists yet."""


def _http_get_json(url: str, timeout: float = 20.0) -> Any:
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": USER_AGENT,
            "Cache-Control": "no-cache",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise NoReleaseError("No published releases found yet on GitHub.") from exc
        raise RuntimeError(f"GitHub API request failed ({exc.code}): {exc.reason}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Network error contacting GitHub: {exc.reason}") from exc


def fetch_latest_scenery_manifest(repo: str = SCENERY_REPO, timeout: float = 20.0) -> ReleaseManifest:
    """Fetch and parse release-manifest.json from the latest scenery GitHub Release."""
    api_url = f"https://api.github.com/repos/{repo}/releases/latest"
    release = _http_get_json(api_url, timeout=timeout)
    assets = release.get("assets", [])

    manifest_asset = next((a for a in assets if a.get("name") == "release-manifest.json"), None)
    if manifest_asset is not None:
        raw = _http_get_json(manifest_asset["browser_download_url"], timeout=timeout)
        return ReleaseManifest(
            version=str(raw["version"]).lstrip("v"),
            released_at=str(raw.get("released_at", "")),
            asset_name=str(raw["asset_name"]),
            download_url=str(raw["download_url"]),
            sha256=str(raw["sha256"]).lower(),
            size_bytes=int(raw.get("size_bytes", 0)),
            active_cells_count=int(raw.get("active_cells_count", 0)),
            sim_compatibility=list(raw.get("sim_compatibility", ["msfs2020", "msfs2024"])),
            changelog=str(raw.get("changelog", "")),
        )

    zip_asset = next((a for a in assets if str(a.get("name", "")).endswith(".zip")), None)
    if zip_asset is None:
        raise NoReleaseError("Latest GitHub release has no release-manifest.json or .zip package.")

    tag = str(release.get("tag_name", "0.0.0")).lstrip("v")
    return ReleaseManifest(
        version=tag,
        released_at=str(release.get("published_at", "")),
        asset_name=str(zip_asset["name"]),
        download_url=str(zip_asset["browser_download_url"]),
        sha256="",
        size_bytes=int(zip_asset.get("size", 0)),
        active_cells_count=0,
        sim_compatibility=["msfs2020", "msfs2024"],
        changelog=str(release.get("body", "")),
    )


def parse_catalog_payload(payload: dict[str, Any]) -> list[CatalogAsset]:
    """Parse raw catalog.json dictionary into a list of CatalogAsset records."""
    out: list[CatalogAsset] = []
    for raw in payload.get("assets", []):
        out.append(
            CatalogAsset(
                id=str(raw["id"]),
                name=str(raw["name"]),
                category=str(raw.get("category", "Scenery")),
                description=str(raw.get("description", "")),
                version=str(raw["version"]).lstrip("v"),
                release_tag=str(raw.get("release_tag", f"v{str(raw['version']).lstrip('v')}")),
                asset_name=str(raw.get("asset_name", Path(str(raw["download_url"])).name)),
                download_url=str(raw["download_url"]),
                sha256=str(raw.get("sha256", "")).lower(),
                size_bytes=int(raw.get("size_bytes", 0)),
                sim_compatibility=list(raw.get("sim_compatibility", ["msfs2020", "msfs2024"])),
                cells=list(raw.get("cells", [])),
                locations=list(raw.get("locations", [])),
                default_selected=bool(raw.get("default_selected", True)),
            )
        )
    return out


def fetch_asset_catalog(
    catalog_url: str = CATALOG_URL,
    repo: str = SCENERY_REPO,
    timeout: float = 20.0,
) -> list[CatalogAsset]:
    """
    Dynamically fetch the available scenery assets catalog from GitHub.
    Falls back to the latest GitHub Release manifest if catalog.json is unavailable.
    """
    sep = "&" if "?" in catalog_url else "?"
    busted_url = f"{catalog_url}{sep}t={int(time.time())}"
    try:
        raw = _http_get_json(busted_url, timeout=timeout)
        assets = parse_catalog_payload(raw)
        if assets:
            return assets
    except Exception:
        pass

    manifest = fetch_latest_scenery_manifest(repo=repo, timeout=timeout)
    return [
        CatalogAsset(
            id="dinidu-scenery-srilanka",
            name="Sri Lanka Core Scenery Pack",
            category="Core Scenery",
            description=manifest.changelog or "Detailed Sri Lanka scenery for MSFS 2020 & MSFS 2024.",
            version=manifest.version,
            release_tag=f"v{manifest.version}",
            asset_name=manifest.asset_name,
            download_url=manifest.download_url,
            sha256=manifest.sha256,
            size_bytes=manifest.size_bytes,
            sim_compatibility=manifest.sim_compatibility,
            cells=[],
            locations=[],
            default_selected=True,
        )
    ]


def fetch_latest_updater_tag(repo: str = UPDATER_REPO, timeout: float = 10.0) -> str | None:
    """Return latest updater version tag (or None if unreachable / no releases)."""
    try:
        release = _http_get_json(f"https://api.github.com/repos/{repo}/releases/latest", timeout=timeout)
        return str(release.get("tag_name", "")).lstrip("v") or None
    except Exception:
        return None


def download_and_verify(
    url: str,
    dest_path: Path,
    expected_sha256: str = "",
    progress_cb: Callable[[int, int], None] | None = None,
    timeout: float = 60.0,
) -> Path:
    """Download a file while streaming SHA-256 verification."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    digest = hashlib.sha256()
    downloaded = 0

    with urllib.request.urlopen(req, timeout=timeout) as resp:
        total = int(resp.headers.get("Content-Length") or 0)
        with dest_path.open("wb") as fh:
            while True:
                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                fh.write(chunk)
                digest.update(chunk)
                downloaded += len(chunk)
                if progress_cb is not None:
                    progress_cb(downloaded, total)

    actual_sha = digest.hexdigest().lower()
    if expected_sha256 and actual_sha != expected_sha256.lower():
        dest_path.unlink(missing_ok=True)
        raise ValueError(
            f"SHA-256 mismatch! Expected {expected_sha256.lower()}, got {actual_sha}."
        )
    return dest_path
