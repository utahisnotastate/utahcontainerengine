import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from inertial_memory import (
    CRIU_AVAILABLE,
    InertialMemoryModule,
    InertialMemoryOrchestrator,
)
from utah_snapshot import UtahSnapshotManager


class TestInertialMemoryModule(unittest.TestCase):
    def test_criu_availability_flag(self):
        self.assertIsInstance(CRIU_AVAILABLE, bool)

    @unittest.skipUnless(CRIU_AVAILABLE, "CRIU not installed")
    def test_create_snapshot_requires_live_pid(self):
        with tempfile.TemporaryDirectory() as base:
            imm = InertialMemoryModule(999999, base)
            self.assertFalse(imm.create_snapshot())


class TestInertialMemoryOrchestrator(unittest.TestCase):
    def test_metadata_checkpoint_on_register(self):
        orch = InertialMemoryOrchestrator(interval_seconds=0.2)
        with tempfile.TemporaryDirectory() as base:
            scope = Path(base)
            captured = []

            import os

            pid = os.getpid()
            orch.register(
                "demo",
                pid,
                scope,
                profile={"image": "nginx:alpine"},
                on_checkpoint=lambda name, mode: captured.append(mode),
            )
            import time

            time.sleep(0.6)
            orch.stop("demo")
            self.assertTrue((scope / ".uce_snapshots" / "latest.json").exists())
            self.assertTrue(captured)


class TestSnapshotFallback(unittest.TestCase):
    def test_resume_profile_from_metadata(self):
        with tempfile.TemporaryDirectory() as base:
            manager = UtahSnapshotManager(base)
            manager.capture("latest", profile={"image": "redis:7-alpine"}, pid=42)
            profile = manager.resume_profile("latest")
            self.assertEqual(profile["image"], "redis:7-alpine")


if __name__ == "__main__":
    unittest.main()
