import unittest

from utah_studio import UtahStudioEngine


class TestUtahStudioEngine(unittest.TestCase):
    def setUp(self):
        self.engine = UtahStudioEngine()

    def test_web_intent_defaults(self):
        profile = self.engine.process_vibe_intent("Run a web site for my app")
        self.assertEqual(profile["image"], "nginx:alpine")
        self.assertIn("8080:80", profile["ports"])

    def test_database_intent(self):
        profile = self.engine.process_vibe_intent("Start a postgres database")
        self.assertEqual(profile["image"], "postgres:15-alpine")
        self.assertIn("5432:5432", profile["ports"])

    def test_custom_port_from_intent(self):
        profile = self.engine.process_vibe_intent(
            "Web server listening on port 9090 with storage in ./site_data"
        )
        self.assertIn("9090:80", profile["ports"])
        self.assertTrue(any("./site_data" in v for v in profile["volumes"]))

    def test_explicit_port_mapping(self):
        profile = self.engine.process_vibe_intent("Expose 3000:3000 for my API")
        self.assertIn("3000:3000", profile["ports"])

    def test_register_and_lookup_project(self):
        config = {"image": "nginx:alpine", "ports": ["8080:80"]}
        self.engine.register_project("demo", config)
        self.assertEqual(self.engine.active_projects["demo"], config)


if __name__ == "__main__":
    unittest.main()
