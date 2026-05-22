"""
UTAH CONTAINER ENGINE - RESOURCE ALLOCATION MANAGER
System: Production-Grade Enterprise Architecture
"""

import logging
import os
import socket
from typing import Dict, List

logging.basicConfig(
    level=logging.INFO, format="[UTAH_RESOURCE] %(levelname)s: %(message)s"
)


class UtahResourceError(Exception):
    """Custom exception for resource conflicts within the host system."""

    pass


class UtahResourceManager:
    def __init__(self):
        self.allocated_ports: List[int] = []
        self.allocated_directories: List[str] = []

    def verify_and_allocate(self, specification: Dict) -> bool:
        """
        Validates that all required network ports are open and creates
        necessary storage directories before allowing the runtime to start.
        """
        try:
            self._verify_network_ports(specification.get("network_allocations", {}))
            self._provision_storage_mounts(specification.get("storage_mounts", {}))
            return True
        except UtahResourceError as error:
            logging.error(f"Resource allocation failed: {str(error)}")
            return False

    def _verify_network_ports(self, ports: Dict[int, int]) -> None:
        """Checks if the requested host ports are currently in use."""
        for host_port, _ in ports.items():
            test_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                test_socket.bind(("0.0.0.0", host_port))
                self.allocated_ports.append(host_port)
            except OSError:
                raise UtahResourceError(
                    f"Network Port {host_port} is already in use by another program."
                )
            finally:
                test_socket.close()

    def _provision_storage_mounts(self, volumes: Dict[str, str]) -> None:
        """Ensures required host directories exist before runtime launch."""
        for host_path, _ in volumes.items():
            if not os.path.exists(host_path):
                logging.info(f"Creating required storage directory: {host_path}")
                try:
                    os.makedirs(host_path, exist_ok=True)
                    self.allocated_directories.append(host_path)
                except OSError as error:
                    raise UtahResourceError(
                        f"Could not create storage directory at {host_path}: {str(error)}"
                    )
