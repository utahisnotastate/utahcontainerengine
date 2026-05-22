"""
LUMEN RUNTIME - GLOBAL PEER-TO-PEER MESH (GP2PM)
Purpose: Decentralized state synchronization and service discovery (gossip + DHT).
"""

import hashlib
import json
import logging
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

logger = logging.getLogger("GP2PM")

MESH_REGISTRY_PATH = Path(__file__).resolve().parent / ".uce" / "mesh_registry.json"
_LOCAL_MESH_INSTANCES: Dict[str, "MeshNode"] = {}


@dataclass
class MeshPeer:
    node_id: str
    endpoint: str
    region: str = "default"
    last_seen: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


@dataclass
class MeshStateRecord:
    state_id: str
    node_id: str
    profile_name: str
    payload: Dict[str, Any]
    timestamp: str
    replicas: List[str] = field(default_factory=list)


class MeshNode:
    """
    Gossip-based mesh node with in-memory DHT for service discovery.
    Peers replicate IMM checkpoint metadata across the network.
    """

    def __init__(self, node_id: str, listen_endpoint: Optional[str] = None):
        self.node_id = node_id
        self.listen_endpoint = listen_endpoint or f"local://{node_id}"
        self.peers: Dict[str, MeshPeer] = {}
        self.dht: Dict[str, MeshStateRecord] = {}
        self._lock = threading.Lock()
        _LOCAL_MESH_INSTANCES[node_id] = self
        self._load_registry()

    @classmethod
    def get_node(cls, node_id: str) -> "MeshNode":
        """Return singleton in-process mesh node (local:// gossip transport)."""
        if node_id not in _LOCAL_MESH_INSTANCES:
            return cls(node_id)
        return _LOCAL_MESH_INSTANCES[node_id]

    def register_peer(self, peer: MeshPeer) -> None:
        with self._lock:
            self.peers[peer.node_id] = peer
        self._save_registry()
        logger.info(f"Peer registered: {peer.node_id} @ {peer.endpoint}")

    def discover_peers(self) -> List[MeshPeer]:
        with self._lock:
            return list(self.peers.values())

    def put_state(self, profile_name: str, state_data: Dict[str, Any]) -> str:
        state_id = hashlib.sha256(
            f"{self.node_id}:{profile_name}:{time.time()}".encode()
        ).hexdigest()[:16]
        record = MeshStateRecord(
            state_id=state_id,
            node_id=self.node_id,
            profile_name=profile_name,
            payload=state_data,
            timestamp=datetime.now(timezone.utc).isoformat(),
            replicas=[self.node_id],
        )
        with self._lock:
            self.dht[state_id] = record
            self.dht[f"profile:{profile_name}"] = record
        return state_id

    def get_state(self, profile_name: str) -> Optional[MeshStateRecord]:
        with self._lock:
            return self.dht.get(f"profile:{profile_name}")

    def broadcast_state(self, state_data: Dict[str, Any]) -> int:
        """Broadcast container state to all connected peers (gossip fan-out)."""
        profile = state_data.get("profile_name", "unknown")
        state_id = self.put_state(profile, state_data)
        delivered = 0

        for peer in self.discover_peers():
            if peer.node_id == self.node_id:
                continue
            if self._send_to_peer(peer, state_data):
                delivered += 1
                with self._lock:
                    record = self.dht.get(state_id)
                    if record and peer.node_id not in record.replicas:
                        record.replicas.append(peer.node_id)

        logger.info(
            f"Gossip broadcast {state_id} to {delivered} peers "
            f"(profile={profile})"
        )
        return delivered

    def _send_to_peer(self, peer: MeshPeer, data: Dict[str, Any]) -> bool:
        if peer.endpoint.startswith("local://"):
            remote = MeshNode.get_node(peer.node_id)
            remote.put_state(data.get("profile_name", "unknown"), data)
            return True

        if peer.endpoint.startswith("http"):
            try:
                body = json.dumps(
                    {"from": self.node_id, "state": data}
                ).encode("utf-8")
                request = urllib.request.Request(
                    peer.endpoint,
                    data=body,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(request, timeout=2.0) as response:
                    return response.status == 200
            except (urllib.error.URLError, TimeoutError, OSError) as error:
                logger.debug(f"Peer send failed {peer.node_id}: {error}")
                return False
        return False

    def ingest_remote_state(self, from_node: str, state_data: Dict[str, Any]) -> None:
        profile = state_data.get("profile_name", "unknown")
        state_id = self.put_state(profile, state_data)
        with self._lock:
            record = self.dht.get(state_id)
            if record and from_node not in record.replicas:
                record.replicas.append(from_node)

    def _load_registry(self) -> None:
        if not MESH_REGISTRY_PATH.is_file():
            return
        try:
            data = json.loads(MESH_REGISTRY_PATH.read_text(encoding="utf-8"))
            for entry in data.get("peers", []):
                self.peers[entry["node_id"]] = MeshPeer(**entry)
        except (json.JSONDecodeError, OSError, TypeError):
            pass

    def _save_registry(self) -> None:
        MESH_REGISTRY_PATH.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "node_id": self.node_id,
            "peers": [
                {
                    "node_id": p.node_id,
                    "endpoint": p.endpoint,
                    "region": p.region,
                    "last_seen": p.last_seen,
                }
                for p in self.peers.values()
            ],
        }
        MESH_REGISTRY_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def build_default_mesh(node_id: str = "local") -> MeshNode:
    mesh = MeshNode(node_id)
    defaults = [
        MeshPeer("edge-west", "local://edge-west", "us-west"),
        MeshPeer("edge-east", "local://edge-east", "us-east"),
        MeshPeer("edge-eu", "local://edge-eu", "eu-central"),
    ]
    for peer in defaults:
        if peer.node_id != node_id:
            mesh.register_peer(peer)
    return mesh
