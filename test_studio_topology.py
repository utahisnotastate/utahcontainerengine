import json
import os
import tempfile
import unittest
from pathlib import Path

from utah_studio import UtahStudioEngine
from utah_workspace import (
    UtahWorkspaceManager,
    legacy_to_vault_profile,
    load_template_library,
    profile_to_legacy,
)


class TestUtahStudioTopology(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.test_vault_path = Path(self.temp_dir.name) / "test_projects_registry.json"
        self.manager = UtahWorkspaceManager(storage_path=self.test_vault_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_state_persistence_layer(self):
        self.assertIn("Default_Web_Node", self.manager.catalog["projects"])

        self.manager.catalog["projects"]["New_Visual_Card"] = {
            "image": "redis:7-alpine",
            "ports": {"6379": "6379"},
            "status": "STOPPED",
        }
        self.manager.synchronize_vault()

        independent_reader = UtahWorkspaceManager(storage_path=self.test_vault_path)
        self.assertIn("New_Visual_Card", independent_reader.catalog["projects"])
        self.assertEqual(
            independent_reader.catalog["projects"]["New_Visual_Card"]["image"],
            "redis:7-alpine",
        )

    def test_vault_legacy_round_trip(self):
        vault_profile = {
            "image": "nginx:alpine",
            "ports": {"9090": "80"},
            "environment": {"MODE": "TEST"},
            "volumes": {"./data": "/usr/share/nginx/html"},
            "status": "STOPPED",
        }
        legacy = profile_to_legacy(vault_profile)
        self.assertIn("9090:80", legacy["ports"])
        restored = legacy_to_vault_profile(legacy)
        self.assertEqual(restored["ports"], {"9090": "80"})

    def test_template_library_contains_core_stencils(self):
        templates = load_template_library()
        self.assertIn("Secure Web Node (Nginx)", templates)
        self.assertIn("Isolated Database Cluster (Postgres)", templates)
        self.assertIn("Starter Web Server", templates)

    def test_vibe_engine_maps_database_intent(self):
        engine = UtahStudioEngine()
        legacy = engine.process_vibe_intent(
            "Deploy postgres database on port 5432 with ./db_storage"
        )
        vault = legacy_to_vault_profile(legacy)
        self.assertIn("postgres", vault["image"])
        self.assertIn("5432", vault["ports"])


if __name__ == "__main__":
    unittest.main()
