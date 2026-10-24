from __future__ import annotations

import unittest

from qvet_demo.integration.controller_adapter import ControllerAdapter, SignalCommand
from qvet_demo.integration.ntcip.gateway import (
    ControllerMode,
    Interval,
    NtcipControllerGateway,
    SafetyTiming,
)
from qvet_demo.integration.ntcip.objects import NtcipObject, phase_group_mask
from qvet_demo.integration.ntcip.transport import MemoryNtcipTransport


class NtcipGatewayTests(unittest.TestCase):
    def test_phase_masks_and_standard_oids_are_deterministic(self) -> None:
        self.assertEqual(phase_group_mask((1, 5)), 0b00010001)
        self.assertEqual(
            NtcipObject.PHASE_CONTROL_HOLD.oid_for_group(1),
            "1.3.6.1.4.1.1206.4.2.1.1.5.1.4.1",
        )

    def test_ring_barrier_rejects_conflicting_phase_pair(self) -> None:
        gateway = NtcipControllerGateway(MemoryNtcipTransport(), clock=lambda: 0.0)

        with self.assertRaises(ValueError):
            gateway.request_phase_pair((1, 6), now=8.0)

    def test_gateway_preserves_green_yellow_and_red_clearance(self) -> None:
        transport = MemoryNtcipTransport()
        timing = SafetyTiming(
            minimum_green_seconds=7.0,
            yellow_seconds=3.5,
            all_red_seconds=1.5,
            watchdog_seconds=20.0,
        )
        gateway = NtcipControllerGateway(transport, timing=timing, clock=lambda: 0.0)
        gateway.start((1, 5), now=0.0)

        gateway.heartbeat(now=6.9)
        self.assertFalse(gateway.request_phase_pair((2, 6), now=6.9))
        gateway.heartbeat(now=7.0)
        self.assertTrue(gateway.request_phase_pair((2, 6), now=7.0))
        self.assertEqual(gateway.state.interval, Interval.YELLOW)

        gateway.heartbeat(now=10.5)
        gateway.tick(now=10.5)
        self.assertEqual(gateway.state.interval, Interval.ALL_RED)
        gateway.heartbeat(now=12.0)
        gateway.tick(now=12.0)
        self.assertEqual(gateway.state.interval, Interval.GREEN)
        self.assertEqual(gateway.state.active_phases, (2, 6))

    def test_watchdog_releases_remote_controls_after_500ms(self) -> None:
        transport = MemoryNtcipTransport()
        gateway = NtcipControllerGateway(transport, clock=lambda: 0.0)
        gateway.start((1, 5), now=0.0)
        gateway.heartbeat(now=0.1)

        gateway.tick(now=0.6)

        self.assertEqual(gateway.state.mode, ControllerMode.LOCAL_FALLBACK)
        self.assertTrue(transport.controls_released)

    def test_watchdog_blocks_stale_remote_requests(self) -> None:
        transport = MemoryNtcipTransport()
        gateway = NtcipControllerGateway(transport, clock=lambda: 0.0)
        gateway.start((1, 5), now=0.0)

        self.assertFalse(gateway.request_phase_pair((2, 6), now=7.0))
        self.assertEqual(gateway.state.mode, ControllerMode.LOCAL_FALLBACK)
        self.assertTrue(transport.controls_released)

    def test_pedestrian_clearance_cannot_be_shortened(self) -> None:
        gateway = NtcipControllerGateway(
            MemoryNtcipTransport(),
            timing=SafetyTiming(watchdog_seconds=20.0),
            clock=lambda: 0.0,
        )
        gateway.start((1, 5), now=0.0)
        gateway.preserve_pedestrian_clearance(until=12.0)

        gateway.heartbeat(now=11.99)
        self.assertFalse(gateway.request_phase_pair((2, 6), now=11.99))
        gateway.heartbeat(now=12.0)
        self.assertTrue(gateway.request_phase_pair((2, 6), now=12.0))

    def test_controller_adapter_routes_commands_through_safety_gateway(self) -> None:
        gateway = NtcipControllerGateway(
            MemoryNtcipTransport(),
            timing=SafetyTiming(watchdog_seconds=20.0),
            clock=lambda: 0.0,
        )
        gateway.start((1, 5), now=0.0)
        adapter = ControllerAdapter(gateway)

        gateway.heartbeat(now=7.0)
        accepted = adapter.apply_phase(
            SignalCommand("intersection-1", (2, 6), approach_speed_mps=20.0),
            now=7.0,
        )

        self.assertTrue(accepted)
        self.assertEqual(gateway.state.interval, Interval.YELLOW)


if __name__ == "__main__":
    unittest.main()
