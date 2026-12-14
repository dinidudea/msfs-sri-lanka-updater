"""Detect MSFS 2020 and MSFS 2024 Community folders from UserCfg.opt."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

_INSTALLED_PKG_RE = re.compile(r'^\s*InstalledPackagesPath\s+"([^"]+)"\s*$')


@dataclass(frozen=True)
class SimInstallation:
    sim_id: str        # "2020" or "2024"
    sim_name: str      # "MSFS 2020" or "MSFS 2024"
    edition: str       # "Steam" or "MS Store"
    user_cfg_path: Path
    packages_path: Path
    community_path: Path

    @property
    def community_exists(self) -> bool:
        return self.community_path.is_dir()


def parse_installed_packages_path(user_cfg_text: str) -> Path | None:
    """Extract InstalledPackagesPath from UserCfg.opt contents."""
    for line in user_cfg_text.splitlines():
        match = _INSTALLED_PKG_RE.match(line)
        if match:
            raw = match.group(1).strip()
            if raw:
                return Path(raw)
    return None


def default_user_cfg_candidates(
    appdata: str | None = None,
    localappdata: str | None = None,
) -> list[tuple[str, str, str, Path]]:
    """Return known (sim_id, sim_name, edition, UserCfg.opt Path) candidates on Windows."""
    app = Path(appdata or os.environ.get("APPDATA", ""))
    local = Path(localappdata or os.environ.get("LOCALAPPDATA", ""))

    candidates: list[tuple[str, str, str, Path]] = []
    if str(app):
        candidates.append(("2020", "MSFS 2020", "Steam", app / "Microsoft Flight Simulator" / "UserCfg.opt"))
        candidates.append(("2024", "MSFS 2024", "Steam", app / "Microsoft Flight Simulator 2024" / "UserCfg.opt"))
    if str(local):
        candidates.append(
            (
                "2020",
                "MSFS 2020",
                "MS Store",
                local / "Packages" / "Microsoft.FlightSimulator_8wekyb3d8bbwe" / "LocalCache" / "UserCfg.opt",
            )
        )
        candidates.append(
            (
                "2024",
                "MSFS 2024",
                "MS Store",
                local / "Packages" / "Microsoft.Limitless_8wekyb3d8bbwe" / "LocalCache" / "UserCfg.opt",
            )
        )
    return candidates


def detect_sim_installations(
    candidates: Iterable[tuple[str, str, str, Path]] | None = None,
) -> list[SimInstallation]:
    """Scan UserCfg.opt locations and return detected MSFS 2020 / 2024 installations."""
    found: list[SimInstallation] = []
    seen_communities: set[Path] = set()

    for sim_id, sim_name, edition, cfg_path in candidates or default_user_cfg_candidates():
        if not cfg_path.is_file():
            continue
        try:
            text = cfg_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        pkg_path = parse_installed_packages_path(text)
        if pkg_path is None:
            continue
        comm_path = pkg_path / "Community"
        norm = comm_path.resolve() if comm_path.exists() else comm_path
        if norm in seen_communities:
            continue
        seen_communities.add(norm)
        found.append(
            SimInstallation(
                sim_id=sim_id,
                sim_name=sim_name,
                edition=edition,
                user_cfg_path=cfg_path,
                packages_path=pkg_path,
                community_path=comm_path,
            )
        )
    return found
