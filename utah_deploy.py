"""
UTAH CONTAINER ENGINE - Shared deployment controller for CLI and Studio.
"""

import asyncio
import json
import logging
import re
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from utah_network import UtahNetworkBridgeManager
from utah_parser import UtahConfigurationError, UtahParser
from utah_resources import UtahResourceManager
from binary_translation import BinaryTranslationLayer
from chrono_debugger import ChronoDebugger
from inertial_memory import InertialMemoryOrchestrator
from neural_scheduler import NeuralScheduler
from peer_mesh import build_default_mesh
from utah_runtime import UtahRuntimeSandbox
from utah_telemetry import UtahTelemetryMonitor

LogCallback = Callable[[str], None]


@dataclass
class DeployResult:
    success: bool
    message: str
    profile_name: str
    utah_spec: Optional[Dict[str, Any]] = None


class UtahDeploymentController:
    """Orchestrates parse → resource check → sandbox → network bridges."""

    def __init__(
        self,
        on_log: Optional[LogCallback] = None,
        telemetry: Optional[UtahTelemetryMonitor] = None,
        enable_imm: bool = True,
        enable_nns: bool = True,
        enable_mesh: bool = True,
        enable_chrono: bool = True,
    ):
        self.parser = UtahParser()
        self.resource_manager = UtahResourceManager()
        self.on_log = on_log or (lambda msg: None)
        self.telemetry = telemetry
        self.imm = InertialMemoryOrchestrator() if enable_imm else None
        self.scheduler = NeuralScheduler.default_cluster() if enable_nns else None
        self.btl = BinaryTranslationLayer()
        self.chrono = ChronoDebugger() if enable_chrono else None
        self.mesh = build_default_mesh("local") if enable_mesh else None
        self._running: Dict[str, Dict[str, Any]] = {}
        self._bridge_thread: Optional[threading.Thread] = None
        self._bridge_loop: Optional[asyncio.AbstractEventLoop] = None
        self._bridge_manager: Optional[UtahNetworkBridgeManager] = None
        self._bridge_mappings: Dict[int, int] = {}

    def _log(self, message: str) -> None:
        logging.info(message)
        self.on_log(message)

    def legacy_service_to_spec(
        self, profile_name: str, legacy_config: Dict[str, Any]
    ) -> Dict[str, Any]:
        manifest = json.dumps({"services": {profile_name: legacy_config}})
        utah_spec = self.parser.translate_legacy_spec(manifest)
        return utah_spec["runtime_profiles"][profile_name]

    def deploy_profile(
        self, profile_name: str, legacy_config: Dict[str, Any]
    ) -> DeployResult:
        try:
            spec = self.legacy_service_to_spec(profile_name, legacy_config)
        except UtahConfigurationError as error:
            return DeployResult(False, str(error), profile_name)

        if profile_name in self._running:
            return DeployResult(
                False, f"Profile '{profile_name}' is already running.", profile_name
            )

        if self.scheduler:
            requirements = {
                "memory_mb": 512 if "postgres" in legacy_config.get("image", "") else 256,
                "cpu_weight": 0.3,
                "image": legacy_config.get("image", ""),
            }
            decision = self.scheduler.predict_optimal_node(requirements)
            self._log(f"[NNS] {decision.rationale}")

        self._log(f"Verifying resources for '{profile_name}'...")
        if not self.resource_manager.verify_and_allocate(spec):
            return DeployResult(
                False,
                f"Resource allocation failed for '{profile_name}'.",
                profile_name,
            )

        port_mappings = spec.get("network_allocations", {})
        for host_port in port_mappings:
            if host_port in self._bridge_mappings:
                return DeployResult(
                    False,
                    f"Host port {host_port} is already bridged by another profile.",
                    profile_name,
                )

        sandbox = UtahRuntimeSandbox(profile_name, spec)
        self._log(
            f"Launching sandbox '{profile_name}' ({spec.get('execution_binary')})..."
        )

        image = legacy_config.get("image", "")
        if self.btl.needs_translation(self.btl.detect_binary_arch(image)):
            self._log(
                f"[BTL] Translation layer active for {image} "
                f"({self.btl.resolve_qemu_binary(self.btl.detect_binary_arch(image))})"
            )

        def stream_log(line: str) -> None:
            self._log(f"[{profile_name}] {line}")
            if self.telemetry:
                self.telemetry.append_log(profile_name, line)
            if self.chrono and ("error" in line.lower() or "[stderr]" in line):
                report = self.chrono.analyze_runtime_log(line)
                if report.patches:
                    self._log(self.chrono.format_report(report))

        if self.telemetry:
            self.telemetry.record_event(profile_name, "Resource verification passed", "info")

        if not sandbox.deploy_isolated_environment(
            background=bool(port_mappings),
            on_log_line=stream_log if port_mappings else None,
        ):
            return DeployResult(
                False, f"Sandbox launch failed for '{profile_name}'.", profile_name
            )

        self._running[profile_name] = {
            "sandbox": sandbox,
            "spec": spec,
            "legacy": legacy_config,
        }
        self._bridge_mappings.update(port_mappings)

        if sandbox._pid and self.telemetry:
            self.telemetry.register_sandbox(profile_name, sandbox._pid)

        if sandbox._pid and self.imm and sandbox._core:
            scope = sandbox._core.get_scope_root(sandbox._pid)
            if scope:
                def mesh_replicate(name: str, state: dict) -> None:
                    if self.mesh:
                        state["profile_name"] = name
                        self.mesh.broadcast_state(state)

                self.imm.register(
                    profile_name,
                    sandbox._pid,
                    scope,
                    profile={"profile_name": profile_name, "legacy": legacy_config},
                    on_checkpoint=lambda name, mode: self._log(
                        f"[IMM] Checkpoint '{name}' ({mode})"
                    ),
                    on_state_snapshot=mesh_replicate if self.mesh else None,
                )

        if port_mappings:
            self._ensure_bridges_running()
            if self.telemetry:
                self.telemetry.record_event(
                    profile_name,
                    f"Network bridges: {port_mappings}",
                    "info",
                )

        self._log(f"Status: RUNNING — '{profile_name}' is active.")
        if self.telemetry:
            self.telemetry.record_event(profile_name, "Sandbox RUNNING", "info")
        return DeployResult(True, "Deployment successful.", profile_name, spec)

    def stop_profile(self, profile_name: str) -> DeployResult:
        entry = self._running.pop(profile_name, None)
        if not entry:
            return DeployResult(False, f"'{profile_name}' is not running.", profile_name)

        sandbox: UtahRuntimeSandbox = entry["sandbox"]
        port_mappings = entry["spec"].get("network_allocations", {})
        for host_port in port_mappings:
            self._bridge_mappings.pop(host_port, None)

        if sandbox._pid and sandbox._core:
            sandbox._core.terminate_process(sandbox._pid)
        elif sandbox.active_process and sandbox.active_process.poll() is None:
            sandbox.active_process.terminate()
            try:
                sandbox.active_process.wait(timeout=3)
            except Exception:
                sandbox.active_process.kill()

        if not self._running:
            self._stop_bridges()

        if self.telemetry:
            self.telemetry.unregister_sandbox(profile_name)

        if self.imm:
            self.imm.stop(profile_name)

        self._log(f"Status: STOPPED — '{profile_name}' dissolved.")
        return DeployResult(True, "Profile stopped.", profile_name)

    def is_running(self, profile_name: str) -> bool:
        return profile_name in self._running

    def _ensure_bridges_running(self) -> None:
        if not self._bridge_mappings:
            return
        if self._bridge_thread and self._bridge_thread.is_alive():
            return

        def bridge_worker() -> None:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            self._bridge_loop = loop
            manager = UtahNetworkBridgeManager()
            self._bridge_manager = manager

            async def run() -> None:
                self._log(
                    f"Direct bridges active: {self._bridge_mappings}"
                )
                await manager.start_bridges(self._bridge_mappings)

            try:
                loop.run_until_complete(run())
            except asyncio.CancelledError:
                pass
            finally:
                loop.close()

        self._bridge_thread = threading.Thread(
            target=bridge_worker, name="uce-bridge", daemon=True
        )
        self._bridge_thread.start()

    def _stop_bridges(self) -> None:
        if self._bridge_loop and self._bridge_loop.is_running():
            self._bridge_loop.call_soon_threadsafe(self._bridge_loop.stop)
        if self._bridge_manager and self._bridge_loop:
            asyncio.run_coroutine_threadsafe(
                self._bridge_manager.stop_bridges(), self._bridge_loop
            )
        self._bridge_thread = None
        self._bridge_loop = None
        self._bridge_manager = None
        self._log("Network bridges dismantled.")

    def discover_manifests(self, *roots: Path) -> Dict[str, Path]:
        projects: Dict[str, Path] = {}
        for root in roots:
            if not root.is_dir():
                continue
            for path in sorted(root.glob("*.json")):
                projects[path.stem] = path
        return projects

    def load_manifest_file(self, path: Path) -> Dict[str, Any]:
        data = json.loads(path.read_text(encoding="utf-8"))
        services = data.get("services", data)
        if not isinstance(services, dict) or not services:
            raise UtahConfigurationError("Manifest contains no services.")
        name, config = next(iter(services.items()))
        if not isinstance(config, dict):
            raise UtahConfigurationError(f"Invalid service config in {path}")
        return {name: config}
