from __future__ import annotations

import asyncio
import unittest

from qvet_demo.network.mesh.gossip_mesh import (
    GossipMeshSimulator,
    MeshNodeState,
    NodeSigner,
)
from qvet_demo.network.mesh.topology import CityGraph


class CityMeshNetworkTests(unittest.TestCase):
    def test_grid_topology_contains_bidirectional_city_segments(self) -> None:
        graph = CityGraph.grid(16, spacing_m=120.0, lane_capacity=36)

        self.assertEqual(len(graph.nodes), 16)
        self.assertEqual(len(graph.segments), 48)
        self.assertEqual(graph.neighbors("NODE-01"), ("NODE-02", "NODE-05"))
        segment = graph.segment("NODE-01", "NODE-02")
        self.assertEqual(segment.lane_capacity, 36)
        self.assertAlmostEqual(segment.travel_time_seconds, 8.64)

    def test_irregular_topology_rejects_unknown_segment_endpoints(self) -> None:
        with self.assertRaisesRegex(ValueError, "unknown node"):
            CityGraph.irregular(
                nodes=(("A", 0.0, 0.0),),
                roads=(("A", "B", 100.0, 2, 30),),
            )

    def test_signed_gossip_survives_drops_and_excludes_disconnected_nodes(self) -> None:
        graph = CityGraph.grid(16)
        signers = {
            node_id: NodeSigner.from_seed(f"qvet:{node_id}".encode())
            for node_id in graph.nodes
        }
        mesh = GossipMeshSimulator(
            graph,
            signers=signers,
            seed=77,
            packet_drop_rate=0.25,
        )
        states = {
            node_id: MeshNodeState(
                queue_pressure=(index % 5) / 5.0,
                platoon_velocity_mps=10.0 + (index % 3),
                active_phase=2,
            )
            for index, node_id in enumerate(graph.nodes)
        }
        mesh.disconnect("NODE-16")

        result = asyncio.run(mesh.exchange(states, timestamp_us=1_000_000))

        self.assertGreater(result.delivered_packets, 0)
        self.assertGreater(result.dropped_packets, 0)
        self.assertNotIn("NODE-16", result.received_by_node)
        self.assertTrue(all(packet.verify(signers) for packet in result.packets))
        self.assertTrue(
            all(5.0 <= packet.latency_ms <= 50.0 for packet in result.packets)
        )

    def test_dynamic_corridor_discovery_groups_correlated_neighbors(self) -> None:
        graph = CityGraph.grid(16)
        signers = {
            node_id: NodeSigner.from_seed(node_id.encode("utf-8"))
            for node_id in graph.nodes
        }
        mesh = GossipMeshSimulator(graph, signers=signers, seed=9)
        states = {
            node_id: MeshNodeState(
                queue_pressure=0.6 + ((index % 4) * 0.02),
                platoon_velocity_mps=12.0 + ((index % 4) * 0.2),
                active_phase=2,
            )
            for index, node_id in enumerate(graph.nodes)
        }

        corridors = mesh.discover_corridors(states, minimum_nodes=4)

        self.assertTrue(corridors)
        self.assertEqual(set().union(*map(set, corridors)), set(graph.nodes))


if __name__ == "__main__":
    unittest.main()
