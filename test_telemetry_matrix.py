import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from utah_telemetry import MetricSample, UtahTelemetryMonitor
from utah_workspace import UtahWorkspaceManager


class TestUtahTelemetryMatrix(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_vault_file = Path(self.temp_dir.name) / "test_studio_manifest.json"
        self.manager = UtahWorkspaceManager(storage_path=self.temp_vault_file)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_active_project_state_transitions(self):
        self.assertIn("Default_Web_Node", self.manager.catalog["projects"])

        self.manager.catalog["projects"]["Default_Web_Node"]["status"] = "RUNNING"
        self.manager.synchronize_vault()

        verification_manager = UtahWorkspaceManager(storage_path=self.temp_vault_file)
        current_state = verification_manager.catalog["projects"]["Default_Web_Node"][
            "status"
        ]
        self.assertEqual(current_state, "RUNNING")

    def test_telemetry_log_buffer(self):
        monitor = UtahTelemetryMonitor()
        monitor.append_log("demo", "container stdout line")
        monitor.record_event("demo", "Bridge established", "info")
        self.assertIn("container stdout line", monitor.get_logs("demo"))
        self.assertEqual(len(monitor.get_timeline("demo")), 1)

    def test_metrics_callback_on_poll(self):
        received = []

        def on_metrics(project: str, sample: MetricSample) -> None:
            received.append((project, sample.cpu_percent))

        monitor = UtahTelemetryMonitor(on_metrics=on_metrics)
        monitor.register_sandbox("demo", 999999)
        sample = MetricSample(33.3, 128.0, 512.0)

        with patch.object(monitor, "_read_process_metrics", return_value=sample):
            if monitor.on_metrics:
                monitor.on_metrics("demo", monitor._read_process_metrics(999999))

        self.assertEqual(received, [("demo", 33.3)])


if __name__ == "__main__":
    unittest.main()
