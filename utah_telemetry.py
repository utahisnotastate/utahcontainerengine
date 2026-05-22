"""
UTAH CONTAINER STUDIO - Holographic telemetry, log streaming, and resource metrics.
"""

import logging
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Deque, Dict, List, Optional

try:
    import psutil
except ImportError:
    psutil = None  # type: ignore

LogCallback = Callable[[str, str], None]
MetricsCallback = Callable[[str, "MetricSample"], None]
AlertCallback = Callable[[str, str], None]

MAX_LOG_LINES = 500
MAX_SPARKLINE_POINTS = 40


@dataclass
class MetricSample:
    cpu_percent: float
    memory_mb: float
    memory_limit_mb: float
    timestamp: str = field(default_factory=lambda: datetime.now().strftime("%H:%M:%S"))


@dataclass
class TimelineEvent:
    timestamp: str
    label: str
    level: str = "info"


class UtahTelemetryMonitor:
    """
    Thread-isolated monitor: captures logs, polls CPU/RAM for sandbox PIDs,
    maintains sparkline history and deployment timeline.
    """

    def __init__(
        self,
        on_log: Optional[LogCallback] = None,
        on_metrics: Optional[MetricsCallback] = None,
        on_alert: Optional[AlertCallback] = None,
        poll_interval: float = 1.5,
    ):
        self.on_log = on_log
        self.on_metrics = on_metrics
        self.on_alert = on_alert
        self.poll_interval = poll_interval
        self._profiles: Dict[str, Dict] = {}
        self._lock = threading.Lock()
        self._active = False
        self._thread: Optional[threading.Thread] = None
        self._system_memory_mb = self._detect_system_memory_mb()

    def _detect_system_memory_mb(self) -> float:
        if psutil:
            return psutil.virtual_memory().total / (1024 * 1024)
        return 512.0

    def start(self) -> None:
        if self._active:
            return
        self._active = True
        self._thread = threading.Thread(target=self._poll_loop, name="uce-telemetry", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._active = False

    def register_sandbox(self, project_name: str, pid: int) -> None:
        with self._lock:
            self._profiles[project_name] = {
                "pid": pid,
                "logs": deque(maxlen=MAX_LOG_LINES),
                "cpu_history": deque(maxlen=MAX_SPARKLINE_POINTS),
                "mem_history": deque(maxlen=MAX_SPARKLINE_POINTS),
                "timeline": deque(maxlen=100),
                "last_alert": "",
            }
        self.record_event(project_name, "Sandbox process registered", "info")

    def unregister_sandbox(self, project_name: str) -> None:
        with self._lock:
            self._profiles.pop(project_name, None)
        self.record_event(project_name, "Sandbox dissolved", "info")

    def append_log(self, project_name: str, line: str) -> None:
        if not line:
            return
        with self._lock:
            entry = self._profiles.setdefault(
                project_name,
                {
                    "pid": None,
                    "logs": deque(maxlen=MAX_LOG_LINES),
                    "cpu_history": deque(maxlen=MAX_SPARKLINE_POINTS),
                    "mem_history": deque(maxlen=MAX_SPARKLINE_POINTS),
                    "timeline": deque(maxlen=100),
                    "last_alert": "",
                },
            )
            entry["logs"].append(line)
        if self.on_log:
            self.on_log(project_name, line)

    def record_event(self, project_name: str, label: str, level: str = "info") -> None:
        event = TimelineEvent(datetime.now().strftime("%H:%M:%S"), label, level)
        with self._lock:
            entry = self._profiles.setdefault(
                project_name,
                {
                    "pid": None,
                    "logs": deque(maxlen=MAX_LOG_LINES),
                    "cpu_history": deque(maxlen=MAX_SPARKLINE_POINTS),
                    "mem_history": deque(maxlen=MAX_SPARKLINE_POINTS),
                    "timeline": deque(maxlen=100),
                    "last_alert": "",
                },
            )
            entry["timeline"].append(event)
        self.append_log(project_name, f"[{level.upper()}] {label}")

    def get_logs(self, project_name: str) -> List[str]:
        with self._lock:
            entry = self._profiles.get(project_name)
            return list(entry["logs"]) if entry else []

    def get_timeline(self, project_name: str) -> List[TimelineEvent]:
        with self._lock:
            entry = self._profiles.get(project_name)
            return list(entry["timeline"]) if entry else []

    def get_cpu_history(self, project_name: str) -> List[float]:
        with self._lock:
            entry = self._profiles.get(project_name)
            return list(entry["cpu_history"]) if entry else []

    def _read_process_metrics(self, pid: int) -> MetricSample:
        if psutil:
            try:
                proc = psutil.Process(pid)
                cpu = proc.cpu_percent(interval=None)
                mem = proc.memory_info().rss / (1024 * 1024)
                return MetricSample(cpu, mem, self._system_memory_mb)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
        return MetricSample(0.0, 0.0, self._system_memory_mb)

    def _poll_loop(self) -> None:
        while self._active:
            with self._lock:
                names = list(self._profiles.keys())

            for name in names:
                with self._lock:
                    entry = self._profiles.get(name)
                    if not entry:
                        continue
                    pid = entry.get("pid")

                if not pid:
                    continue

                sample = self._read_process_metrics(pid)
                with self._lock:
                    entry = self._profiles.get(name)
                    if entry:
                        entry["cpu_history"].append(sample.cpu_percent)
                        entry["mem_history"].append(sample.memory_mb)

                if self.on_metrics:
                    self.on_metrics(name, sample)

                self._check_alerts(name, sample, entry)

            time.sleep(self.poll_interval)

    def _check_alerts(self, name: str, sample: MetricSample, entry: Optional[dict]) -> None:
        if not entry:
            return
        alert = ""
        if sample.cpu_percent >= 85.0:
            alert = f"CPU load critical: {sample.cpu_percent:.1f}%"
        elif sample.memory_mb >= sample.memory_limit_mb * 0.85:
            alert = f"Memory pressure: {sample.memory_mb:.1f} MB"

        if alert and entry.get("last_alert") != alert:
            entry["last_alert"] = alert
            self.record_event(name, alert, "warn")
            if self.on_alert:
                self.on_alert(name, alert)
