import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from utah_resources import UtahResourceError, UtahResourceManager


class TestUtahResourceManager(unittest.TestCase):
    def setUp(self):
        self.manager = UtahResourceManager()

    def test_provision_storage_creates_missing_directory(self):
        with tempfile.TemporaryDirectory() as base:
            target = Path(base) / "app_data"
            spec = {"storage_mounts": {str(target): "/data"}}

            self.assertTrue(self.manager.verify_and_allocate(spec))
            self.assertTrue(target.is_dir())
            self.assertIn(str(target), self.manager.allocated_directories)

    def test_verify_free_network_port(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(("127.0.0.1", 0))
            free_port = sock.getsockname()[1]

        spec = {"network_allocations": {free_port: 8080}}
        self.assertTrue(self.manager.verify_and_allocate(spec))
        self.assertIn(free_port, self.manager.allocated_ports)

    def test_reject_busy_network_port(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as blocker:
            blocker.bind(("0.0.0.0", 0))
            busy_port = blocker.getsockname()[1]
            blocker.listen(1)

            spec = {"network_allocations": {busy_port: 80}}
            self.assertFalse(self.manager.verify_and_allocate(spec))

    def test_storage_creation_failure_raises(self):
        spec = {"storage_mounts": {"/blocked/path": "/data"}}
        with patch(
            "utah_resources.os.makedirs", side_effect=OSError("permission denied")
        ):
            with self.assertRaises(UtahResourceError):
                self.manager._provision_storage_mounts(spec["storage_mounts"])


if __name__ == "__main__":
    unittest.main()
