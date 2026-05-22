import unittest

from peer_mesh import MeshNode, MeshPeer, build_default_mesh


class TestPeerMesh(unittest.TestCase):
    def test_put_and_get_state(self):
        mesh = MeshNode("local-a")
        mesh.put_state("web", {"status": "RUNNING", "profile_name": "web"})
        record = mesh.get_state("web")
        self.assertIsNotNone(record)
        self.assertEqual(record.payload["status"], "RUNNING")

    def test_gossip_to_local_peer(self):
        mesh = MeshNode("origin")
        mesh.peers = {}
        mesh.register_peer(MeshPeer("replica", "local://replica", "us-west"))
        delivered = mesh.broadcast_state(
            {"profile_name": "api", "checkpoint": "latest", "mode": "metadata"}
        )
        self.assertGreaterEqual(delivered, 1)
        replica = MeshNode.get_node("replica")
        record = replica.get_state("api")
        self.assertIsNotNone(record)

    def test_default_mesh_has_peers(self):
        mesh = build_default_mesh("local")
        self.assertGreaterEqual(len(mesh.discover_peers()), 2)


if __name__ == "__main__":
    unittest.main()
