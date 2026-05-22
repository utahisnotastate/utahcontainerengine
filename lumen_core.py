"""
LUMEN RUNTIME - CORE ENGINE
Version: 1.0 (Omega-23 Baseline)
Purpose: Daemon-less, process-isolated execution (UCE peer runtime).
"""

import logging
import os
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

from lumen_orchestrator import LumenOrchestrator
from utah_engine_core import UtahEngineCore
from utah_isolation import DirectMapFilesystem

logging.basicConfig(level=logging.INFO, format="[LUMEN::%(levelname)s] %(message)s")


class LumenEngine:
    """
    Scoped-folder runtime with priority-locked processes.
    Delegates to UtahEngineCore for zero-daemon isolation.
    """

    def __init__(self, root_dir: str):
        self.root_dir = os.path.abspath(root_dir)
        Path(self.root_dir).mkdir(parents=True, exist_ok=True)
        self.logger = logging.getLogger("LumenEngine")
        self._core = UtahEngineCore(scopes_dir=self.root_dir)
        self.filesystem = DirectMapFilesystem(self.root_dir)
        self.orchestrator = LumenOrchestrator()

    def execute(
        self,
        command: str,
        env_vars: Optional[Dict[str, str]] = None,
        image_id: str = "lumen/scoped:latest",
        background: bool = False,
    ) -> Union[Tuple[str, str], Optional[int]]:
        """
        Executes a command within an isolated Lumen scope.
        Returns (stdout, stderr) when background=False, else pid.
        """
        self.logger.info(f"Manifesting scope in {self.root_dir}")

        storage_mounts = {self.root_dir: "/workspace"}
        env = dict(env_vars or {})
        env.setdefault("LUMEN_ROOT", self.root_dir)

        if background:
            pid = self._core.spawn_isolated_process(
                image_id=image_id,
                command=self._parse_command(command),
                environment=env,
                storage_mounts=storage_mounts,
                background=True,
                use_namespaces=os.name != "nt",
            )
            return pid

        pid = self._core.spawn_isolated_process(
            image_id=image_id,
            command=self._parse_command(command),
            environment=env,
            storage_mounts=storage_mounts,
            background=False,
            use_namespaces=os.name != "nt",
        )
        if pid is None:
            return None, "Execution failed"
        proc = self._core.get_process(pid)
        if not proc:
            return "", ""
        stdout, stderr = proc.communicate()
        return stdout or "", stderr or ""

    def snapshot_state(self, label: str = "latest") -> Path:
        from utah_snapshot import UtahSnapshotManager

        manager = UtahSnapshotManager(self.root_dir)
        return manager.capture(label)

    def deploy_profile(self, profile_name: str, legacy_config: dict) -> bool:
        result = self.orchestrator.deploy_with_placement(profile_name, legacy_config)
        return result.success

    def restore_profile(self, profile_name: str, legacy_config: dict) -> bool:
        result = self.orchestrator.restore_profile(profile_name, legacy_config)
        return result.success

    @staticmethod
    def _parse_command(command: str) -> List[str]:
        if os.name == "nt":
            return ["cmd", "/c", command]
        return ["/bin/sh", "-c", command]


def main() -> None:
    import sys

    if len(sys.argv) < 3:
        print("Usage: python lumen_core.py <root_dir> <command>")
        raise SystemExit(1)
    engine = LumenEngine(sys.argv[1])
    out, err = engine.execute(" ".join(sys.argv[2:]), {})
    if out:
        print(out)
    if err:
        print(err, file=sys.stderr)


if __name__ == "__main__":
    main()
