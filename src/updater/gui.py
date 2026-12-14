"""Tkinter desktop GUI for the Sri Lanka MSFS 2020 & MSFS 2024 Scenery Auto-Updater."""

from __future__ import annotations

import tempfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import __version__
from .github_client import NoReleaseError, download_and_verify, fetch_latest_scenery_manifest
from .installer import (
    install_zip_to_community,
    is_auto_check_registered,
    is_newer_version,
    read_installed_state,
    register_auto_check_task,
    uninstall_from_community,
    unregister_auto_check_task,
)
from .sim_detect import SimInstallation, detect_sim_installations


class UpdaterApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(f"Sri Lanka Scenery Auto-Updater v{__version__}")
        self.root.geometry("680x500")
        self.root.minsize(620, 460)

        self.installs: list[SimInstallation] = []
        self.target_vars: list[tuple[tk.BooleanVar, Path, str]] = []
        self.custom_dirs: list[Path] = []
        self.latest_manifest = None

        self._build_ui()
        self._refresh_targets()
        self.check_updates_async()

    def _build_ui(self) -> None:
        pad = {"padx": 12, "pady": 6}
        header = ttk.Frame(self.root)
        header.pack(fill="x", **pad)
        ttk.Label(
            header,
            text="Sri Lanka Detailed Scenery — Auto-Updater",
            font=("Segoe UI", 14, "bold"),
        ).pack(anchor="w")
        ttk.Label(
            header,
            text="Free & open scenery for MSFS 2020 & MSFS 2024 (dinidudea/msfs-sri-lanka-scenery)",
        ).pack(anchor="w")

        # Sim targets frame
        targets_box = ttk.LabelFrame(self.root, text="Detected Simulator Community Folders")
        targets_box.pack(fill="x", **pad)
        self.targets_frame = ttk.Frame(targets_box)
        self.targets_frame.pack(fill="x", padx=8, pady=6)

        add_btn_row = ttk.Frame(targets_box)
        add_btn_row.pack(fill="x", padx=8, pady=(0, 6))
        ttk.Button(
            add_btn_row,
            text="Add Custom / Addons Linker Folder...",
            command=self._add_custom_folder,
        ).pack(side="left")

        # Status frame
        status_box = ttk.LabelFrame(self.root, text="Release Status")
        status_box.pack(fill="x", **pad)
        self.status_var = tk.StringVar(value="Checking GitHub Releases...")
        ttk.Label(status_box, textvariable=self.status_var, wraplength=620).pack(
            anchor="w", padx=8, pady=6
        )

        self.progress = ttk.Progressbar(self.root, mode="determinate", maximum=100)
        self.progress.pack(fill="x", **pad)

        # Actions row
        btn_row = ttk.Frame(self.root)
        btn_row.pack(fill="x", **pad)
        self.check_btn = ttk.Button(btn_row, text="Check for Updates", command=self.check_updates_async)
        self.check_btn.pack(side="left", padx=(0, 6))

        self.install_btn = ttk.Button(
            btn_row, text="Install / Update Selected", command=self.install_selected_async
        )
        self.install_btn.pack(side="left", padx=(0, 6))

        self.uninstall_btn = ttk.Button(
            btn_row, text="Uninstall Selected", command=self.uninstall_selected
        )
        self.uninstall_btn.pack(side="left")

        self.auto_var = tk.BooleanVar(value=is_auto_check_registered())
        ttk.Checkbutton(
            btn_row,
            text="Auto-update on Windows login",
            variable=self.auto_var,
            command=self._toggle_auto_check,
        ).pack(side="right")

        # Log console
        log_box = ttk.LabelFrame(self.root, text="Activity Log")
        log_box.pack(fill="both", expand=True, **pad)
        self.log_text = tk.Text(log_box, height=9, state="disabled", wrap="word")
        self.log_text.pack(fill="both", expand=True, padx=6, pady=6)

    def _log(self, msg: str) -> None:
        def _append() -> None:
            self.log_text.configure(state="normal")
            self.log_text.insert("end", msg + "\n")
            self.log_text.see("end")
            self.log_text.configure(state="disabled")

        self.root.after(0, _append)

    def _refresh_targets(self) -> None:
        for child in self.targets_frame.winfo_children():
            child.destroy()
        self.target_vars.clear()
        self.installs = detect_sim_installations()

        for inst in self.installs:
            state = read_installed_state(inst.community_path)
            installed_ver = state["version"] if state else "Not installed"
            var = tk.BooleanVar(value=True)
            label = f"{inst.sim_name} ({inst.edition}) — Installed: {installed_ver}\n    {inst.community_path}"
            ttk.Checkbutton(self.targets_frame, text=label, variable=var).pack(anchor="w", pady=2)
            self.target_vars.append((var, inst.community_path, inst.sim_name))

        for custom in self.custom_dirs:
            state = read_installed_state(custom)
            installed_ver = state["version"] if state else "Not installed"
            var = tk.BooleanVar(value=True)
            label = f"Custom Folder — Installed: {installed_ver}\n    {custom}"
            ttk.Checkbutton(self.targets_frame, text=label, variable=var).pack(anchor="w", pady=2)
            self.target_vars.append((var, custom, "Custom"))

        if not self.target_vars:
            ttk.Label(
                self.targets_frame,
                text="No MSFS 2020 or MSFS 2024 installation detected automatically. Use 'Add Custom Folder...' above.",
            ).pack(anchor="w")

    def _add_custom_folder(self) -> None:
        chosen = filedialog.askdirectory(title="Select Community or Addons Linker Folder")
        if chosen:
            path = Path(chosen)
            if path not in self.custom_dirs:
                self.custom_dirs.append(path)
                self._refresh_targets()

    def _selected_paths(self) -> list[tuple[Path, str]]:
        return [(path, label) for var, path, label in self.target_vars if var.get()]

    def _toggle_auto_check(self) -> None:
        try:
            if self.auto_var.get():
                register_auto_check_task()
                self._log("Enabled Windows logon auto-update scheduled task.")
            else:
                unregister_auto_check_task()
                self._log("Disabled Windows logon auto-update scheduled task.")
        except Exception as exc:
            self.auto_var.set(is_auto_check_registered())
            messagebox.showerror("Task Scheduler Error", str(exc))

    def check_updates_async(self) -> None:
        self.status_var.set("Checking GitHub Releases...")
        threading.Thread(target=self._check_worker, daemon=True).start()

    def _check_worker(self) -> None:
        try:
            manifest = fetch_latest_scenery_manifest()
            self.latest_manifest = manifest
            msg = (
                f"Latest release: v{manifest.version} | "
                f"Active grid cells: {manifest.active_cells_count} | "
                f"Size: {manifest.size_bytes / (1024 * 1024):.2f} MB"
            )
            self.root.after(0, lambda: self.status_var.set(msg))
            self._log(f"Found release v{manifest.version} ({manifest.asset_name}).")
        except NoReleaseError:
            self.latest_manifest = None
            self.root.after(
                0,
                lambda: self.status_var.set(
                    "Connected to GitHub, but no scenery releases have been published yet."
                ),
            )
            self._log("No published scenery releases found yet.")
        except Exception as exc:
            self.root.after(0, lambda: self.status_var.set(f"Update check failed: {exc}"))
            self._log(f"Error checking updates: {exc}")

    def install_selected_async(self) -> None:
        targets = self._selected_paths()
        if not targets:
            messagebox.showwarning("No Target", "Select at least one Community folder.")
            return
        if self.latest_manifest is None:
            messagebox.showinfo(
                "No Release Available",
                "No scenery release is currently available to download.",
            )
            return
        self.install_btn.configure(state="disabled")
        threading.Thread(target=self._install_worker, args=(targets,), daemon=True).start()

    def _install_worker(self, targets: list[tuple[Path, str]]) -> None:
        manifest = self.latest_manifest
        assert manifest is not None
        try:
            with tempfile.TemporaryDirectory() as tmp:
                zip_path = Path(tmp) / manifest.asset_name
                self._log(f"Downloading {manifest.asset_name} ...")

                def on_progress(done: int, total: int) -> None:
                    pct = (done * 100.0 / total) if total > 0 else 0.0
                    self.root.after(0, lambda p=pct: self.progress.configure(value=p))

                download_and_verify(
                    manifest.download_url,
                    zip_path,
                    expected_sha256=manifest.sha256,
                    progress_cb=on_progress,
                )
                self._log("SHA-256 checksum verified.")

                for comm_path, label in targets:
                    state = read_installed_state(comm_path)
                    current = state["version"] if state else None
                    if current and not is_newer_version(manifest.version, current):
                        self._log(f"{label}: already up to date (v{current}). Re-installing cleanly...")
                    install_zip_to_community(
                        zip_path=zip_path,
                        community_dir=comm_path,
                        version=manifest.version,
                        sha256=manifest.sha256,
                        active_cells_count=manifest.active_cells_count,
                    )
                    self._log(f"Installed v{manifest.version} to {label} ({comm_path}).")

            self.root.after(0, self._refresh_targets)
            self.root.after(0, lambda: self.progress.configure(value=100))
            self.root.after(0, lambda: self.status_var.set(f"Installed v{manifest.version} successfully."))
        except Exception as exc:
            self._log(f"Install failed: {exc}")
            self.root.after(0, lambda: messagebox.showerror("Install Error", str(exc)))
        finally:
            self.root.after(0, lambda: self.install_btn.configure(state="normal"))

    def uninstall_selected(self) -> None:
        targets = self._selected_paths()
        if not targets:
            messagebox.showwarning("No Target", "Select at least one Community folder.")
            return
        for comm_path, label in targets:
            removed = uninstall_from_community(comm_path)
            if removed:
                self._log(f"Uninstalled from {label} ({comm_path}).")
            else:
                self._log(f"Nothing to uninstall in {label} ({comm_path}).")
        self._refresh_targets()


def launch_gui() -> int:
    root = tk.Tk()
    UpdaterApp(root)
    root.mainloop()
    return 0
