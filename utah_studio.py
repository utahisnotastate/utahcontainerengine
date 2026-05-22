"""
UTAH CONTAINER STUDIO (UCS) - INTEGRATED APP MANAGER & VIBE ENGINE
System: Zero-Daemon Graphical Enterprise Architecture
"""

import json
import re
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any, Dict, List, Optional, Tuple

from utah_deploy import UtahDeploymentController
from utah_parser import UtahConfigurationError

WORKSPACE_ROOT = Path(__file__).resolve().parent
PROJECT_DIRS = [WORKSPACE_ROOT / "projects", WORKSPACE_ROOT / "examples"]


class UtahStudioEngine:
    """Core logic bridge operating behind the visual dashboard layers."""

    def __init__(self, on_log=None):
        self.active_projects: Dict[str, Dict[str, Any]] = {}
        self.project_sources: Dict[str, Optional[Path]] = {}
        self.controller = UtahDeploymentController(on_log=on_log)

    def process_vibe_intent(self, natural_intent: str) -> Dict[str, Any]:
        """Translates conversational intent into a legacy service profile."""
        intent_lower = natural_intent.lower()

        profile: Dict[str, Any] = {
            "image": "nginx:alpine",
            "ports": ["8080:80"],
            "environment": {"STATUS": "AUTONOMOUS"},
            "volumes": ["./app_storage:/var/www/html"],
        }

        if any(k in intent_lower for k in ("db", "database", "postgres", "sql")):
            profile["image"] = "postgres:15-alpine"
            profile["ports"] = ["5432:5432"]
            profile["environment"] = {"POSTGRES_PASSWORD": "sovereign_pass"}
            profile["volumes"] = ["./db_data:/var/lib/postgresql/data"]
        elif any(k in intent_lower for k in ("api", "node", "express")):
            profile["image"] = "node:20-alpine"
            profile["ports"] = ["3000:3000"]
            profile["environment"] = {"NODE_ENV": "production"}
            profile["volumes"] = ["./api_storage:/app"]
        elif any(k in intent_lower for k in ("web", "site", "http", "nginx")):
            profile["image"] = "nginx:alpine"
            profile["ports"] = ["8080:80"]
            profile["volumes"] = ["./app_storage:/var/www/html"]

        host_port, container_port = self._extract_ports(natural_intent)
        if host_port and container_port:
            profile["ports"] = [f"{host_port}:{container_port}"]
        elif host_port:
            profile["ports"] = [f"{host_port}:{host_port}"]

        storage_path = self._extract_storage_path(natural_intent)
        if storage_path:
            mount = profile["volumes"][0].split(":")[-1]
            profile["volumes"] = [f"{storage_path}:{mount}"]

        return profile

    def _extract_ports(self, text: str) -> Tuple[Optional[int], Optional[int]]:
        mapping = re.search(r"(\d{2,5})\s*:\s*(\d{2,5})", text)
        if mapping:
            return int(mapping.group(1)), int(mapping.group(2))

        on_port = re.search(
            r"(?:port|listen(?:ing)?\s+on)\s*(\d{2,5})", text, re.IGNORECASE
        )
        if on_port:
            host = int(on_port.group(1))
            return host, 80
        return None, None

    def _extract_storage_path(self, text: str) -> Optional[str]:
        inside = re.search(
            r"(?:inside|from|using)\s+(\./[\w./-]+)", text, re.IGNORECASE
        )
        if inside:
            return inside.group(1)
        direct = re.search(r"(\./[\w./-]+)", text)
        if direct:
            return direct.group(1)
        return None

    def register_project(
        self, name: str, config: Dict[str, Any], source: Optional[Path] = None
    ) -> None:
        self.active_projects[name] = config
        self.project_sources[name] = source

    def discover_workspace_projects(self) -> List[str]:
        discovered = self.controller.discover_manifests(*PROJECT_DIRS)
        names: List[str] = []
        for name, path in discovered.items():
            try:
                services = self.controller.load_manifest_file(path)
                project_name, config = next(iter(services.items()))
                display = f"{name}" if name == project_name else f"{name} ({project_name})"
                self.register_project(display, config, path)
                names.append(display)
            except (UtahConfigurationError, json.JSONDecodeError, OSError):
                continue
        return names


class UtahStudioGUI:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Utah Container Studio v1.0")
        self.root.geometry("1100x700")
        self.engine = UtahStudioEngine(on_log=self._log_console)
        self._selected_project: Optional[str] = None

        self.style = ttk.Style()
        self.style.theme_use("clam")
        self._apply_visual_theme()
        self._build_dashboard_layout()
        self._refresh_project_tree()

    def _apply_visual_theme(self) -> None:
        self.root.configure(bg="#121212")
        self.style.configure(".", background="#121212", foreground="#E0E0E0")
        self.style.configure("TFrame", background="#1E1E1E")
        self.style.configure(
            "TLabel",
            background="#1E1E1E",
            foreground="#E0E0E0",
            font=("Segoe UI", 10),
        )
        self.style.configure(
            "Header.TLabel",
            background="#1E1E1E",
            foreground="#00FF66",
            font=("Segoe UI", 14, "bold"),
        )
        self.style.configure(
            "TButton",
            background="#2D2D2D",
            foreground="#E0E0E0",
            borderwidth=0,
            font=("Segoe UI", 10, "bold"),
        )
        self.style.map(
            "TButton",
            background=[("active", "#00FF66"), ("pressed", "#00CC52")],
            foreground=[("active", "#121212")],
        )

    def _build_dashboard_layout(self) -> None:
        self.root.columnconfigure(0, weight=1)
        self.root.columnconfigure(1, weight=3)
        self.root.rowconfigure(0, weight=1)

        left_panel = ttk.Frame(self.root, padding=10, style="TFrame")
        left_panel.grid(row=0, column=0, sticky="nsew", padx=5, pady=5)

        ttk.Label(left_panel, text="Project Manager", style="Header.TLabel").pack(
            anchor="w", pady=5
        )

        tree_frame = ttk.Frame(left_panel)
        tree_frame.pack(fill="both", expand=True, pady=5)

        self.project_tree = ttk.Treeview(
            tree_frame, columns=("status",), show="tree headings", height=16
        )
        self.project_tree.heading("#0", text="Workspace")
        self.project_tree.heading("status", text="State")
        self.project_tree.column("status", width=90, anchor="center")
        self.project_tree.pack(side="left", fill="both", expand=True)
        self.project_tree.bind("<<TreeviewSelect>>", self._on_project_select)

        scroll = ttk.Scrollbar(tree_frame, orient="vertical", command=self.project_tree.yview)
        self.project_tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")

        left_btns = ttk.Frame(left_panel)
        left_btns.pack(fill="x", pady=5)
        ttk.Button(left_btns, text="Refresh", command=self._refresh_project_tree).pack(
            side="left", padx=2
        )
        ttk.Button(left_btns, text="Import JSON", command=self._import_manifest).pack(
            side="left", padx=2
        )

        right_panel = ttk.Frame(self.root, padding=10, style="TFrame")
        right_panel.grid(row=0, column=1, sticky="nsew", padx=5, pady=5)

        ttk.Label(right_panel, text="Vibe Coding Canvas", style="Header.TLabel").pack(
            anchor="w", pady=5
        )
        ttk.Label(
            right_panel,
            text="Describe your desired system deployment state in plain language:",
        ).pack(anchor="w")

        self.vibe_input = tk.Text(
            right_panel,
            height=6,
            bg="#1A1A1A",
            fg="#00FF66",
            insertbackground="#E0E0E0",
            borderwidth=0,
            font=("Consolas", 11),
            padx=10,
            pady=10,
        )
        self.vibe_input.pack(fill="x", pady=5)
        self.vibe_input.insert(
            "1.0",
            "Set up an isolated web server running on port 8080 that maps file content inside ./app_storage",
        )

        btn_frame = ttk.Frame(right_panel)
        btn_frame.pack(fill="x", pady=5)
        ttk.Button(
            btn_frame, text="Compile & Build Intent", command=self._handle_vibe_compile
        ).pack(side="right", padx=5)

        hub = ttk.Frame(right_panel)
        hub.pack(fill="x", pady=10)
        ttk.Label(hub, text="Direct Execution Hub", style="Header.TLabel").pack(
            side="left"
        )
        self.status_indicator = tk.Label(
            hub,
            text="● STOPPED",
            bg="#1E1E1E",
            fg="#FF5555",
            font=("Segoe UI", 11, "bold"),
        )
        self.status_indicator.pack(side="right", padx=10)

        ttk.Label(
            right_panel, text="Isolated Sandbox Environment Monitor", style="Header.TLabel"
        ).pack(anchor="w", pady=5)

        self.status_text = tk.Text(
            right_panel,
            bg="#1A1A1A",
            fg="#E0E0E0",
            borderwidth=0,
            font=("Consolas", 10),
            state="disabled",
            padx=10,
            pady=10,
        )
        self.status_text.pack(fill="both", expand=True, pady=5)

        control_frame = ttk.Frame(right_panel)
        control_frame.pack(fill="x", pady=5)
        self.start_btn = ttk.Button(
            control_frame,
            text="Run Production Sandbox",
            command=self._execute_active_sandbox,
            state="disabled",
        )
        self.start_btn.pack(side="left", padx=5)
        self.stop_btn = ttk.Button(
            control_frame,
            text="Dissolve Sandbox",
            command=self._stop_active_sandbox,
            state="disabled",
        )
        self.stop_btn.pack(side="left", padx=5)

    def _log_console(self, text: str) -> None:
        def append() -> None:
            self.status_text.configure(state="normal")
            self.status_text.insert(tk.END, f">> {text}\n")
            self.status_text.see(tk.END)
            self.status_text.configure(state="disabled")

        if threading_is_main():
            append()
        else:
            self.root.after(0, append)

    def _set_status_light(self, running: bool) -> None:
        if running:
            self.status_indicator.configure(text="● RUNNING", fg="#00FF66")
        else:
            self.status_indicator.configure(text="● STOPPED", fg="#FF5555")

    def _refresh_project_tree(self) -> None:
        for item in self.project_tree.get_children():
            self.project_tree.delete(item)

        for name in self.engine.active_projects:
            self._upsert_tree_item(name)

        for name in self.engine.discover_workspace_projects():
            self._upsert_tree_item(name)

        self._log_console("Project Manager refreshed.")

    def _upsert_tree_item(self, name: str) -> None:
        state = "Running" if self.engine.controller.is_running(name) else "Stopped"
        if self.project_tree.exists(name):
            self.project_tree.item(name, text=name, values=(state,))
        else:
            self.project_tree.insert("", "end", iid=name, text=name, values=(state,))

    def _import_manifest(self) -> None:
        path = filedialog.askopenfilename(
            title="Import deployment manifest",
            filetypes=[("JSON manifests", "*.json"), ("All files", "*.*")],
        )
        if not path:
            return
        try:
            services = self.engine.controller.load_manifest_file(Path(path))
            project_name, config = next(iter(services.items()))
            display = Path(path).stem
            self.engine.register_project(display, config, Path(path))
            self._upsert_tree_item(display)
            self._log_console(f"Imported manifest: {path}")
            self._log_console(json.dumps(config, indent=2))
        except (UtahConfigurationError, json.JSONDecodeError, OSError) as error:
            messagebox.showerror("Import Failed", str(error))

    def _handle_vibe_compile(self) -> None:
        raw_intent = self.vibe_input.get("1.0", tk.END).strip()
        if not raw_intent:
            messagebox.showwarning(
                "Vibe Core Alert",
                "Please input an intent description into the layout engine.",
            )
            return

        self._log_console("Processing conversational system requirements...")
        generated_config = self.engine.process_vibe_intent(raw_intent)
        project_name = f"Vibe_Project_{len(self.engine.active_projects) + 1}"
        self.engine.register_project(project_name, generated_config)
        self._upsert_tree_item(project_name)
        self._log_console(f"Generated profile: {project_name}")
        self._log_console(json.dumps(generated_config, indent=2))
        self.project_tree.selection_set(project_name)
        self._on_project_select(None)

    def _on_project_select(self, _event) -> None:
        selection = self.project_tree.selection()
        if not selection:
            return
        self._selected_project = selection[0]
        self.start_btn.configure(state="normal")
        running = self.engine.controller.is_running(self._selected_project)
        self.stop_btn.configure(state="normal" if running else "disabled")
        self._set_status_light(running)

    def _profile_key(self, display_name: str) -> str:
        return display_name.split(" (")[0] if " (" in display_name else display_name

    def _execute_active_sandbox(self) -> None:
        if not self._selected_project:
            return

        project_name = self._selected_project
        config = self.engine.active_projects.get(project_name)
        if not config:
            messagebox.showerror("Deploy Error", "Project configuration not found.")
            return

        profile_key = self._profile_key(project_name)

        def deploy_worker() -> None:
            result = self.engine.controller.deploy_profile(profile_key, config)
            self.root.after(0, lambda: self._after_deploy(project_name, result))

        threading.Thread(target=deploy_worker, daemon=True).start()

    def _after_deploy(self, project_name: str, result) -> None:
        if result.success:
            self.project_tree.item(project_name, values=("Running",))
            self._set_status_light(True)
            self.stop_btn.configure(state="normal")
            self._log_console(result.message)
        else:
            messagebox.showerror("Deployment Failed", result.message)
            self._log_console(result.message)

    def _stop_active_sandbox(self) -> None:
        if not self._selected_project:
            return
        profile_key = self._profile_key(self._selected_project)
        result = self.engine.controller.stop_profile(profile_key)
        self.project_tree.item(self._selected_project, values=("Stopped",))
        self._set_status_light(False)
        self.stop_btn.configure(state="disabled")
        self._log_console(result.message)


def threading_is_main() -> bool:
    import threading

    return threading.current_thread() is threading.main_thread()


def main() -> None:
    for directory in PROJECT_DIRS:
        directory.mkdir(parents=True, exist_ok=True)
    root_window = tk.Tk()
    UtahStudioGUI(root_window)
    root_window.mainloop()


if __name__ == "__main__":
    main()
