import unittest
from unittest.mock import patch

from binary_translation import BinaryTranslationLayer


class TestBinaryTranslationLayer(unittest.TestCase):
    def test_wrap_arm_on_x86_host(self):
        btl = BinaryTranslationLayer(host_arch="x86_64")
        with patch.object(btl, "resolve_qemu_binary", return_value="/usr/bin/qemu-aarch64"):
            cmd = btl.wrap_command("nginx:arm64", ["echo", "hi"])
        self.assertEqual(cmd[0], "/usr/bin/qemu-aarch64")

    def test_no_wrap_same_arch(self):
        btl = BinaryTranslationLayer(host_arch="x86_64")
        cmd = btl.wrap_command("nginx:amd64", ["echo", "hi"])
        self.assertEqual(cmd, ["echo", "hi"])

    def test_detect_binary_arch(self):
        btl = BinaryTranslationLayer()
        self.assertEqual(btl.detect_binary_arch("app:arm64"), "arm64")


if __name__ == "__main__":
    unittest.main()
