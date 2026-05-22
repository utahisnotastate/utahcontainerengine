"""
UTAH CONTAINER STUDIO - Workspace vault persistence and profile format conversion.
"""

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

WORKSPACE_ROOT = Path(__file__).resolve().parent
DEFAULT_VAULT_PATH = WORKSPACE_ROOT / "projects.json"
TEMPLATE_DIR = WORKSPACE_ROOT / "projects" / "templates"

logging.basicConfig(level=logging.INFO, format="[UTAH_STUDIO] %(levelname)s: %(message)s")


def _normalize_port_dict(ports: Union[Dict, List, None]) -> Dict[str, str]:
    if not ports:
        return {}
    if isinstance(ports, dict):
        return {str(k): str(v) for k, v in ports.items()}
    result: Dict[str, str] = {}
    for entry in ports:
        if ":" in str(entry):
            host, container = str(entry).split(":", 1)
            result[host] = container
        else:
            result[str(entry)] = str(entry)
    return result


def _normalize_volume_dict(volumes: Union[Dict, List, None]) -> Dict[str, str]:
    if not volumes:
        return {}
    if isinstance(volumes, dict):
        return {str(k): str(v) for k, v in volumes.items()}
    result: Dict[str, str] = {}
    for entry in volumes:
        if ":" in str(entry):
            host, sandbox = str(entry).split(":", 1)
            result[host] = sandbox
        else:
            result[str(entry)] = str(entry)
    return result


def profile_to_legacy(profile: Dict[str, Any]) -> Dict[str, Any]:
    """Convert vault profile to UtahParser legacy service config."""
    legacy: Dict[str, Any] = {
        "image": profile["image"],
        "environment": dict(profile.get("environment", {})),
    }
    ports = _normalize_port_dict(profile.get("ports"))
    if ports:
        legacy["ports"] = [f"{host}:{container}" for host, container in ports.items()]
    volumes = _normalize_volume_dict(profile.get("volumes"))
    if volumes:
        legacy["volumes"] = [f"{host}:{sandbox}" for host, sandbox in volumes.items()]
    return legacy


def legacy_to_vault_profile(legacy: Dict[str, Any], status: str = "STOPPED") -> Dict[str, Any]:
    """Convert legacy/parser config into vault storage shape."""
    return {
        "image": legacy.get("image", "ubuntu:latest"),
        "ports": _normalize_port_dict(legacy.get("ports")),
        "environment": dict(legacy.get("environment", {})),
        "volumes": _normalize_volume_dict(legacy.get("volumes")),
        "status": status,
    }


class UtahWorkspaceManager:
    """Handles persistence and verification of container project manifests locally."""

    def __init__(self, storage_path: Optional[Union[Path, str]] = None):
        self.storage_path = Path(storage_path or DEFAULT_VAULT_PATH)
        self.catalog = self._initialize_storage()

    def _initialize_storage(self) -> Dict[str, Any]:
        if not self.storage_path.exists():
            default_matrix = {
                "projects": {
                    "Default_Web_Node": {
                        "image": "nginx:alpine",
                        "ports": {"8080": "80"},
                        "environment": {"MODE": "PRODUCTION"},
                        "volumes": {"./web_root": "/usr/share/nginx/html"},
                        "status": "STOPPED",
                    }
                }
            }
            self._write_catalog(default_matrix)
            return default_matrix

        try:
            with open(self.storage_path, "r", encoding="utf-8") as file_buffer:
                data = json.load(file_buffer)
            if "projects" not in data:
                data = {"projects": data}
            return data
        except (json.JSONDecodeError, OSError) as error:
            logging.error(f"Storage state corruption detected. Rebuilding: {error}")
            return {"projects": {}}

    def _write_catalog(self, catalog: Dict[str, Any]) -> None:
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.storage_path, "w", encoding="utf-8") as file_buffer:
            json.dump(catalog, file_buffer, indent=4)

    def synchronize_vault(self) -> None:
        try:
            self._write_catalog(self.catalog)
        except OSError as error:
            logging.error(f"Failed to record state definitions to system storage: {error}")

    def list_projects(self) -> Dict[str, Dict[str, Any]]:
        return self.catalog.setdefault("projects", {})

    def get_project(self, name: str) -> Dict[str, Any]:
        return self.list_projects()[name]

    def add_project(self, name: str, profile: Dict[str, Any]) -> None:
        profile = dict(profile)
        profile.setdefault("status", "STOPPED")
        self.list_projects()[name] = profile
        self.synchronize_vault()

    def update_project(self, name: str, profile: Dict[str, Any]) -> None:
        self.list_projects()[name] = profile
        self.synchronize_vault()

    def set_status(self, name: str, status: str) -> None:
        if name in self.list_projects():
            self.list_projects()[name]["status"] = status
            self.synchronize_vault()

    def remove_project(self, name: str) -> None:
        self.list_projects().pop(name, None)
        self.synchronize_vault()


def load_template_library() -> Dict[str, Dict[str, Any]]:
    """Built-in templates plus JSON definitions from projects/templates/."""
    templates: Dict[str, Dict[str, Any]] = {
        "Secure Web Node (Nginx)": {
            "image": "nginx:alpine",
            "ports": {"8080": "80"},
            "environment": {"SECURITY_LEVEL": "HIGH"},
            "volumes": {"./site_payload": "/usr/share/nginx/html"},
        },
        "Relational Cache Engine (Redis)": {
            "image": "redis:7-alpine",
            "ports": {"6379": "6379"},
            "environment": {"APPEND_ONLY": "TRUE"},
            "volumes": {"./cache_vault": "/data"},
        },
        "Isolated Database Cluster (Postgres)": {
            "image": "postgres:16-alpine",
            "ports": {"5432": "5432"},
            "environment": {
                "POSTGRES_DB": "utah_prod",
                "POSTGRES_USER": "admin",
                "POSTGRES_PASSWORD": "sovereign_pass",
            },
            "volumes": {"./db_storage": "/var/lib/postgresql/data"},
        },
        "Node API Gateway": {
            "image": "node:20-alpine",
            "ports": {"3000": "3000"},
            "environment": {"NODE_ENV": "production"},
            "volumes": {"./api_workspace": "/app"},
        },
    }

    TEMPLATE_DIR.mkdir(parents=True, exist_ok=True)
    for path in sorted(TEMPLATE_DIR.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            title = data.get("title", path.stem.replace("_", " ").title())
            profile = data.get("profile", data)
            templates[title] = {
                k: v
                for k, v in profile.items()
                if k in ("image", "ports", "environment", "volumes")
            }
        except (json.JSONDecodeError, OSError):
            continue
    return templates
