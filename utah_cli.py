"""
UTAH CONTAINER ENGINE - COMMAND LINE INTERFACE
System: Production-Grade Enterprise Architecture
"""

import argparse
import asyncio
import logging
import sys
from typing import Dict

from utah_network import run_bridges_for_spec
from utah_parser import UtahConfigurationError, UtahParser
from utah_resources import UtahResourceManager
from utah_runtime import UtahRuntimeSandbox

logging.basicConfig(level=logging.INFO, format="[UTAH_CLI] %(levelname)s: %(message)s")


class UtahCLI:
    def __init__(self, argv=None):
        self.arg_parser = argparse.ArgumentParser(
            description="Utah Container Engine - High Efficiency App Launcher"
        )
        self.arg_parser.add_argument(
            "action", choices=["start"], help="Action to perform (e.g., start)"
        )
        self.arg_parser.add_argument(
            "file", help="Path to the deployment configuration JSON file"
        )
        self._argv = argv

    def execute(self) -> int:
        """Parse user command, verify resources, and launch profiles."""
        args = self.arg_parser.parse_args(self._argv)

        if args.action == "start":
            return self._start_engine(args.file)
        return 1

    def _start_engine(self, file_path: str) -> int:
        try:
            with open(file_path, "r", encoding="utf-8") as config_file:
                raw_data = config_file.read()
        except FileNotFoundError:
            logging.error(f"Configuration file not found: {file_path}")
            return 1

        parser_module = UtahParser()
        try:
            utah_spec = parser_module.translate_legacy_spec(raw_data)
        except UtahConfigurationError as error:
            logging.error(f"Failed to translate configuration: {str(error)}")
            return 1

        resource_manager = UtahResourceManager()
        exit_code = 0
        bridge_mappings: Dict[int, int] = {}

        for profile_name, spec in utah_spec["runtime_profiles"].items():
            logging.info(f"Initializing deployment sequence for: {profile_name}")

            if not resource_manager.verify_and_allocate(spec):
                logging.error(
                    f"Deployment aborted for '{profile_name}' due to missing resources."
                )
                exit_code = 1
                continue

            port_mappings = spec.get("network_allocations", {})
            use_bridges = bool(port_mappings)
            sandbox = UtahRuntimeSandbox(profile_name, spec)

            if sandbox.deploy_isolated_environment(background=use_bridges):
                logging.info(f"App '{profile_name}' is now running efficiently.")
                for host_port, sandbox_port in port_mappings.items():
                    if host_port in bridge_mappings:
                        logging.error(
                            f"Host port {host_port} already mapped by another profile."
                        )
                        exit_code = 1
                        continue
                    bridge_mappings[host_port] = sandbox_port
            else:
                logging.error(f"App '{profile_name}' failed to launch.")
                exit_code = 1

        if exit_code == 0 and bridge_mappings:
            logging.info(
                "Starting direct network bridges (Ctrl+C to dismantle)..."
            )
            try:
                asyncio.run(run_bridges_for_spec(bridge_mappings))
            except KeyboardInterrupt:
                logging.info("Network bridges dismantled cleanly.")

        return exit_code


def main(argv=None) -> int:
    cli = UtahCLI(argv=argv)
    return cli.execute()


if __name__ == "__main__":
    raise SystemExit(main())
