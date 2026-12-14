"""Tkinter installer & dynamic asset auto-updater GUI for MSFS 2020 & MSFS 2024."""

from __future__ import annotations

import tempfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import __version__
from .github_client import (
    CatalogAsset,
    NoReleaseError,
    download_and_verify,
    fetch_asset_catalog,
    fetch_latest_updater_tag,
)
from .installer import (
    disable_start_on_boot,
    enable_start_on_boot,
    evaluate_catalog_updates,
    install_asset_zip,
    install_self_and_shortcut,
    is_newer_version,
    is_self_installed,
    is_start_on_boot_enabled,
    load_user_config,
    read_community_assets_state,
    save_user_config,
    uninstall_asset,
)
from .notifications import send_windows_notification
from .sim_detect import detect_sim_installations


class UpdaterApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(f"Sri Lanka Scenery Installer & Updater v{__version__}")
        self.root.geometry("760x660")
        self.root.minsize(680, 580)

        self.config = load_user_config()
        self.custom_dirs: list[Path] = [
            Path(p) for p in self.config.get("custom_dirs", []) if p
        ]
        self.target_vars: list[tuple[tk.BooleanVar, Path, str]] = []
        self.catalog: list[CatalogAsset] = []
        self.asset_vars: dict[str, tk.BooleanVar] = {}

        self._build_ui()
        self._refresh_targets()
        self.refresh_catalog_async()

    def _build_ui(self) -> None:
        pad = {"padx": 12, "pady": 5}

        # Header
        header = ttk.Frame(self.root)
        header.pack(fill="x", **pad)
        ttk.Label(
            header,
            text="Sri Lanka Detailed Scenery — Installer & Auto-Updater",
            font=("Segoe UI", 14, "bold"),
        ).pack(anchor="w")
        ttk.Label(
            header,
            text="Free & open scenery for MSFS 2020 & MSFS 2024 · Live catalog from GitHub",
        ).pack(anchor="w")

        # Update / notification banner
        self.banner_var = tk.StringVar(value="Checking available scenery assets on GitHub...")
        self.banner_label = ttk.Label(
            self.root,
            textvariable=self.banner_var,
            foreground="#0b5394",
            font=("Segoe UI", 9, "bold"),
            wraplength=720,
        )
        self.banner_label.pack(fill="x", padx=14, pady=(2, 4))

        # 1. Simulator Community folders
        targets_box = ttk.LabelFrame(self.root, text="1. Target Simulator Community Folders")
        targets_box.pack(fill="x", **pad)
        self.targets_frame = ttk.Frame(targets_box)
        self.targets_frame.pack(fill="x", padx=8, pady=4)

        add_btn_row = ttk.Frame(targets_box)
        add_btn_row.pack(fill="x", padx=8, pady=(0, 6))
        ttk.Button(
            add_btn_row,
            text="Add Custom / Addons Linker Folder...",
            command=self._add_custom_folder,
        ).pack(side="left")

        # 2. Dynamic Available Assets (tick-box list)
        assets_box = ttk.LabelFrame(
            self.root, text="2. Available Sri Lanka Scenery Assets (Tick to Install / Update)"
        )
        assets_box.pack(fill="both", expand=True, **pad)

        toolbar = ttk.Frame(assets_box)
        toolbar.pack(fill="x", padx=8, pady=(4, 2))
        ttk.Button(toolbar, text="Tick All", command=self._tick_all_assets).pack(side="left", padx=(0, 6))
        ttk.Button(toolbar, text="Untick All", command=self._untick_all_assets).pack(side="left", padx=(0, 6))
        ttk.Button(toolbar, text="Refresh Assets List", command=self.refresh_catalog_async).pack(side="left")

        canvas_wrap = ttk.Frame(assets_box)
        canvas_wrap.pack(fill="both", expand=True, padx=8, pady=4)
        self.assets_canvas = tk.Canvas(canvas_wrap, highlightthickness=0, height=165)
        scrollbar = ttk.Scrollbar(canvas_wrap, orient="vertical", command=self.assets_canvas.yview)
        self.assets_inner = ttk.Frame(self.assets_canvas)

        self.assets_inner.bind(
            "<Configure>",
            lambda _e: self.assets_canvas.configure(scrollregion=self.assets_canvas.bbox("all")),
        )
        self._canvas_window = self.assets_canvas.create_window(
            (0, 0), window=self.assets_inner, anchor="nw"
        )
        self.assets_canvas.bind(
            "<Configure>",
            lambda e: self.assets_canvas.itemconfigure(self._canvas_window, width=e.width),
        )
        self.assets_canvas.configure(yscrollcommand=scrollbar.set)
        self.assets_canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # 3. Startup & App Installation Options
        opts_box = ttk.LabelFrame(self.root, text="3. Auto-Update & Windows Integration")
        opts_box.pack(fill="x", **pad)

        self.boot_var = tk.BooleanVar(value=is_start_on_boot_enabled())
        ttk.Checkbutton(
            opts_box,
            text="Start on Windows boot and notify me when new assets or updates are available",
            variable=self.boot_var,
            command=self._toggle_start_on_boot,
        ).pack(anchor="w", padx=8, pady=(4, 2))

        boot_row2 = ttk.Frame(opts_box)
        boot_row2.pack(fill="x", padx=8, pady=(0, 6))
        self.auto_install_var = tk.BooleanVar(
            value=bool(self.config.get("auto_install_on_boot", False))
        )
        ttk.Checkbutton(
            boot_row2,
            text="Silently auto-install updates for ticked assets on boot",
            variable=self.auto_install_var,
            command=self._save_preferences,
        ).pack(side="left")

        self.self_install_btn = ttk.Button(
            boot_row2,
            text=self._self_install_label(),
            command=self._install_self_shortcut,
        )
        self.self_install_btn.pack(side="right")

        # Progress bar + primary action buttons
        self.progress = ttk.Progressbar(self.root, mode="determinate", maximum=100)
        self.progress.pack(fill="x", **pad)

        btn_row = ttk.Frame(self.root)
        btn_row.pack(fill="x", **pad)
        self.install_btn = ttk.Button(
            btn_row,
            text="Install / Update Ticked Assets",
            command=self.install_ticked_async,
        )
        self.install_btn.pack(side="left", padx=(0, 8))

        self.uninstall_btn = ttk.Button(
            btn_row,
            text="Uninstall Ticked Assets",
            command=self.uninstall_ticked,
        )
        self.uninstall_btn.pack(side="left")

        # Activity log
        log_box = ttk.LabelFrame(self.root, text="Activity Log")
        log_box.pack(fill="both", expand=False, **pad)
        self.log_text = tk.Text(log_box, height=6, state="disabled", wrap="word")
        self.log_text.pack(fill="both", expand=True, padx=6, pady=4)

    def _self_install_label(self) -> str:
        return "Re-install Start Menu Shortcut" if is_self_installed() else "Install App & Start Menu Shortcut"

    def _log(self, msg: str) -> None:
        def _append() -> None:
            self.log_text.configure(state="normal")
            self.log_text.insert("end", msg + "\n")
            self.log_text.see("end")
            self.log_text.configure(state="disabled")

        self.root.after(0, _append)

    def _save_preferences(self) -> None:
        self.config["custom_dirs"] = [str(p) for p in self.custom_dirs]
        self.config["auto_install_on_boot"] = bool(self.auto_install_var.get())
        if self.asset_vars:
            self.config["selected_asset_ids"] = [
                aid for aid, var in self.asset_vars.items() if var.get()
            ]
        save_user_config(self.config)

    def _refresh_targets(self) -> None:
        prev_checked = {str(p): v.get() for v, p, _ in self.target_vars}
        for child in self.targets_frame.winfo_children():
            child.destroy()
        self.target_vars.clear()

        installs = detect_sim_installations()
        for inst in installs:
            state = read_community_assets_state(inst.community_path)
            count = len(state)
            var = tk.BooleanVar(value=prev_checked.get(str(inst.community_path), True))
            label = (
                f"{inst.sim_name} ({inst.edition}) — {count} pack(s) installed"
                f"  [{inst.community_path}]"
            )
            ttk.Checkbutton(self.targets_frame, text=label, variable=var).pack(anchor="w", pady=1)
            self.target_vars.append((var, inst.community_path, inst.sim_name))

        for custom in self.custom_dirs:
            state = read_community_assets_state(custom)
            var = tk.BooleanVar(value=prev_checked.get(str(custom), True))
            label = f"Custom Folder — {len(state)} pack(s) installed  [{custom}]"
            ttk.Checkbutton(self.targets_frame, text=label, variable=var).pack(anchor="w", pady=1)
            self.target_vars.append((var, custom, "Custom"))

        if not self.target_vars:
            ttk.Label(
                self.targets_frame,
                text="No MSFS 2020 or MSFS 2024 folder detected automatically. Click 'Add Custom Folder...' below.",
            ).pack(anchor="w")

    def _render_catalog_rows(self) -> None:
        for child in self.assets_inner.winfo_children():
            child.destroy()

        selected_saved = set(self.config.get("selected_asset_ids", []))
        known_saved = set(self.config.get("known_asset_ids", []))
        target_dirs = [path for _, path, _ in self.target_vars]
        states_by_dir = [read_community_assets_state(d) for d in target_dirs]

        new_vars: dict[str, tk.BooleanVar] = {}
        for asset in self.catalog:
            # Determine install & update status across target folders
            installed_vers = [st[asset.id]["version"] for st in states_by_dir if asset.id in st]
            if not installed_vers:
                if known_saved and asset.id not in known_saved:
                    status_txt = "NEW! Not installed"
                    status_color = "#0b5394"
                else:
                    status_txt = "Available (Not installed)"
                    status_color = "#444444"
            elif any(is_newer_version(asset.version, v) for v in installed_vers):
                status_txt = f"Update available! ({installed_vers[0]} -> v{asset.version})"
                status_color = "#b45309"
            else:
                status_txt = f"Up to date (v{installed_vers[0]})"
                status_color = "#15803d"

            if asset.id in self.asset_vars:
                checked = self.asset_vars[asset.id].get()
            elif selected_saved:
                checked = asset.id in selected_saved
            else:
                checked = asset.default_selected

            var = tk.BooleanVar(value=checked)
            new_vars[asset.id] = var

            row = ttk.Frame(self.assets_inner)
            row.pack(fill="x", pady=4, padx=2)

            cb = ttk.Checkbutton(
                row,
                text=f"{asset.name}  (v{asset.version} · {asset.size_bytes / (1024 * 1024):.1f} MB)",
                variable=var,
                command=self._save_preferences,
            )
            cb.pack(anchor="w")

            meta_line = f"    Status: {status_txt}  |  Category: {asset.category}  |  Sims: {', '.join(asset.sim_compatibility)}"
            ttk.Label(row, text=meta_line, foreground=status_color).pack(anchor="w")
            if asset.description:
                ttk.Label(
                    row,
                    text=f"    {asset.description}",
                    foreground="#555555",
                    wraplength=670,
                ).pack(anchor="w")
            ttk.Separator(self.assets_inner, orient="horizontal").pack(fill="x", pady=(4, 0))

        self.asset_vars = new_vars
        self._save_preferences()

    def _tick_all_assets(self) -> None:
        for var in self.asset_vars.values():
            var.set(True)
        self._save_preferences()

    def _untick_all_assets(self) -> None:
        for var in self.asset_vars.values():
            var.set(False)
        self._save_preferences()

    def _add_custom_folder(self) -> None:
        chosen = filedialog.askdirectory(title="Select Community or Addons Linker Folder")
        if chosen:
            path = Path(chosen)
            if path not in self.custom_dirs:
                self.custom_dirs.append(path)
                self._save_preferences()
                self._refresh_targets()
                self._render_catalog_rows()

    def _selected_paths(self) -> list[tuple[Path, str]]:
        return [(path, label) for var, path, label in self.target_vars if var.get()]

    def _selected_assets(self) -> list[CatalogAsset]:
        return [a for a in self.catalog if self.asset_vars.get(a.id) and self.asset_vars[a.id].get()]

    def _install_self_shortcut(self) -> None:
        try:
            dest = install_self_and_shortcut(create_desktop_shortcut=False)
            self.self_install_btn.configure(text=self._self_install_label())
            self._log(f"Installed Start Menu shortcut -> {dest}")
            messagebox.showinfo(
                "Installed",
                f"Start Menu shortcut created!\nApp location:\n{dest}",
            )
        except Exception as exc:
            messagebox.showerror("Install Shortcut Error", str(exc))

    def _toggle_start_on_boot(self) -> None:
        try:
            if self.boot_var.get():
                cmd = enable_start_on_boot()
                self.self_install_btn.configure(text=self._self_install_label())
                self._log(f"Enabled Start on Windows boot ({cmd}).")
            else:
                disable_start_on_boot()
                self._log("Disabled Start on Windows boot.")
        except Exception as exc:
            self.boot_var.set(is_start_on_boot_enabled())
            messagebox.showerror("Startup Setting Error", str(exc))

    def refresh_catalog_async(self) -> None:
        self.banner_var.set("Checking available Sri Lanka scenery assets on GitHub...")
        threading.Thread(target=self._refresh_catalog_worker, daemon=True).start()

    def _refresh_catalog_worker(self) -> None:
        try:
            catalog = fetch_asset_catalog()
            latest_updater = fetch_latest_updater_tag()
            self.catalog = catalog

            target_dirs = [path for _, path, _ in self.target_vars]
            eval_res = evaluate_catalog_updates(
                catalog=catalog,
                community_dirs=target_dirs,
                selected_ids=set(self.config.get("selected_asset_ids", [])),
                known_ids=set(self.config.get("known_asset_ids", [])),
            )

            parts = [f"{len(catalog)} asset pack(s) available online"]
            if eval_res["updatable_assets"]:
                parts.append(f"{len(eval_res['updatable_assets'])} update(s) ready")
            if eval_res["new_assets"]:
                parts.append(f"{len(eval_res['new_assets'])} new pack(s)")
            if latest_updater and is_newer_version(latest_updater, __version__):
                parts.append(f"Newer installer v{latest_updater} on GitHub")

            banner_msg = " · ".join(parts)
            self.root.after(0, lambda: self.banner_var.set(banner_msg))
            self.root.after(0, self._render_catalog_rows)
            self._log(f"Loaded dynamic catalog: {len(catalog)} asset pack(s).")

            # Record known asset IDs after rendering so genuinely new future assets are highlighted
            self.config["known_asset_ids"] = sorted({a.id for a in catalog})
            save_user_config(self.config)
        except NoReleaseError:
            self.catalog = []
            self.root.after(
                0,
                lambda: self.banner_var.set("Connected to GitHub — no scenery packs published yet."),
            )
            self._log("No published scenery packs found yet.")
        except Exception as exc:
            self.root.after(0, lambda: self.banner_var.set(f"Catalog check failed: {exc}"))
            self._log(f"Error loading catalog: {exc}")

    def install_ticked_async(self) -> None:
        targets = self._selected_paths()
        assets = self._selected_assets()
        if not targets:
            messagebox.showwarning("No Simulator Selected", "Tick at least one Community folder.")
            return
        if not assets:
            messagebox.showwarning("No Asset Selected", "Tick at least one Sri Lanka scenery asset to install.")
            return
        self.install_btn.configure(state="disabled")
        threading.Thread(target=self._install_worker, args=(targets, assets), daemon=True).start()

    def _install_worker(
        self,
        targets: list[tuple[Path, str]],
        assets: list[CatalogAsset],
    ) -> None:
        try:
            total_assets = len(assets)
            for idx, asset in enumerate(assets, start=1):
                with tempfile.TemporaryDirectory() as tmp:
                    zip_path = Path(tmp) / asset.asset_name
                    self._log(f"[{idx}/{total_assets}] Downloading {asset.name} (v{asset.version})...")

                    def on_progress(done: int, total: int, base_idx: int = idx) -> None:
                        frac = (done / total) if total > 0 else 0.0
                        pct = ((base_idx - 1 + frac) / total_assets) * 100.0
                        self.root.after(0, lambda p=pct: self.progress.configure(value=p))

                    download_and_verify(
                        asset.download_url,
                        zip_path,
                        expected_sha256=asset.sha256,
                        progress_cb=on_progress,
                    )
                    self._log(f"Verified SHA-256 for {asset.asset_name}.")

                    for comm_path, label in targets:
                        install_asset_zip(
                            zip_path=zip_path,
                            community_dir=comm_path,
                            asset_id=asset.id,
                            version=asset.version,
                            sha256=asset.sha256,
                            active_cells_count=len(asset.cells),
                        )
                        self._log(f"Installed {asset.id} v{asset.version} -> {label} ({comm_path}).")

            self.root.after(0, self._refresh_targets)
            self.root.after(0, self._render_catalog_rows)
            self.root.after(0, lambda: self.progress.configure(value=100))
            self.root.after(
                0,
                lambda: self.banner_var.set(f"Installed/updated {total_assets} asset pack(s) successfully!"),
            )
            send_windows_notification(
                "Sri Lanka Scenery Installed",
                f"Installed/updated {total_assets} Sri Lanka scenery pack(s) to MSFS.",
            )
        except Exception as exc:
            self._log(f"Install failed: {exc}")
            self.root.after(0, lambda: messagebox.showerror("Install Error", str(exc)))
        finally:
            self.root.after(0, lambda: self.install_btn.configure(state="normal"))

    def uninstall_ticked(self) -> None:
        targets = self._selected_paths()
        assets = self._selected_assets()
        if not targets or not assets:
            messagebox.showwarning("Selection Needed", "Select at least one folder and one ticked asset.")
            return
        for asset in assets:
            for comm_path, label in targets:
                if uninstall_asset(comm_path, asset.id):
                    self._log(f"Uninstalled {asset.id} from {label} ({comm_path}).")
                else:
                    self._log(f"{asset.id} was not installed in {label}.")
        self._refresh_targets()
        self._render_catalog_rows()


def launch_gui() -> int:
    root = tk.Tk()
    UpdaterApp(root)
    root.mainloop()
    return 0
