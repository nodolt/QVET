from __future__ import annotations

import asyncio
import json
import unittest

from qvet_demo.network.coordination import CoordinationMode, PeerStateTable
from qvet_demo.network.gossip import UdpGossipNode
from qvet_demo.network.messages import CorridorSyncMessage, PlatoonArrival


class CorridorNetworkTests(unittest.TestCase):
    def test_message_round_trip_is_canonical_and_validated(self) -> None:
        message = CorridorSyncMessage(
            node_id="node-a",
            timestamp_us=1_000_000,
            sequence=4,
            active_phases=(2, 6),
            time_in_phase_ms=7_500,
            outgoing_platoons=(PlatoonArrival("east_out", 12, 1_140_000, 13.5),),
            backpressure_queues={"east_out": 0.65},
            emergency_preemption=False,
        )

        payload = message.to_bytes()
        restored = CorridorSyncMessage.from_bytes(payload)

        self.assertEqual(restored, message)
        self.assertEqual(payload, restored.to_bytes())

    def test_wire_parser_rejects_type_confused_fields(self) -> None:
        message = CorridorSyncMessage(
            "node-a", 1_000_000, 4, (2, 6), 7_500,
            (PlatoonArrival("east_out", 12, 1_140_000, 13.5),),
            {"east_out": 0.65}, False,
        )
        baseline = json.loads(message.to_bytes())
        malformed = (
            {**baseline, "timestampUs": True},
            {**baseline, "activePhases": [True, 6]},
            {**baseline, "emergencyPreemption": "false"},
            {**baseline, "backpressureQueues": {"east_out": True}},
        )

        for payload in malformed:
            with self.subTest(payload=payload):
                with self.assertRaises((TypeError, ValueError)):
                    CorridorSyncMessage.from_bytes(
                        json.dumps(payload, separators=(",", ":")).encode("utf-8")
                    )

    def test_stale_or_jittery_peers_trigger_local_fallback(self) -> None:
        table = PeerStateTable(maximum_age_ms=500.0, maximum_jitter_ms=200.0)
        message = CorridorSyncMessage(
            node_id="node-a",
            timestamp_us=1_000_000,
            sequence=1,
            active_phases=(1, 5),
            time_in_phase_ms=2_000,
            outgoing_platoons=(),
            backpressure_queues={},
            emergency_preemption=False,
        )
        table.ingest(message, received_at_us=1_020_000)
        self.assertEqual(
            table.coordination_mode(now_us=1_100_000), CoordinationMode.COORDINATED
        )
        self.assertEqual(
            table.coordination_mode(now_us=1_700_001),
            CoordinationMode.LOCAL_MAX_PRESSURE,
        )

    def test_excessive_jitter_triggers_local_fallback(self) -> None:
        table = PeerStateTable(maximum_age_ms=2_000.0, maximum_jitter_ms=200.0)
        first = CorridorSyncMessage("node-a", 1_000_000, 1, (1, 5), 100, (), {}, False)
        second = CorridorSyncMessage("node-a", 2_000_000, 2, (1, 5), 200, (), {}, False)
        table.ingest(first, received_at_us=1_020_000)
        table.ingest(second, received_at_us=3_120_000)

        self.assertEqual(
            table.coordination_mode(now_us=3_120_000),
            CoordinationMode.LOCAL_MAX_PRESSURE,
        )


class UdpGossipTests(unittest.IsolatedAsyncioTestCase):
    async def test_nodes_exchange_validated_messages_over_local_udp(self) -> None:
        received: list[CorridorSyncMessage] = []
        event = asyncio.Event()

        def receive(message: CorridorSyncMessage, _address: tuple[str, int]) -> None:
            received.append(message)
            event.set()

        receiver = UdpGossipNode(peers=(), receiver=receive)
        receiver_address = await receiver.start(host="127.0.0.1")
        sender = UdpGossipNode(
            peers=(receiver_address,), receiver=lambda _message, _address: None
        )
        await sender.start(host="127.0.0.1")
        message = CorridorSyncMessage(
            "node-b", 4_000_000, 8, (2, 6), 300, (), {"east": 0.2}, False
        )

        try:
            sender.publish(message)
            await asyncio.wait_for(event.wait(), timeout=1.0)
        finally:
            sender.close()
            receiver.close()

        self.assertEqual(received, [message])


if __name__ == "__main__":
    unittest.main()
