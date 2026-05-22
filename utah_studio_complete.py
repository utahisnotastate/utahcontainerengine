"""
UTAH CONTAINER STUDIO (UCS) - PREMIUM ENTERPRISE EDITION
System: Production-Grade Zero-Daemon Architecture (Stateful GUI & Telemetry Tracking)
"""

import json
import logging
import re
import threading
import tkinter as tk
from datetime import datetime
from tkinter import messagebox, scrolledtext, ttk
from typing import Any, Dict, Optional

from utah_deploy import UtahDeploymentController
from utah_studio import UtahStudioEngine
from utah_telemetry import MetricSample, UtahTelemetryMonitor
from utah_workspace import (
    legacy_to_vault_profile,
    load_template_library,
    profile_to_legacy,
    UtahWorkspaceManager,
)

logging.basicConfig(level=logging.INFO, format="[UTAH_STUDIO] %(levelname)s: %(message)s")


class UtahStudioGUI:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Utah Container Studio - Enterprise Workspace Control")
        self.root.geometry("1300x800")

        self.telemetry = UtahTelemetryMonitor(
            on_log=self._on_telemetry_log,
            on_metrics=self._on_telemetry_metrics,
            on_alert=self._on_telemetry_alert,
        )
        self.telemetry.start()

        self.workspace = UtahWorkspaceManager()
        self.vibe_engine = UtahStudioEngine()
        self.controller = UtahDeploymentController(
            on_log=self._log_to_console,
            telemetry=self.telemetry,
        )
        self.templates = load_template_library()
        self.selected_project: str = ""
        self._monitor_target: str = ""
        self._vibe_after_id: Optional[str] = None
        self._alert_active = False

        self._configure_visual_theme()
        self._build_layout_grid()
        self._sync_runtime_statuses()
        self._refresh_project_tree()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _configure_visual_theme(self) -> None:
        self.root.configure(bg="#0F0F11")
        self.style = ttk.Style()
        self.style.theme_use("clam")
        self.style.configure(".", background="#16161A", foreground="#E6E6E6")
        self.style.configure("TFrame", background="#16161A")
        self.style.configure(
            "Treeview",
            background="#1A1A1E",
            fieldbackground="#1A1A1E",
            foreground="#E6E6E6",
            borderwidth=0,
            font=("Segoe UI", 10),
        )
        self.style.configure(
            "TButton",
            background="#24242B",
            foreground="#E6E6E6",
            borderwidth=0,
            font=("Segoe UI", 10, "bold"),
        )
        self.style.map(
            "TButton",
            background=[("active", "#00FF66")],
            foreground=[("active", "#0F0F11")],
        )
        self.style.configure(
            "Horizontal.TProgressbar",
            troughcolor="#1A1A1E",
            background="#00FF66",
            borderwidth=0,
        )
        self.style.configure(
            "Warn.Horizontal.TProgressbar",
            troughcolor="#1A1A1E",
            background="#FF5555",
            borderwidth=0,
        )

    def _build_layout_grid(self) -> None:
        self.root.columnconfigure(0, weight=1)
        self.root.columnconfigure(1, weight=2)
        self.root.columnconfigure(2, weight=1)
        self.root.rowconfigure(0, weight=1)

        left_frame = ttk.Frame(self.root, padding=10)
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
        self.project_tree.heading("status", text="State")
        self.project_tree.pack(fill="both", expand=True, pady=5)
        self.project_tree.bind("<<TreeviewSelect>>", self._handle_project_focus)

        ttk.Label(left_frame, text="Monitor Target").pack(anchor="w", pady=(8, 2))
        self.monitor_dropdown = ttk.Combobox(
            left_frame, state="readonly", font=("Segoe UI", 10)
        )
        self.monitor_dropdown.pack(fill="x", pady=2)
        self.monitor_dropdown.bind("<<ComboboxSelected>>", self._on_monitor_target_change)

        center_frame = ttk.Frame(self.root, padding=10)
        center_frame.grid(row=0, column=1, sticky="nsew", padx=4, pady=4)

        tk.Label(
            center_frame,
            text="Vibe Coding Input Canvas",
            font=("Segoe UI", 12, "bold"),
            bg="#16161A",
            fg="#00FF66",
        ).pack(anchor="w", pady=5)

        self.vibe_canvas = tk.Text(
            center_frame,
            height=4,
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
            "Set up an isolated caching cluster running on host port 6379 backed by ./cache_vault",
        )
        self.vibe_canvas.bind("<KeyRelease>", self._on_vibe_changed)

        action_bar = ttk.Frame(center_frame)
        action_bar.pack(fill="x", pady=5)
        ttk.Button(
            action_bar, text="Compile System Vibe", command=self._compile_vibe_intent
        ).pack(side="right", padx=2)

        self.run_btn = ttk.Button(
            action_bar,
            text="Start Sandbox",
            command=self._launch_sandbox_instance,
            state="disabled",
        )
        self.run_btn.pack(side="left", padx=2)

        self.stop_btn = ttk.Button(
            action_bar,
            text="Stop Environment",
            command=self._terminate_sandbox_instance,
            state="disabled",
        )
        self.stop_btn.pack(side="left", padx=2)

        self.alert_light = tk.Label(
            action_bar,
            text="",
            font=("Segoe UI", 10, "bold"),
            bg="#16161A",
            fg="#FF5555",
        )
        self.alert_light.pack(side="right", padx=6)

        tk.Label(
            center_frame,
            text="Active Container Console Logs Output",
            font=("Segoe UI", 10, "bold"),
            bg="#16161A",
            fg="#A0A0A0",
        ).pack(anchor="w", pady=8)

        self.console_logs = scrolledtext.ScrolledText(
            center_frame,
            bg="#1A1A1E",
            fg="#00FF66",
            borderwidth=0,
            font=("Consolas", 10),
            state="disabled",
        )
        self.console_logs.pack(fill="both", expand=True, pady=2)

        right_frame = ttk.Frame(self.root, padding=10)
        right_frame.grid(row=0, column=2, sticky="nsew", padx=4, pady=4)

        tk.Label(
            right_frame,
            text="Holographic Telemetry",
            font=("Segoe UI", 12, "bold"),
            bg="#16161A",
            fg="#00FF66",
        ).pack(anchor="w", pady=5)

        cpu_card = ttk.Frame(right_frame, padding=8)
        cpu_card.pack(fill="x", pady=6)
        tk.Label(
            cpu_card,
            text="CPU Core Load Monitor",
            font=("Segoe UI", 10, "bold"),
            bg="#16161A",
        ).pack(anchor="w")
        self.cpu_lbl = tk.Label(
            cpu_card,
            text="0.0%",
            font=("Consolas", 14, "bold"),
            bg="#16161A",
            fg="#00FF66",
        )
        self.cpu_lbl.pack(anchor="w", pady=2)
        self.cpu_progress = ttk.Progressbar(
            cpu_card,
            orient="horizontal",
            mode="determinate",
            style="Horizontal.TProgressbar",
        )
        self.cpu_progress.pack(fill="x", pady=4)

        mem_card = ttk.Frame(right_frame, padding=8)
        mem_card.pack(fill="x", pady=6)
        tk.Label(
            mem_card,
            text="Memory Capacity Tracker",
            font=("Segoe UI", 10, "bold"),
            bg="#16161A",
        ).pack(anchor="w")
        self.mem_lbl = tk.Label(
            mem_card,
            text="0.0 MB",
            font=("Consolas", 14, "bold"),
            bg="#16161A",
            fg="#00FF66",
        )
        self.mem_lbl.pack(anchor="w", pady=2)
        self.mem_progress = ttk.Progressbar(
            mem_card,
            orient="horizontal",
            mode="determinate",
            style="Horizontal.TProgressbar",
        )
        self.mem_progress.pack(fill="x", pady=4)

        tk.Label(
            right_frame,
            text="Throughput Sparkline",
            font=("Segoe UI", 10, "bold"),
            bg="#16161A",
            fg="#A0A0A0",
        ).pack(anchor="w", pady=(8, 2))
        self.sparkline = tk.Canvas(
            right_frame, height=80, bg="#1A1A1E", highlightthickness=0
        )
        self.sparkline.pack(fill="x", pady=4)

        tk.Label(
            right_frame,
            text="Deployment Timeline",
            font=("Segoe UI", 10, "bold"),
            bg="#16161A",
            fg="#A0A0A0",
        ).pack(anchor="w", pady=(8, 2))
        self.timeline_view = tk.Listbox(
            right_frame,
            bg="#1A1A1E",
            fg="#E6E6E6",
            borderwidth=0,
            font=("Consolas", 9),
            height=8,
        )
        self.timeline_view.pack(fill="both", expand=True, pady=4)

        template_scroll_frame = ttk.Frame(right_frame)
        template_scroll_frame.pack(fill="x", pady=8)
        tk.Label(
            template_scroll_frame,
            text="Quick Templates",
            font=("Segoe UI", 9, "bold"),
            bg="#16161A",
            fg="#A0A0A0",
        ).pack(anchor="w")
        for name, profile in list(self.templates.items())[:3]:
            ttk.Button(
                template_scroll_frame,
                text=f"+ {name[:22]}",
                command=lambda p=profile, n=name: self._instantiate_template(n, p),
            ).pack(fill="x", pady=1)

    def _on_close(self) -> None:
        self.telemetry.stop()
        self.root.destroy()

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

        names = []
        for name, data in self.workspace.list_projects().items():
            status = data.get("status", "STOPPED")
            self.project_tree.insert("", tk.END, iid=name, text=name, values=(status,))
            names.append(name)

        self.monitor_dropdown["values"] = names
        if names and not self._monitor_target:
            self.monitor_dropdown.current(0)
            self._monitor_target = names[0]

    def _handle_project_focus(self, _event) -> None:
        selection = self.project_tree.selection()
        if not selection:
            return

        self.selected_project = selection[0]
        self._monitor_target = self.selected_project
        if self.selected_project in self.monitor_dropdown["values"]:
            self.monitor_dropdown.set(self.selected_project)

        project_data = self.workspace.get_project(self.selected_project)
        running = project_data.get("status") == "RUNNING"

        self.run_btn.configure(state="disabled" if running else "normal")
        self.stop_btn.configure(state="normal" if running else "disabled")

        self._load_console_for_project(self.selected_project)
        self._refresh_timeline(self.selected_project)
        self._log_to_console(f"Switched view target workspace to: {self.selected_project}")

        if project_data.get("description"):
            self.vibe_canvas.delete("1.0", tk.END)
            self.vibe_canvas.insert("1.0", project_data["description"])

    def _on_monitor_target_change(self, _event) -> None:
        self._monitor_target = self.monitor_dropdown.get()
        self._load_console_for_project(self._monitor_target)
        self._refresh_timeline(self._monitor_target)

    def _log_to_console(self, message: str) -> None:
        def append() -> None:
            self.console_logs.configure(state="normal")
            timestamp = datetime.now().strftime("%H:%M:%S")
            self.console_logs.insert(tk.END, f"[{timestamp}] {message}\n")
            self.console_logs.see(tk.END)
            self.console_logs.configure(state="disabled")

        self.root.after(0, append)

    def _on_telemetry_log(self, project: str, line: str) -> None:
        if project == self._monitor_target or project == self.selected_project:
            self._log_to_console(f"[{project}] {line}")

    def _on_telemetry_metrics(self, project: str, sample: MetricSample) -> None:
        if project != self._monitor_target:
            return

        def update() -> None:
            self.cpu_lbl.configure(text=f"{sample.cpu_percent:.1f}%")
            self.cpu_progress["value"] = min(sample.cpu_percent, 100)
            pct_mem = (
                (sample.memory_mb / sample.memory_limit_mb) * 100
                if sample.memory_limit_mb
                else 0
            )
            self.mem_lbl.configure(
                text=f"{sample.memory_mb:.1f} MB / {sample.memory_limit_mb:.0f} MB"
            )
            self.mem_progress["value"] = min(pct_mem, 100)

            style = (
                "Warn.Horizontal.TProgressbar"
                if sample.cpu_percent >= 85 or pct_mem >= 85
                else "Horizontal.TProgressbar"
            )
            self.cpu_progress.configure(style=style)
            self._draw_sparkline(project)

        self.root.after(0, update)

    def _on_telemetry_alert(self, project: str, alert: str) -> None:
        def flash() -> None:
            self.alert_light.configure(text=f"ALERT: {alert[:40]}")
            self._alert_active = True
            self.root.after(3000, lambda: self.alert_light.configure(text=""))

        self.root.after(0, flash)
        self._log_to_console(f"[ALERT][{project}] {alert}")

    def _draw_sparkline(self, project: str) -> None:
        history = self.telemetry.get_cpu_history(project)
        self.sparkline.delete("all")
        w = self.sparkline.winfo_width() or 200
        h = 80
        if len(history) < 2:
            return
        max_val = max(max(history), 1.0)
        points = []
        for i, val in enumerate(history):
            x = (i / (len(history) - 1)) * (w - 10) + 5
            y = h - (val / max_val) * (h - 10) - 5
            points.extend([x, y])
        if len(points) >= 4:
            self.sparkline.create_line(
                *points, fill="#00FF66", width=2, smooth=True
            )

    def _load_console_for_project(self, project: str) -> None:
        self.console_logs.configure(state="normal")
        self.console_logs.delete("1.0", tk.END)
        for line in self.telemetry.get_logs(project):
            self.console_logs.insert(tk.END, f"{line}\n")
        self.console_logs.see(tk.END)
        self.console_logs.configure(state="disabled")

    def _refresh_timeline(self, project: str) -> None:
        self.timeline_view.delete(0, tk.END)
        for event in self.telemetry.get_timeline(project):
            color_tag = event.level
            self.timeline_view.insert(
                tk.END, f"{event.timestamp}  {event.label}"
            )
            idx = self.timeline_view.size() - 1
            if color_tag == "warn":
                self.timeline_view.itemconfig(idx, fg="#FF5555")

    def _legacy_to_vault_from_vibe(self, text: str) -> Dict[str, Any]:
        legacy = self.vibe_engine.process_vibe_intent(text)
        vault = legacy_to_vault_profile(legacy, status="STOPPED")
        vault["description"] = text.strip()
        return vault

    def _on_vibe_changed(self, _event) -> None:
        if self._vibe_after_id:
            self.root.after_cancel(self._vibe_after_id)
        self._vibe_after_id = self.root.after(400, self._preview_vibe)

    def _preview_vibe(self) -> None:
        text = self.vibe_canvas.get("1.0", tk.END).strip()
        if text and self.selected_project:
            preview = self._legacy_to_vault_from_vibe(text)
            preview["_live_preview"] = True
            self._log_to_console("Vibe router refreshed backend profile preview.")

    def _compile_vibe_intent(self) -> None:
        intent = self.vibe_canvas.get("1.0", tk.END).strip()
        if not intent:
            return

        compiled = self._legacy_to_vault_from_vibe(intent)
        if self.selected_project and self.selected_project in self.workspace.list_projects():
            compiled["status"] = self.workspace.get_project(self.selected_project).get(
                "status", "STOPPED"
            )
            self.workspace.update_project(self.selected_project, compiled)
            target = self.selected_project
        else:
            target = f"Vibe_App_{len(self.workspace.list_projects()) + 1}"
            self.workspace.add_project(target, compiled)

        self.telemetry.record_event(target, "Vibe profile compiled", "info")
        self._refresh_project_tree()
        self.project_tree.selection_set(target)
        self._handle_project_focus(None)
        self._log_to_console(f"Successfully generated platform specification: {target}")

    def _instantiate_template(self, name: str, profile: Dict[str, Any]) -> None:
        slug = re.sub(r"[^a-zA-Z0-9]+", "_", name.split("(")[0]).strip("_")
        target = f"App_{slug}_{len(self.workspace.list_projects()) + 1}"
        vault = legacy_to_vault_profile(profile, status="STOPPED")
        vault["description"] = f"Template: {name}"
        self.workspace.add_project(target, vault)
        self._refresh_project_tree()
        self._log_to_console(f"Template instantiated: {target}")

    def _launch_sandbox_instance(self) -> None:
        if not self.selected_project:
            return

        profile = dict(self.workspace.get_project(self.selected_project))
        legacy = profile_to_legacy(profile)
        self.telemetry.record_event(self.selected_project, "Launch requested", "info")

        def worker() -> None:
            result = self.controller.deploy_profile(self.selected_project, legacy)
            self.root.after(0, lambda: self._after_launch(result))

        threading.Thread(target=worker, daemon=True).start()
        self._log_to_console(
            f"Allocating execution resources for {self.selected_project}..."
        )

    def _after_launch(self, result) -> None:
        if result.success:
            self.workspace.set_status(self.selected_project, "RUNNING")
            self._refresh_project_tree()
            self.run_btn.configure(state="disabled")
            self.stop_btn.configure(state="normal")
            self._refresh_timeline(self.selected_project)
            self._log_to_console(
                f"Sandbox locked into execution state for: {self.selected_project}"
            )
        else:
            messagebox.showerror("Launch Failed", result.message)
            self._log_to_console(result.message)

    def _terminate_sandbox_instance(self) -> None:
        if not self.selected_project:
            return

        result = self.controller.stop_profile(self.selected_project)
        if result.success:
            self.workspace.set_status(self.selected_project, "STOPPED")
            self._refresh_project_tree()
            self.run_btn.configure(state="normal")
            self.stop_btn.configure(state="disabled")
            self.cpu_lbl.configure(text="0.0%")
            self.cpu_progress["value"] = 0
            self.mem_lbl.configure(text="0.0 MB")
            self.mem_progress["value"] = 0
            self.sparkline.delete("all")
            self._refresh_timeline(self.selected_project)
            self._log_to_console(
                f"Isolation boundaries dissolved for: {self.selected_project}"
            )
        else:
            messagebox.showerror("Stop Failed", result.message)

def main() -> None:
    root = tk.Tk()
    app = UtahStudioGUI(root)
    try:
        root.mainloop()
    except KeyboardInterrupt:
        app.telemetry.stop()


if __name__ == "__main__":
    main()
