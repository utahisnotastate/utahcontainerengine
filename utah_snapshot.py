"""
UTAH CONTAINER ENGINE - Stateful live-checkpoint metadata (resume profiles).
"""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

logger = logging.getLogger("UCE_SNAPSHOT")

SNAPSHOT_DIR_NAME = ".uce_snapshots"


class UtahSnapshotManager:
    """
    Captures scope configuration and runtime markers for resume-after-interrupt.
    Full memory checkpointing requires OS-level CRIU; this layer persists
    restorable deployment state for instant profile recovery.
    """

    def __init__(self, scope_root: str):
        self.scope_root = Path(scope_root)
        self.snapshot_dir = self.scope_root / SNAPSHOT_DIR_NAME
        self.snapshot_dir.mkdir(parents=True, exist_ok=True)

    def capture(
        self,
        label: str = "latest",
        profile: Optional[Dict[str, Any]] = None,
        pid: Optional[int] = None,
    ) -> Path:
        payload = {
            "label": label,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "scope_root": str(self.scope_root.resolve()),
            "pid": pid,
            "profile": profile or {},
            "checkpoint_type": "stateful_metadata",
        }
        path = self.snapshot_dir / f"{label}.json"
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        logger.info(f"Snapshot captured: {path}")
        return path

    def load(self, label: str = "latest") -> Optional[Dict[str, Any]]:
        path = self.snapshot_dir / f"{label}.json"
        if not path.is_file():
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def list_snapshots(self) -> list[str]:
        return sorted(p.stem for p in self.snapshot_dir.glob("*.json"))

    def resume_profile(self, label: str = "latest") -> Optional[Dict[str, Any]]:
        data = self.load(label)
        if not data:
            logger.warning(f"No snapshot found for label: {label}")
            return None
        logger.info(f"Resume profile loaded from snapshot '{label}'")
        return data.get("profile")
