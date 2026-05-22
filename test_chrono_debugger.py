import unittest

from chrono_debugger import ChronoDebugger


class TestChronoDebugger(unittest.TestCase):
    def setUp(self):
        self.debugger = ChronoDebugger()

    def test_detects_missing_import(self):
        code = "print('hello')"
        error = "ModuleNotFoundError: No module named 'flask'"
        analysis = self.debugger.analyze_entropy(code, error)
        self.assertEqual(analysis.status, "LOGIC_PATCH_READY")
        self.assertTrue(any(p.description.startswith("Add missing") for p in analysis.patches))

    def test_syntax_error_critical(self):
        analysis = self.debugger.analyze_entropy("def oops(\n", "SyntaxError")
        self.assertEqual(analysis.status, "CRITICAL_ENTROPY")

    def test_format_report_contains_status(self):
        analysis = self.debugger.analyze_runtime_log(
            "ConnectionRefusedError: [Errno 111]"
        )
        report = self.debugger.format_report(analysis)
        self.assertIn("CHRONO STATUS", report)


if __name__ == "__main__":
    unittest.main()
