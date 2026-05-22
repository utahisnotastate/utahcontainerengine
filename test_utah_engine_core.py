import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from utah_isolation import (
    ArchTranslator,
    DirectMapFilesystem,
    LinuxNamespaceBackend,
    WindowsScopedBackend,
)
from utah_engine_core import UtahEngineCore
from utah_snapshot import UtahSnapshotManager
from lumen_core import LumenEngine


class TestDirectMapFilesystem(unittest.TestCase):
    def test_prepare_scope_creates_root(self):
        with tempfile.TemporaryDirectory() as base:
            fs = DirectMapFilesystem(base)
            root = fs.prepare_scope("web_app", {"./data": "/var/www"})
            self.assertTrue(root.is_dir())


class TestArchTranslator(unittest.TestCase):
    def test_detects_arm_image(self):
        translator = ArchTranslator(host_arch="x86_64")
        self.assertTrue(translator.needs_translation("nginx:arm64"))

    def test_native_image_no_wrap(self):
        translator = ArchTranslator(host_arch="x86_64")
        cmd = translator.wrap_command("nginx:amd64", ["echo", "ok"])
        self.assertEqual(cmd, ["echo", "ok"])


class TestIsolationBackends(unittest.TestCase):
    def test_windows_backend_available(self):
        backend = WindowsScopedBackend()
        cmd = backend.build_launch_command(Path("/tmp/scope"), ["echo", "hi"], True)
        self.assertEqual(cmd, ["echo", "hi"])


class TestUtahSnapshot(unittest.TestCase):
    def test_capture_and_load(self):
        with tempfile.TemporaryDirectory() as base:
            manager = UtahSnapshotManager(base)
            manager.capture("latest", profile={"image": "nginx:alpine"}, pid=1234)
            loaded = manager.load("latest")
            self.assertIsNotNone(loaded)
            self.assertEqual(loaded["profile"]["image"], "nginx:alpine")


class TestUtahEngineCore(unittest.TestCase):
    def test_spawn_windows_scoped(self):
        with tempfile.TemporaryDirectory() as base:
            core = UtahEngineCore(scopes_dir=base)
            pid = core.spawn_isolated_process(
                image_id="nginx:alpine",
                command=["cmd", "/c", "echo", "uce-test"],
                environment={},
                background=False,
                use_namespaces=False,
            )
            self.assertIsNotNone(pid)


class TestLumenEngine(unittest.TestCase):
    def test_lumen_execute_returns_output(self):
        with tempfile.TemporaryDirectory() as base:
            engine = LumenEngine(base)
            out, err = engine.execute("echo lumen-ok", {}, background=False)
            self.assertIn("lumen-ok", out or err or "")


if __name__ == "__main__":
    unittest.main()
