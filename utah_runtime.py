"""
UTAH CONTAINER ENGINE - DIRECT DIRECTORY ISOLATION RUNTIME
System: Production-Grade Enterprise Architecture
"""

import logging
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from utah_engine_core import UtahEngineCore
from utah_snapshot import UtahSnapshotManager

logging.basicConfig(level=logging.INFO, format="[UTAH_ENGINE] %(levelname)s: %(message)s")


class UtahRuntimeSandbox:
    def __init__(self, profile_name: str, specification: Dict[str, Any]):
        self.profile_name = profile_name
        self.binary = specification.get("execution_binary")
        self.env = specification.get("environment_matrix", {})
        self.ports = specification.get("network_allocations", {})
        self.volumes = specification.get("storage_mounts", {})
        self.active_process = None
        self._pid: Optional[int] = None
        self._core = UtahEngineCore()
        self._snapshot: Optional[UtahSnapshotManager] = None

    def deploy_isolated_environment(
        self,
        background: bool = False,
        on_log_line: Optional[Callable[[str], None]] = None,
    ) -> bool:
        """
        Launches via UCE Core: direct-map storage, namespace isolation, zero daemon.
        """
        logging.info(
            f"Preparing sandboxed environment boundaries for: {self.profile_name}"
        )

        if not self.binary:
            logging.error(f"Execution target missing for profile: {self.profile_name}")
            return False

        message = f"[UCE Sandbox Initialized for {self.binary}]"
        command = self._build_launch_command(message)

        try:
            pid = self._core.spawn_isolated_process(
                image_id=self.binary,
                command=command,
                environment={str(k): str(v) for k, v in self.env.items()},
                storage_mounts=self.volumes,
                background=background,
                on_log_line=on_log_line,
                use_namespaces=sys.platform != "win32",
            )
            if pid is None:
                return False

            self._pid = pid
            self.active_process = self._core.get_process(pid)
            scope_root = self._core.get_scope_root(pid)
            if scope_root:
                self._snapshot = UtahSnapshotManager(str(scope_root))
                self._snapshot.capture(
                    profile={
                        "profile_name": self.profile_name,
                        "execution_binary": self.binary,
                        "environment_matrix": self.env,
                        "network_allocations": self.ports,
                        "storage_mounts": self.volumes,
                    },
                    pid=pid,
                )

            if background:
                logging.info(
                    f"Profile {self.profile_name} running in background (pid={pid})."
                )
                return True

            if self.active_process and self.active_process.returncode == 0:
                logging.info(f"Profile {self.profile_name} stabilized successfully.")
                return True
            logging.error(f"Profile {self.profile_name} crashed.")
            return False

        except Exception as error:
            logging.critical(f"System boundary breach or launch failure: {str(error)}")
            return False

    def _build_launch_command(self, message: str) -> List[str]:
        if sys.platform == "win32":
            return ["cmd", "/c", "echo", message]
        return ["echo", message]
