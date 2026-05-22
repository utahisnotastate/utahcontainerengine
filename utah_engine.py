"""
UTAH CONTAINER ENGINE - Migration orchestrator
Translates legacy manifests and deploys isolated runtime profiles.
"""

import asyncio
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from utah_network import run_bridges_for_spec
from utah_parser import UtahConfigurationError, UtahParser
from utah_resources import UtahResourceManager
from utah_runtime import UtahRuntimeSandbox


def load_manifest(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def deploy_profiles(utah_spec: Dict[str, Any]) -> bool:
    profiles = utah_spec.get("runtime_profiles", {})
    if not profiles:
        return False

    resource_manager = UtahResourceManager()
    bridge_mappings: dict[int, int] = {}
    all_ok = True

    for name, spec in profiles.items():
        if not resource_manager.verify_and_allocate(spec):
            all_ok = False
            continue

        port_mappings = spec.get("network_allocations", {})
        sandbox = UtahRuntimeSandbox(name, spec)
        if not sandbox.deploy_isolated_environment(background=bool(port_mappings)):
            all_ok = False
            continue
        bridge_mappings.update(port_mappings)

    if all_ok and bridge_mappings:
        try:
            asyncio.run(run_bridges_for_spec(bridge_mappings))
        except KeyboardInterrupt:
            pass

    return all_ok


def main(argv: Optional[List[str]] = None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    if not argv:
        print("Usage: python utah_engine.py <legacy-manifest.json>")
        return 1

    manifest_path = Path(argv[0])
    if not manifest_path.is_file():
        print(f"Manifest not found: {manifest_path}")
        return 1

    parser = UtahParser()
    try:
        utah_spec = parser.translate_legacy_spec(load_manifest(manifest_path))
    except UtahConfigurationError as error:
        print(f"Configuration error: {error}")
        return 1

    print(json.dumps(utah_spec, indent=2))
    return 0 if deploy_profiles(utah_spec) else 1


if __name__ == "__main__":
    raise SystemExit(main())
