"""
LUMEN RUNTIME - NEURAL-NETWORK SCHEDULER (NNS)
Purpose: Predictive workload placement based on hardware telemetry.
"""

import logging
import random
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Deque, Dict, List, Optional

try:
    import psutil
except ImportError:
    psutil = None  # type: ignore

logger = logging.getLogger("LUMEN_NNS")

try:
    import numpy as np
except ImportError:
    np = None  # type: ignore


@dataclass
class HostNode:
    node_id: str
    endpoint: Optional[str] = None
    weight: float = 1.0
    simulated_base_load: float = 0.0


@dataclass
class NodeTelemetry:
    cpu_percent: float
    memory_percent: float
    thermal_headroom: float
    active_containers: int
    avg_job_duration_ms: float


@dataclass
class PlacementDecision:
    node_id: str
    score: float
    telemetry: NodeTelemetry
    rationale: str


class NeuralScheduler:
    """
    Lightweight predictive scheduler.
    Uses numpy-weighted scoring when available; pure-Python fallback otherwise.
    Maintains per-node history for duration-aware placement.
    """

    def __init__(self, host_nodes: List[HostNode], history_window: int = 32):
        if not host_nodes:
            host_nodes = [HostNode("local")]
        self.nodes = host_nodes
        self._history: Dict[str, Deque[float]] = {
            node.node_id: deque(maxlen=history_window) for node in host_nodes
        }
        self._job_durations: Dict[str, Deque[float]] = {
            node.node_id: deque(maxlen=history_window) for node in host_nodes
        }

    def predict_optimal_node(
        self, container_requirements: Dict[str, Any]
    ) -> PlacementDecision:
        scores: Dict[str, float] = {}
        telemetry_map: Dict[str, NodeTelemetry] = {}

        for node in self.nodes:
            telemetry = self._get_node_telemetry(node)
            telemetry_map[node.node_id] = telemetry
            scores[node.node_id] = self._score_node(
                node, telemetry, container_requirements
            )

        best_id = max(scores, key=scores.get)
        return PlacementDecision(
            node_id=best_id,
            score=scores[best_id],
            telemetry=telemetry_map[best_id],
            rationale=self._build_rationale(best_id, telemetry_map[best_id], scores),
        )

    def record_job_completion(self, node_id: str, duration_ms: float) -> None:
        if node_id in self._job_durations:
            self._job_durations[node_id].append(duration_ms)

    def _score_node(
        self,
        node: HostNode,
        telemetry: NodeTelemetry,
        requirements: Dict[str, Any],
    ) -> float:
        cpu_need = float(requirements.get("cpu_weight", 0.25))
        mem_need = float(requirements.get("memory_mb", 256)) / 1024.0

        cpu_penalty = telemetry.cpu_percent / 100.0
        mem_penalty = telemetry.memory_percent / 100.0
        duration_hist = list(self._job_durations.get(node.node_id, []))
        avg_duration = (
            sum(duration_hist) / len(duration_hist) if duration_hist else 50.0
        )
        duration_penalty = min(avg_duration / 1000.0, 1.0)

        if np is not None:
            weights = np.array([0.35, 0.30, 0.20, 0.15])
            penalties = np.array(
                [cpu_penalty, mem_penalty, duration_penalty, 1.0 - telemetry.thermal_headroom]
            )
            base = 1.0 - float(np.dot(weights, penalties))
        else:
            base = 1.0 - (
                0.35 * cpu_penalty
                + 0.30 * mem_penalty
                + 0.20 * duration_penalty
                + 0.15 * (1.0 - telemetry.thermal_headroom)
            )

        headroom_bonus = telemetry.thermal_headroom * 0.2
        load_fit = max(0.01, 1.0 - abs(cpu_need - (1.0 - cpu_penalty)))
        mem_fit = max(0.01, 1.0 - abs(mem_need - mem_penalty))

        return max(0.01, (base + headroom_bonus) * node.weight * load_fit * mem_fit)

    def _get_node_telemetry(self, node: HostNode) -> NodeTelemetry:
        if node.node_id == "local" and psutil:
            cpu = psutil.cpu_percent(interval=0.1)
            mem = psutil.virtual_memory().percent
            thermal = max(0.0, 1.0 - (cpu / 100.0) * 0.7 - (mem / 100.0) * 0.3)
            return NodeTelemetry(
                cpu_percent=cpu,
                memory_percent=mem,
                thermal_headroom=thermal,
                active_containers=len(self._history.get("local", [])),
                avg_job_duration_ms=self._avg_duration("local"),
            )

        simulated_cpu = node.simulated_base_load + random.uniform(0.05, 0.35)
        simulated_mem = random.uniform(20.0, 75.0)
        return NodeTelemetry(
            cpu_percent=simulated_cpu * 100,
            memory_percent=simulated_mem,
            thermal_headroom=max(0.0, 1.0 - simulated_cpu),
            active_containers=0,
            avg_job_duration_ms=self._avg_duration(node.node_id),
        )

    def _avg_duration(self, node_id: str) -> float:
        durations = self._job_durations.get(node_id, [])
        return sum(durations) / len(durations) if durations else 50.0

    def _build_rationale(
        self, node_id: str, telemetry: NodeTelemetry, scores: Dict[str, float]
    ) -> str:
        ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
        return (
            f"Selected '{node_id}' (score={scores[node_id]:.3f}). "
            f"CPU={telemetry.cpu_percent:.1f}% MEM={telemetry.memory_percent:.1f}% "
            f"thermal_headroom={telemetry.thermal_headroom:.2f}. "
            f"Ranking: {ranked[:3]}"
        )

    @classmethod
    def default_cluster(cls) -> "NeuralScheduler":
        return cls(
            [
                HostNode("local", weight=1.2),
                HostNode("edge-west", endpoint="10.0.0.11", simulated_base_load=0.2),
                HostNode("edge-east", endpoint="10.0.0.12", simulated_base_load=0.35),
            ]
        )
