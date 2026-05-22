"""
LUMEN RUNTIME - BINARY TRANSLATION LAYER (BTL)
Purpose: Cross-architecture execution (x86 / ARM / RISC-V) via QEMU user-mode hooks.
"""

import logging
import platform
import shutil
import subprocess
from dataclasses import dataclass
from typing import List, Optional, Union

logger = logging.getLogger("BTL_CORE")

ARCH_QEMU_MAP = {
    "amd64": "qemu-x86_64",
    "x86_64": "qemu-x86_64",
    "x86": "qemu-i386",
    "arm64": "qemu-aarch64",
    "aarch64": "qemu-aarch64",
    "arm": "qemu-arm",
    "riscv64": "qemu-riscv64",
}


@dataclass
class TranslationResult:
    success: bool
    stdout: str
    stderr: str
    command: List[str]


class BinaryTranslationLayer:
    """Transparent cross-arch execution using QEMU user-mode emulation."""

    def __init__(self, host_arch: Optional[str] = None):
        self.host_arch = (host_arch or platform.machine()).lower()

    def detect_binary_arch(self, image_or_path: str) -> str:
        value = image_or_path.lower()
        for arch in ("arm64", "aarch64", "riscv64", "amd64", "x86_64", "armhf", "arm"):
            if arch in value:
                return "arm64" if arch in ("arm64", "aarch64") else arch
        return "amd64"

    def needs_translation(self, guest_arch: str) -> bool:
        guest = guest_arch.lower()
        host = self.host_arch
        if "arm" in guest and "arm" not in host and "aarch" not in host:
            return True
        if guest in ("amd64", "x86_64", "x86") and "arm" in host:
            return True
        if "riscv" in guest and "riscv" not in host:
            return True
        return False

    def resolve_qemu_binary(self, guest_arch: str) -> Optional[str]:
        qemu_name = ARCH_QEMU_MAP.get(guest_arch.lower())
        if qemu_name:
            path = shutil.which(qemu_name)
            if path:
                return path
        for candidate in ARCH_QEMU_MAP.values():
            path = shutil.which(candidate)
            if path:
                return path
        return None

    def wrap_command(self, image_or_arch: str, command: List[str]) -> List[str]:
        guest_arch = self.detect_binary_arch(image_or_arch)
        if not self.needs_translation(guest_arch):
            return command
        qemu = self.resolve_qemu_binary(guest_arch)
        if qemu:
            logger.info(f"Translating {guest_arch} -> {self.host_arch} via {qemu}")
            return [qemu] + command
        logger.warning("QEMU not found; executing without translation.")
        return command

    def execute_foreign_binary(
        self,
        binary_path: str,
        args: Optional[List[str]] = None,
        guest_arch: Optional[str] = None,
    ) -> TranslationResult:
        args = args or []
        arch = guest_arch or self.detect_binary_arch(binary_path)
        cmd = self.wrap_command(arch, [binary_path] + args)
        try:
            logger.info(f"Translating and executing: {binary_path}")
            completed = subprocess.run(cmd, capture_output=True, text=True)
            return TranslationResult(
                success=completed.returncode == 0,
                stdout=completed.stdout,
                stderr=completed.stderr,
                command=cmd,
            )
        except Exception as error:
            logger.error(f"Translation failure: {error}")
            return TranslationResult(False, "", str(error), cmd)
