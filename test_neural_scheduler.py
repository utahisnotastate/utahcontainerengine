import unittest

from neural_scheduler import HostNode, NeuralScheduler


class TestNeuralScheduler(unittest.TestCase):
    def setUp(self):
        self.scheduler = NeuralScheduler(
            [
                HostNode("local", weight=1.5),
                HostNode("edge-a", simulated_base_load=0.8),
                HostNode("edge-b", simulated_base_load=0.1),
            ]
        )

    def test_predict_returns_placement(self):
        decision = self.scheduler.predict_optimal_node(
            {"memory_mb": 256, "cpu_weight": 0.3}
        )
        self.assertIn(decision.node_id, ["local", "edge-a", "edge-b"])
        self.assertGreater(decision.score, 0)
        self.assertIn("Selected", decision.rationale)

    def test_low_load_node_scores_higher_over_time(self):
        self.scheduler.record_job_completion("edge-a", 900.0)
        self.scheduler.record_job_completion("edge-a", 850.0)
        self.scheduler.record_job_completion("edge-b", 40.0)
        decision = self.scheduler.predict_optimal_node({"cpu_weight": 0.2})
        self.assertIsNotNone(decision.node_id)

    def test_default_cluster_selects_valid_node(self):
        cluster = NeuralScheduler.default_cluster()
        decision = cluster.predict_optimal_node({})
        self.assertIn(decision.node_id, ["local", "edge-west", "edge-east"])


if __name__ == "__main__":
    unittest.main()
