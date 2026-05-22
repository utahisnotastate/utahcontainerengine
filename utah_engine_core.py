"""
UTAH CONTAINER ENGINE (UCE) CORE
Purpose: Bare-metal isolation without the daemon tax.
"""

import logging
import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Union

from binary_translation import BinaryTranslationLayer
from utah_isolation import (
    DirectMapFilesystem,
    IsolationError,
    apply_cgroup_limits,
    get_isolation_backend,
)

logging.basicConfig(level=logging.INFO, format="[UCE_CORE] %(levelname)s: %(message)s")


class UtahEngineCore:
    """
    Zero-daemon execution bridge: direct-map filesystem, namespace isolation,
    optional arch translation, and cgroup limits — no background dockerd.
    """

    def __init__(self, scopes_dir: Optional[Union[str, Path]] = None):
        self.logger = logging.getLogger("UCE_CORE")
        self.filesystem = DirectMapFilesystem(scopes_dir)
        self.isolation = get_isolation_backend()
        self.translator = BinaryTranslationLayer()
        self._active: Dict[int, Dict[str, Any]] = {}

    def spawn_isolated_process(
        self,
        image_id: str,
        command: Union[str, List[str]],
        environment: Optional[Dict[str, str]] = None,
        storage_mounts: Optional[Dict[str, str]] = None,
        background: bool = True,
        memory_limit_mb: Optional[int] = 512,
        on_log_line: Optional[Callable[[str], None]] = None,
        use_namespaces: bool = True,
    ) -> Optional[int]:
        """
        Creates a process-isolated scope using native OS primitives.
        Runtime is injected at launch and vanishes when the process exits.
        """
        self.logger.info(f"Manifesting isolated environment for {image_id}")

        if isinstance(command, str):
            command_list = command if os.name == "nt" else command.split()
        else:
            command_list = list(command)

        scope_root = self.filesystem.prepare_scope(image_id, storage_mounts)
        command_list = self.translator.wrap_command(image_id, command_list)
        launch_cmd = self.isolation.build_launch_command(
            scope_root, command_list, use_namespaces=use_namespaces
        )

        runtime_env = os.environ.copy()
        runtime_env["UCE_SCOPE_ROOT"] = str(scope_root)
        runtime_env["UCE_IMAGE"] = image_id
        runtime_env["UCE_ISOLATION"] = self.isolation.name
        for key, value in (environment or {}).items():
            runtime_env[str(key)] = str(value)

        try:
            process = subprocess.Popen(
                launch_cmd,
                env=runtime_env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                cwd=str(scope_root) if self.isolation.name == "windows-scoped" else None,
            )
        except Exception as error:
            self.logger.error(f"Manifestation error: {error}")
            raise IsolationError(str(error)) from error

        if memory_limit_mb:
            apply_cgroup_limits(process.pid, memory_mb=memory_limit_mb)

        self._active[process.pid] = {
            "image_id": image_id,
            "scope_root": scope_root,
            "process": process,
        }

        if background:
            self.logger.info(
                f"Scope active pid={process.pid} backend={self.isolation.name} "
                f"root={scope_root}"
            )
            if on_log_line:
                self._stream_output(process, on_log_line)
            return process.pid

        stdout, stderr = process.communicate()
        if process.returncode != 0:
            self.logger.error(stderr)
            return None
        if stdout and on_log_line:
            on_log_line(stdout.strip())
        return process.pid

    def terminate_process(self, pid: int) -> bool:
        entry = self._active.pop(pid, None)
        if not entry:
            return False
        proc = entry["process"]
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
        return True

    def get_process(self, pid: int) -> Optional[subprocess.Popen]:
        entry = self._active.get(pid)
        return entry["process"] if entry else None

    def get_scope_root(self, pid: int) -> Optional[Path]:
        entry = self._active.get(pid)
        return entry["scope_root"] if entry else None

    @staticmethod
    def _stream_output(process: subprocess.Popen, on_log_line: Callable[[str], None]) -> None:
        import threading

        def pump(stream, prefix: str) -> None:
            if stream is None:
                return
            for line in iter(stream.readline, ""):
                if line:
                    on_log_line(f"{prefix}{line.rstrip()}")

        if process.stdout:
            threading.Thread(target=pump, args=(process.stdout, ""), daemon=True).start()
        if process.stderr:
            threading.Thread(
                target=pump, args=(process.stderr, "[stderr] "), daemon=True
            ).start()
