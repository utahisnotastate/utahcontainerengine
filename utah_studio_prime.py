"""
UTAH CONTAINER STUDIO (UCS) - ENTERPRISE INTERFACE & WORKSPACE MANAGER
System: Production-Grade Zero-Daemon Architecture (Strict Visual Execution)
"""

import json
import logging
import re
import threading
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Any, Dict, Optional

from utah_deploy import UtahDeploymentController
from utah_studio import UtahStudioEngine
from utah_workspace import (
    legacy_to_vault_profile,
    load_template_library,
    profile_to_legacy,
    UtahWorkspaceManager,
)

logging.basicConfig(level=logging.INFO, format="[UTAH_STUDIO] %(levelname)s: %(message)s")


class UtahStudioApp:
    def __init__(self, window_root: tk.Tk):
        self.window_root = window_root
        self.window_root.title("Utah Container Studio - Workspace Master")
        self.window_root.geometry("1200x750")

        self.workspace = UtahWorkspaceManager()
        self.vibe_engine = UtahStudioEngine()
        self.controller = UtahDeploymentController(on_log=self._append_log)
        self.templates = load_template_library()
        self.selected_project: str = ""
        self._vibe_after_id: Optional[str] = None
        self._preview_profile: Optional[Dict[str, Any]] = None

        self._configure_visual_matrix()
        self._build_interface_topology()
        self._sync_runtime_statuses()
        self._refresh_project_tree()

    def _configure_visual_matrix(self) -> None:
        self.window_root.configure(bg="#0F0F11")
        self.visual_style = ttk.Style()
        self.visual_style.theme_use("clam")
        self.visual_style.configure(".", background="#16161A", foreground="#E6E6E6")
        self.visual_style.configure("TFrame", background="#16161A")
        self.visual_style.configure(
            "Treeview",
            background="#1A1A1E",
            fieldbackground="#1A1A1E",
            foreground="#E6E6E6",
            borderwidth=0,
        )
        self.visual_style.configure(
            "TButton",
            background="#24242B",
            foreground="#E6E6E6",
            borderwidth=0,
            font=("Segoe UI", 10, "bold"),
        )
        self.visual_style.map(
            "TButton",
            background=[("active", "#00FF66")],
            foreground=[("active", "#0F0F11")],
        )

    def _build_interface_topology(self) -> None:
        self.window_root.columnconfigure(0, weight=1)
        self.window_root.columnconfigure(1, weight=2)
        self.window_root.columnconfigure(2, weight=1)
        self.window_root.rowconfigure(0, weight=1)

        left_frame = ttk.Frame(self.window_root, padding=10)
        left_frame.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)

        tk.Label(
            left_frame,
            text="Active Workspaces",
            font=("Segoe UI", 12, "bold"),
            bg="#16161A",
            fg="#00FF66",
        ).pack(anchor="w", pady=5)

        self.project_tree = ttk.Treeview(
            left_frame, columns=("status",), show="tree headings", selectmode="browse"
        )
        self.project_tree.heading("#0", text="Project Identifier")
        self.project_tree.heading("status", text="Operational Status")
        self.project_tree.pack(fill="both", expand=True, pady=5)
        self.project_tree.bind("<<TreeviewSelect>>", self._handle_project_focus)

        left_actions = ttk.Frame(left_frame)
        left_actions.pack(fill="x", pady=4)
        ttk.Button(left_actions, text="Refresh Vault", command=self._refresh_project_tree).pack(
            side="left", padx=2
        )
        ttk.Button(left_actions, text="Delete Project", command=self._delete_project).pack(
            side="left", padx=2
        )

        center_frame = ttk.Frame(self.window_root, padding=10)
        center_frame.grid(row=0, column=1, sticky="nsew", padx=4, pady=4)

        tk.Label(
            center_frame,
            text="Conversational Vibe Engine",
            font=("Segoe UI", 12, "bold"),
            bg="#16161A",
            fg="#00FF66",
        ).pack(anchor="w", pady=5)

        self.vibe_canvas = tk.Text(
            center_frame,
            height=5,
            bg="#1A1A1E",
            fg="#00FF66",
            insertbackground="#E6E6E6",
            borderwidth=0,
            font=("Consolas", 11),
            padx=8,
            pady=8,
        )
        self.vibe_canvas.pack(fill="x", pady=5)
        self.vibe_canvas.insert(
            "1.0",
            "Deploy a high-performance database cluster running on host redirection port 5432 "
            "with isolated storage folders mapped to ./db_storage",
        )
        self.vibe_canvas.bind("<KeyRelease>", self._on_vibe_changed)

        action_bar = ttk.Frame(center_frame)
        action_bar.pack(fill="x", pady=5)
        ttk.Button(
            action_bar, text="Morph Active Context", command=self._compile_vibe_intent
        ).pack(side="right", padx=2)

        self.run_btn = ttk.Button(
            action_bar,
            text="Launch Sandbox",
            command=self._start_isolated_profile,
            state="disabled",
        )
        self.run_btn.pack(side="left", padx=2)

        self.stop_btn = ttk.Button(
            action_bar,
            text="Terminate Environment",
            command=self._stop_isolated_profile,
            state="disabled",
        )
        self.stop_btn.pack(side="left", padx=2)

        self.status_light = tk.Label(
            action_bar,
            text="STOPPED",
            font=("Segoe UI", 10, "bold"),
            bg="#16161A",
            fg="#FF5555",
        )
        self.status_light.pack(side="right", padx=8)

        tk.Label(
            center_frame,
            text="Compiled Environment Profile View",
            font=("Segoe UI", 10, "bold"),
            bg="#16161A",
            fg="#A0A0A0",
        ).pack(anchor="w", pady=10)

        self.profile_viewer = tk.Text(
            center_frame,
            bg="#1A1A1E",
            fg="#E6E6E6",
            borderwidth=0,
            font=("Consolas", 10),
            state="disabled",
            padx=8,
            pady=8,
        )
        self.profile_viewer.pack(fill="both", expand=True, pady=2)

        right_frame = ttk.Frame(self.window_root, padding=10)
        right_frame.grid(row=0, column=2, sticky="nsew", padx=4, pady=4)

        tk.Label(
            right_frame,
            text="Template Library",
            font=("Segoe UI", 12, "bold"),
            bg="#16161A",
            fg="#00FF66",
        ).pack(anchor="w", pady=5)

        template_canvas = tk.Canvas(
            right_frame, bg="#16161A", highlightthickness=0, borderwidth=0
        )
        template_scroll = ttk.Scrollbar(
            right_frame, orient="vertical", command=template_canvas.yview
        )
        self.template_panel = ttk.Frame(template_canvas)
        self.template_panel.bind(
            "<Configure>",
            lambda e: template_canvas.configure(scrollregion=template_canvas.bbox("all")),
        )
        template_canvas.create_window((0, 0), window=self.template_panel, anchor="nw")
        template_canvas.configure(yscrollcommand=template_scroll.set)
        template_canvas.pack(side="left", fill="both", expand=True)
        template_scroll.pack(side="right", fill="y")

        for name, profile_data in self.templates.items():
            self._add_template_card(self.template_panel, name, profile_data)

        self._route_vibe_preview()

    def _add_template_card(
        self, parent: ttk.Frame, name: str, profile_data: Dict[str, Any]
    ) -> None:
        card = ttk.Frame(parent, padding=5)
        card.pack(fill="x", pady=4)
        tk.Label(
            card, text=name, font=("Segoe UI", 10, "bold"), bg="#16161A", fg="#E6E6E6"
        ).pack(anchor="w")
        tk.Label(
            card,
            text=f"Target Core: {profile_data['image']}",
            font=("Segoe UI", 8),
            bg="#16161A",
            fg="#A0A0A0",
        ).pack(anchor="w")
        ttk.Button(
            card,
            text="Instantiation",
            command=lambda p=profile_data, n=name: self._instantiate_template_card(n, p),
        ).pack(anchor="e", pady=2)

    def _append_log(self, message: str) -> None:
        self.window_root.after(0, lambda: self._write_profile_viewer_line(f">> {message}"))

    def _write_profile_viewer_line(self, line: str) -> None:
        self.profile_viewer.configure(state="normal")
        if not self.profile_viewer.get("1.0", "end").strip():
            self.profile_viewer.delete("1.0", tk.END)
        self.profile_viewer.insert(tk.END, f"{line}\n")
        self.profile_viewer.see(tk.END)
        self.profile_viewer.configure(state="disabled")

    def _set_profile_viewer_json(self, data: Dict[str, Any]) -> None:
        self.profile_viewer.configure(state="normal")
        self.profile_viewer.delete("1.0", tk.END)
        self.profile_viewer.insert("1.0", json.dumps(data, indent=4))
        self.profile_viewer.configure(state="disabled")

    def _sync_runtime_statuses(self) -> None:
        for name in self.workspace.list_projects():
            running = self.controller.is_running(name)
            status = "RUNNING" if running else "STOPPED"
            if self.workspace.list_projects()[name].get("status") != status:
                self.workspace.set_status(name, status)

    def _refresh_project_tree(self) -> None:
        self._sync_runtime_statuses()
        for item in self.project_tree.get_children():
            self.project_tree.delete(item)

        for name, attributes in self.workspace.list_projects().items():
            status = attributes.get("status", "STOPPED")
            self.project_tree.insert("", tk.END, iid=name, text=name, values=(status,))

    def _handle_project_focus(self, _event) -> None:
        selection = self.project_tree.selection()
        if not selection:
            return

        self.selected_project = selection[0]
        project_data = self.workspace.get_project(self.selected_project)
        running = project_data.get("status") == "RUNNING"

        self.run_btn.configure(state="disabled" if running else "normal")
        self.stop_btn.configure(state="normal" if running else "disabled")
        self._set_status_light(running)
        self._set_profile_viewer_json(project_data)

    def _set_status_light(self, running: bool) -> None:
        if running:
            self.status_light.configure(text="RUNNING", fg="#00FF66")
        else:
            self.status_light.configure(text="STOPPED", fg="#FF5555")

    def _sanitize_template_name(self, template_name: str) -> str:
        slug = re.sub(r"[^a-zA-Z0-9]+", "_", template_name.split("(")[0].strip()).strip("_")
        return f"App_{slug}_{len(self.workspace.list_projects()) + 1}"

    def _instantiate_template_card(
        self, template_name: str, layout_profile: Dict[str, Any]
    ) -> None:
        sanitized_name = self._sanitize_template_name(template_name)
        new_profile = legacy_to_vault_profile(layout_profile, status="STOPPED")
        self.workspace.add_project(sanitized_name, new_profile)
        self._refresh_project_tree()
        self.project_tree.selection_set(sanitized_name)
        self._handle_project_focus(None)
        logging.info(f"Instantiated template target context cleanly: {sanitized_name}")

    def _legacy_to_vault_from_vibe(self, text_intent: str) -> Dict[str, Any]:
        legacy = self.vibe_engine.process_vibe_intent(text_intent)
        return legacy_to_vault_profile(legacy, status="STOPPED")

    def _on_vibe_changed(self, _event) -> None:
        if self._vibe_after_id:
            self.window_root.after_cancel(self._vibe_after_id)
        self._vibe_after_id = self.window_root.after(350, self._route_vibe_preview)

    def _route_vibe_preview(self) -> None:
        text_intent = self.vibe_canvas.get("1.0", tk.END).strip()
        if not text_intent:
            return
        self._preview_profile = self._legacy_to_vault_from_vibe(text_intent)
        preview = dict(self._preview_profile)
        preview["_preview"] = "Live vibe routing — press Morph Active Context to save"
        self._set_profile_viewer_json(preview)

    def _compile_vibe_intent(self) -> None:
        text_intent = self.vibe_canvas.get("1.0", tk.END).strip()
        if not text_intent:
            messagebox.showwarning("Vibe Engine", "Enter a deployment description first.")
            return

        compiled = self._legacy_to_vault_from_vibe(text_intent)
        if self.selected_project and self.selected_project in self.workspace.list_projects():
            compiled["status"] = self.workspace.get_project(self.selected_project).get(
                "status", "STOPPED"
            )
            self.workspace.update_project(self.selected_project, compiled)
            target_name = self.selected_project
        else:
            target_name = f"Vibe_App_{len(self.workspace.list_projects()) + 1}"
            self.workspace.add_project(target_name, compiled)

        self._refresh_project_tree()
        self.project_tree.selection_set(target_name)
        self._handle_project_focus(None)
        messagebox.showinfo(
            "Vibe Engine Compiler",
            f"Successfully materialized environment mapping: {target_name}",
        )

    def _start_isolated_profile(self) -> None:
        if not self.selected_project:
            return

        profile = dict(self.workspace.get_project(self.selected_project))
        legacy = profile_to_legacy(profile)

        def deploy_worker() -> None:
            result = self.controller.deploy_profile(self.selected_project, legacy)
            self.window_root.after(0, lambda: self._on_deploy_finished(result))

        threading.Thread(target=deploy_worker, daemon=True).start()
        self._write_profile_viewer_line(
            f"Allocating resources for {self.selected_project}..."
        )

    def _on_deploy_finished(self, result) -> None:
        if result.success:
            self.workspace.set_status(self.selected_project, "RUNNING")
            self._refresh_project_tree()
            self.run_btn.configure(state="disabled")
            self.stop_btn.configure(state="normal")
            self._set_status_light(True)
            logging.info(
                f"Sandbox locked into execution state for: {self.selected_project}"
            )
        else:
            messagebox.showerror("Launch Failed", result.message)
            self._write_profile_viewer_line(result.message)

    def _stop_isolated_profile(self) -> None:
        if not self.selected_project:
            return

        result = self.controller.stop_profile(self.selected_project)
        if result.success:
            self.workspace.set_status(self.selected_project, "STOPPED")
            self._refresh_project_tree()
            self.run_btn.configure(state="normal")
            self.stop_btn.configure(state="disabled")
            self._set_status_light(False)
            logging.info(
                f"Isolation boundaries dissolved for: {self.selected_project}"
            )
        else:
            messagebox.showerror("Stop Failed", result.message)

    def _delete_project(self) -> None:
        if not self.selected_project:
            return
        if self.controller.is_running(self.selected_project):
            messagebox.showwarning(
                "Active Sandbox",
                "Terminate the environment before deleting this project.",
            )
            return
        if messagebox.askyesno("Delete Project", f"Remove '{self.selected_project}'?"):
            self.workspace.remove_project(self.selected_project)
            self.selected_project = ""
            self._refresh_project_tree()
            self.run_btn.configure(state="disabled")
            self.stop_btn.configure(state="disabled")


def main() -> None:
    root = tk.Tk()
    UtahStudioApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
