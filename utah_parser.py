"""
UTAH CONTAINER ENGINE - CONFIGURATION & MIGRATION CORE
System: Production-Grade Enterprise Architecture
"""

import json
import os
from typing import Dict, Any, List


class UtahConfigurationError(Exception):
    """Custom exception for configuration anomalies within the Utah Engine."""

    pass


class UtahParser:
    def __init__(self):
        self.supported_versions: List[str] = ["1.0", "2.0"]

    def translate_legacy_spec(self, raw_manifest: str) -> Dict[str, Any]:
        """
        Parses legacy format definitions and upgrades them to the high-efficiency
        Utah Container Specification format, ensuring seamless user migration.
        """
        if not raw_manifest.strip():
            raise UtahConfigurationError("Manifest data stream cannot be empty.")

        try:
            legacy_data = json.loads(raw_manifest)
        except json.JSONDecodeError as error:
            raise UtahConfigurationError(f"Malformed structural formatting: {str(error)}")

        utah_spec = {
            "engine_version": "1.0",
            "runtime_profiles": {},
        }

        services = legacy_data.get("services", legacy_data)
        for service_name, config in services.items():
            if not isinstance(config, dict):
                raise UtahConfigurationError(
                    f"Invalid attribute structure on node: {service_name}"
                )

            utah_spec["runtime_profiles"][service_name] = {
                "execution_binary": config.get("image", "ubuntu:latest"),
                "environment_matrix": config.get("environment", {}),
                "network_allocations": self._parse_port_mappings(config.get("ports", [])),
                "storage_mounts": self._parse_volume_mappings(config.get("volumes", [])),
                "isolation_level": "maximum",
            }

        return utah_spec

    def _parse_port_mappings(self, raw_ports: List[str]) -> Dict[int, int]:
        mappings = {}
        for port_entry in raw_ports:
            try:
                if ":" in port_entry:
                    host_side, container_side = port_entry.split(":")
                    mappings[int(host_side)] = int(container_side)
                else:
                    mappings[int(port_entry)] = int(port_entry)
            except ValueError:
                raise UtahConfigurationError(
                    f"Invalid network port structural configuration: {port_entry}"
                )
        return mappings

    def _parse_volume_mappings(self, raw_volumes: List[str]) -> Dict[str, str]:
        mappings = {}
        for volume_entry in raw_volumes:
            if ":" in volume_entry:
                host_path, sandbox_path = volume_entry.split(":")
                mappings[os.path.abspath(host_path)] = sandbox_path
            else:
                mappings[os.path.abspath(volume_entry)] = volume_entry
        return mappings
