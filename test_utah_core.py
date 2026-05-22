import json
import unittest

from utah_parser import UtahConfigurationError, UtahParser


class TestUtahEngineCore(unittest.TestCase):
    def setUp(self):
        self.parser = UtahParser()

    def test_successful_migration_path(self):
        legacy_input = {
            "services": {
                "web_app": {
                    "image": "nginx:alpine",
                    "ports": ["8080:80"],
                    "environment": {"PRODUCTION": "TRUE"},
                }
            }
        }

        manifest_str = json.dumps(legacy_input)
        result = self.parser.translate_legacy_spec(manifest_str)

        self.assertIn("web_app", result["runtime_profiles"])
        self.assertEqual(
            result["runtime_profiles"]["web_app"]["execution_binary"], "nginx:alpine"
        )
        self.assertEqual(
            result["runtime_profiles"]["web_app"]["network_allocations"][8080], 80
        )

    def test_empty_manifest_rejection(self):
        with self.assertRaises(UtahConfigurationError):
            self.parser.translate_legacy_spec("")

    def test_malformed_port_handling(self):
        broken_input = {
            "services": {
                "database": {
                    "image": "postgres:15",
                    "ports": ["broken_port_string"],
                }
            }
        }
        with self.assertRaises(UtahConfigurationError):
            self.parser.translate_legacy_spec(json.dumps(broken_input))


if __name__ == "__main__":
    unittest.main()
