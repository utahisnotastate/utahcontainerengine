"""
LUMEN RUNTIME - INERTIAL MEMORY MODULE (IMM)
Purpose: Atomic checkpointing for stateful container persistence.
"""

import logging
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from utah_snapshot import UtahSnapshotManager

logger = logging.getLogger("LUMEN_IMM")

CRIU_AVAILABLE = shutil.which("criu") is not None and sys.platform != "win32"


class InertialMemoryError(Exception):
    pass


class InertialMemoryModule:
    """CRIU-backed process freeze-frame snapshots (Linux production path)."""

    def __init__(self, container_pid: int, checkpoint_dir: str):
        self.pid = container_pid
        self.checkpoint_dir = Path(checkpoint_dir)

    def create_snapshot(self) -> bool:
        if not CRIU_AVAILABLE:
            raise InertialMemoryError("CRIU is not available on this host.")

        self.checkpoint_dir.mkdir(parents=True, exist_ok=True)
        cmd = [
            "criu",
            "dump",
            "-t",
            str(self.pid),
            "-D",
            str(self.checkpoint_dir),
            "--shell-job",
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            logger.error(f"CRIU dump failed: {result.stderr}")
            return False
        logger.info(f"CRIU snapshot stored at {self.checkpoint_dir}")
        return True

    def restore_from_snapshot(self) -> Optional[int]:
        if not self.checkpoint_dir.is_dir():
            raise InertialMemoryError("Checkpoint directory missing.")

        cmd = ["criu", "restore", "-D", str(self.checkpoint_dir), "--shell-job"]
        process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        logger.info("CRIU restore initiated")
        return process.pid

    def has_criu_checkpoint(self) -> bool:
        return (self.checkpoint_dir / "stats-dump").exists() or any(
            self.checkpoint_dir.glob("*.img")
        )


class InertialMemoryOrchestrator:
    """
    Watches running sandboxes and captures checkpoints on an interval.
    Uses CRIU when present; falls back to metadata snapshots otherwise.
    """

    def __init__(self, interval_seconds: float = 5.0):
        self.interval_seconds = interval_seconds
        self._watchers: Dict[str, threading.Thread] = {}
        self._stop_flags: Dict[str, threading.Event] = {}
        self._checkpoints: Dict[str, Path] = {}

    def register(
        self,
        profile_name: str,
        pid: int,
        scope_root: Path,
        profile: Optional[Dict[str, Any]] = None,
        on_checkpoint: Optional[Callable[[str, str], None]] = None,
        on_state_snapshot: Optional[Callable[[str, Dict[str, Any]], None]] = None,
    ) -> None:
        self.stop(profile_name)
        stop_event = threading.Event()
        self._stop_flags[profile_name] = stop_event
        checkpoint_dir = scope_root / ".uce_imm" / profile_name
        self._checkpoints[profile_name] = checkpoint_dir

        def watch_loop() -> None:
            metadata = UtahSnapshotManager(str(scope_root))
            while not stop_event.is_set():
                try:
                    os.kill(pid, 0)
                except OSError:
                    break

                mode = "metadata"
                if CRIU_AVAILABLE:
                    try:
                        imm = InertialMemoryModule(pid, str(checkpoint_dir))
                        if imm.create_snapshot():
                            mode = "criu"
                    except (InertialMemoryError, subprocess.SubprocessError):
                        pass

                metadata.capture(
                    label="latest",
                    profile=profile,
                    pid=pid,
                )
                checkpoint_dir.mkdir(parents=True, exist_ok=True)
                (checkpoint_dir / "mode.txt").write_text(mode, encoding="utf-8")

                if on_checkpoint:
                    on_checkpoint(profile_name, mode)

                if on_state_snapshot:
                    on_state_snapshot(
                        profile_name,
                        {
                            "profile_name": profile_name,
                            "pid": pid,
                            "mode": mode,
                            "scope_root": str(scope_root),
                            "profile": profile or {},
                            "checkpoint_dir": str(checkpoint_dir),
                        },
                    )

                stop_event.wait(self.interval_seconds)

        thread = threading.Thread(
            target=watch_loop, name=f"imm-{profile_name}", daemon=True
        )
        self._watchers[profile_name] = thread
        thread.start()
        logger.info(f"IMM watching '{profile_name}' pid={pid} every {self.interval_seconds}s")

    def stop(self, profile_name: str) -> None:
        event = self._stop_flags.pop(profile_name, None)
        if event:
            event.set()
        self._watchers.pop(profile_name, None)

    def restore(
        self,
        profile_name: str,
        scope_root: Path,
    ) -> Dict[str, Any]:
        """
        Attempt CRIU restore; return metadata profile for redeploy fallback.
        """
        checkpoint_dir = self._checkpoints.get(profile_name) or (
            scope_root / ".uce_imm" / profile_name
        )
        result: Dict[str, Any] = {"mode": "none", "profile": None, "restored_pid": None}

        if checkpoint_dir.is_dir():
            mode_file = checkpoint_dir / "mode.txt"
            if mode_file.is_file():
                result["mode"] = mode_file.read_text(encoding="utf-8").strip()

            if result["mode"] == "criu" and CRIU_AVAILABLE:
                try:
                    imm = InertialMemoryModule(0, str(checkpoint_dir))
                    if imm.has_criu_checkpoint():
                        result["restored_pid"] = imm.restore_from_snapshot()
                        result["mode"] = "criu_restored"
                        return result
                except (InertialMemoryError, subprocess.SubprocessError) as error:
                    logger.warning(f"CRIU restore failed: {error}")

        metadata = UtahSnapshotManager(str(scope_root)).load("latest")
        if metadata:
            result["profile"] = metadata.get("profile")
            result["mode"] = "metadata_redeploy"
        return result
