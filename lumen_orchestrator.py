"""
LUMEN RUNTIME - Unified orchestrator for IMM + NNS + BTL + GP2PM + Chrono-Debugger.
"""

import logging
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from binary_translation import BinaryTranslationLayer
from chrono_debugger import ChronoDebugger
from inertial_memory import InertialMemoryOrchestrator
from neural_scheduler import HostNode, NeuralScheduler, PlacementDecision
from peer_mesh import MeshNode, build_default_mesh
from utah_deploy import DeployResult, UtahDeploymentController

logger = logging.getLogger("LUMEN_ORCHESTRATOR")

LogCallback = Callable[[str], None]


class LumenOrchestrator:
    """Stateful autonomous computing: placement, isolation, checkpoints, mesh sync."""

    def __init__(
        self,
        on_log: Optional[LogCallback] = None,
        nodes: Optional[List[str]] = None,
        checkpoint_interval: float = 5.0,
        mesh_node_id: str = "local",
        enable_mesh: bool = True,
    ):
        self.on_log = on_log or (lambda m: None)
        host_nodes = [HostNode(n) for n in (nodes or ["local"])]
        if not any(n.node_id == "local" for n in host_nodes):
            host_nodes.insert(0, HostNode("local"))
        self.scheduler = NeuralScheduler(host_nodes)
        self.imm = InertialMemoryOrchestrator(interval_seconds=checkpoint_interval)
        self.btl = BinaryTranslationLayer()
        self.debugger = ChronoDebugger()
        self.mesh = build_default_mesh(mesh_node_id) if enable_mesh else None
        self.deployer = UtahDeploymentController(
            on_log=self._relay_log,
            enable_imm=False,
        )
        self._mesh_node_id = mesh_node_id

    def _relay_log(self, message: str) -> None:
        self.on_log(message)
        if "[stderr]" in message or "error" in message.lower():
            analysis = self.debugger.analyze_runtime_log(message)
            if analysis.patches:
                self.on_log(f"[CHRONO] {analysis.status}")
                self.on_log(self.debugger.format_report(analysis))

    def _broadcast_imm_state(self, profile_name: str, state: Dict[str, Any]) -> None:
        if not self.mesh:
            return
        state["origin_node"] = self._mesh_node_id
        count = self.mesh.broadcast_state(state)
        self.on_log(f"[GP2PM] Replicated '{profile_name}' state to {count} peers")

    def deploy_with_placement(
        self, profile_name: str, legacy_config: Dict[str, Any]
    ) -> DeployResult:
        requirements = self._requirements_from_legacy(legacy_config)
        decision = self.scheduler.predict_optimal_node(requirements)
        self.on_log(f"[NNS] {decision.rationale}")

        image = legacy_config.get("image", "")
        if self.btl.needs_translation(self.btl.detect_binary_arch(image)):
            qemu = self.btl.resolve_qemu_binary(self.btl.detect_binary_arch(image))
            self.on_log(f"[BTL] Cross-arch execution via {qemu or 'native-fallback'}")

        if decision.node_id != "local" and self.mesh:
            remote_state = self.mesh.get_state(profile_name)
            if remote_state:
                self.on_log(
                    f"[GP2PM] Found replicated state for '{profile_name}' "
                    f"from {remote_state.node_id}"
                )

        start = time.perf_counter()
        result = self.deployer.deploy_profile(profile_name, legacy_config)

        if result.success:
            self._register_imm(profile_name, legacy_config, decision)
            duration_ms = (time.perf_counter() - start) * 1000
            self.scheduler.record_job_completion(decision.node_id, duration_ms)
        else:
            self._analyze_deploy_failure(profile_name, result.message)

        return result

    def _register_imm(
        self,
        profile_name: str,
        legacy_config: Dict[str, Any],
        decision: PlacementDecision,
    ) -> None:
        entry = self.deployer._running.get(profile_name)
        if not entry:
            return
        sandbox = entry["sandbox"]
        pid = sandbox._pid
        scope = sandbox._core.get_scope_root(pid) if sandbox._core and pid else None
        if not pid or not scope:
            return

        self.imm.register(
            profile_name,
            pid,
            scope,
            profile={
                "profile_name": profile_name,
                "legacy": legacy_config,
                "placement": decision.node_id,
            },
            on_checkpoint=lambda name, mode: self.on_log(
                f"[IMM] Checkpoint '{name}' ({mode})"
            ),
            on_state_snapshot=self._broadcast_imm_state,
        )

    def _analyze_deploy_failure(self, profile_name: str, message: str) -> None:
        analysis = self.debugger.analyze_runtime_log(message)
        self.on_log(f"[CHRONO] Deploy failure analysis for '{profile_name}'")
        self.on_log(self.debugger.format_report(analysis))

    def stop(self, profile_name: str) -> DeployResult:
        self.imm.stop(profile_name)
        return self.deployer.stop_profile(profile_name)

    def restore_profile(
        self, profile_name: str, legacy_config: Dict[str, Any]
    ) -> DeployResult:
        if self.mesh:
            record = self.mesh.get_state(profile_name)
            if record and record.node_id != self._mesh_node_id:
                self.on_log(
                    f"[GP2PM] Restoring from peer '{record.node_id}' snapshot"
                )
                legacy_config = record.payload.get("profile", legacy_config)

        entry = self.deployer._running.get(profile_name)
        scope_guess = None
        if entry and entry["sandbox"]._core and entry["sandbox"]._pid:
            scope_guess = entry["sandbox"]._core.get_scope_root(entry["sandbox"]._pid)

        scope_root = scope_guess or Path(".uce/scopes") / profile_name.replace(":", "_")
        restore_info = self.imm.restore(profile_name, Path(scope_root))

        if restore_info.get("mode") == "criu_restored":
            self.on_log(f"[IMM] CRIU restored '{profile_name}'")
            return DeployResult(True, "CRIU restore complete.", profile_name)

        profile = restore_info.get("profile") or legacy_config
        self.on_log(f"[IMM] Metadata redeploy for '{profile_name}'")
        return self.deploy_with_placement(profile_name, profile)

    def debug_code(self, code: str, error_log: str) -> str:
        analysis = self.debugger.analyze_entropy(code, error_log)
        return self.debugger.format_report(analysis)

    @staticmethod
    def _requirements_from_legacy(legacy: Dict[str, Any]) -> Dict[str, Any]:
        ports = legacy.get("ports", [])
        port_count = len(ports) if isinstance(ports, list) else len(ports or {})
        return {
            "memory_mb": 512 if "postgres" in legacy.get("image", "") else 256,
            "cpu_weight": min(0.9, 0.2 + port_count * 0.1),
            "image": legacy.get("image", ""),
        }
