"""
UTAH CONTAINER ENGINE - Platform isolation, direct-map storage, and arch translation.
"""

import logging
import os
import platform
import shutil
import subprocess
import sys
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger("UCE_ISOLATION")

WORKSPACE_ROOT = Path(__file__).resolve().parent / ".uce" / "scopes"


class IsolationError(Exception):
    pass


class DirectMapFilesystem:
    """
    Direct-Map storage: application reads/writes host folders directly inside a
    scoped root — no overlay-fs virtualization layer.
    """

    def __init__(self, base_dir: Optional[Path] = None):
        self.base_dir = Path(base_dir or WORKSPACE_ROOT)
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def prepare_scope(
        self, scope_id: str, storage_mounts: Optional[Dict[str, str]] = None
    ) -> Path:
        scope_root = self.base_dir / scope_id.replace(":", "_").replace("/", "_")
        scope_root.mkdir(parents=True, exist_ok=True)

        for host_path, sandbox_rel in (storage_mounts or {}).items():
            host = Path(host_path)
            if not host.is_absolute():
                host = (Path.cwd() / host).resolve()
            host.mkdir(parents=True, exist_ok=True)
            target = scope_root / sandbox_rel.lstrip("/")
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists() or target.is_symlink():
                if target.is_symlink() or target.is_file():
                    target.unlink()
                elif target.is_dir() and not any(target.iterdir()):
                    pass
            try:
                if sys.platform == "win32":
                    # Junction/symlink: use resolved host path as direct map target
                    if not target.exists():
                        target.symlink_to(host, target_is_directory=True)
                else:
                    if target.exists():
                        if target.is_symlink():
                            target.unlink()
                    os.symlink(host, target)
            except OSError:
                # Fallback: mirror path marker file for scoped execution cwd
                marker = scope_root / ".direct_map"
                marker.write_text(f"{host} -> {sandbox_rel}\n", encoding="utf-8")

        return scope_root.resolve()


class ArchTranslator:
    """Thin translation layer for cross-architecture image execution."""

    def __init__(self, host_arch: Optional[str] = None):
        self.host_arch = (host_arch or platform.machine()).lower()

    def detect_image_arch(self, image_id: str) -> str:
        image_lower = image_id.lower()
        if any(tag in image_lower for tag in ("arm64", "aarch64", "arm/v8")):
            return "arm64"
        if any(tag in image_lower for tag in ("arm/v7", "armhf")):
            return "arm"
        if "amd64" in image_lower or "x86_64" in image_lower:
            return "amd64"
        return "amd64"

    def needs_translation(self, image_id: str) -> bool:
        image_arch = self.detect_image_arch(image_id)
        host = self.host_arch
        if "arm" in image_arch and "arm" not in host and "aarch" not in host:
            return True
        if "amd64" in image_arch and "arm" in host:
            return True
        return False

    def wrap_command(self, image_id: str, command: List[str]) -> List[str]:
        if not self.needs_translation(image_id):
            return command
        qemu = shutil.which("qemu-x86_64") or shutil.which("qemu-aarch64")
        if qemu:
            logger.info(
                f"Arch translation active for {image_id} via {qemu} (host={self.host_arch})"
            )
            return [qemu] + command
        logger.warning(
            f"Image {image_id} requires arch translation but QEMU was not found; "
            "running natively (may fail)."
        )
        return command


class IsolationBackend(ABC):
    @abstractmethod
    def build_launch_command(
        self, scope_root: Path, command: List[str], use_namespaces: bool
    ) -> List[str]:
        pass

    @property
    @abstractmethod
    def name(self) -> str:
        pass


class LinuxNamespaceBackend(IsolationBackend):
    """Daemon-less namespace isolation via unshare + chroot."""

    name = "linux-namespace"

    def __init__(self):
        self._unshare = shutil.which("unshare")

    def is_available(self) -> bool:
        return self._unshare is not None and os.name == "posix"

    def build_launch_command(
        self, scope_root: Path, command: List[str], use_namespaces: bool
    ) -> List[str]:
        if use_namespaces and self.is_available():
            shell_cmd = subprocess.list2cmdline(command) if sys.platform == "win32" else " ".join(
                _quote_arg(arg) for arg in command
            )
            return [
                self._unshare,
                "-p",
                "-f",
                "-n",
                "--mount-proc",
                "chroot",
                str(scope_root),
                "/bin/sh",
                "-c",
                shell_cmd,
            ]
        return command


class WindowsScopedBackend(IsolationBackend):
    """Scoped-folder execution without dockerd (direct-map + process boundary)."""

    name = "windows-scoped"

    def is_available(self) -> bool:
        return True

    def build_launch_command(
        self, scope_root: Path, command: List[str], use_namespaces: bool
    ) -> List[str]:
        return command


def _quote_arg(arg: str) -> str:
    if " " in arg or "'" in arg:
        return "'" + arg.replace("'", "'\\''") + "'"
    return arg


def get_isolation_backend() -> IsolationBackend:
    if sys.platform == "win32":
        return WindowsScopedBackend()
    return LinuxNamespaceBackend()


def apply_cgroup_limits(
    pid: int, memory_mb: Optional[int] = None, cpu_percent: Optional[int] = None
) -> bool:
    """
    Best-effort cgroup v2 limits (Linux). Returns True if applied.
    """
    if sys.platform == "win32" or memory_mb is None:
        return False
    cgroup_base = Path("/sys/fs/cgroup")
    if not cgroup_base.exists():
        return False
    try:
        scope_dir = cgroup_base / f"utah.slice/uce-{pid}"
        scope_dir.mkdir(parents=True, exist_ok=True)
        (scope_dir / "cgroup.procs").write_text(f"{pid}\n", encoding="utf-8")
        if memory_mb:
            (scope_dir / "memory.max").write_text(
                str(memory_mb * 1024 * 1024), encoding="utf-8"
            )
        return True
    except OSError as error:
        logger.debug(f"cgroup limit skipped: {error}")
        return False
