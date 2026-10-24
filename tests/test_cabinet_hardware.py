from __future__ import annotations

import unittest

from qvet_demo.integration.hardware.cabinet_io import (
    CabinetIoAdapter,
    FieldCabinetBackend,
    HardwareConflictError,
    InMemoryCabinetBackend,
    SdlcBiuFrame,
    run_hil_simulation,
)


class CabinetHardwareTests(unittest.TestCase):
    def test_field_backend_routes_validated_writes_to_gpio_and_serial_drivers(
        self,
    ) -> None:
        gpio_writes: list[tuple[int, bool]] = []
        serial_writes: list[bytes] = []
        backend = FieldCabinetBackend(
            contact_writer=lambda channel, closed: gpio_writes.append(
                (channel, closed)
            ),
            sdlc_writer=serial_writes.append,
        )

        CabinetIoAdapter(backend).apply_phase_extension((3, 7), now_ms=0)

        self.assertIn((3, True), gpio_writes)
        self.assertIn((7, True), gpio_writes)
        self.assertEqual(backend.closed_gpio_channels, (3, 7))
        self.assertEqual(SdlcBiuFrame.decode(serial_writes[-1]).detector_call_mask, 68)

    def test_phase_extension_maps_to_gpio_and_valid_sdlc_frame(self) -> None:
        backend = InMemoryCabinetBackend()
        adapter = CabinetIoAdapter(backend)

        receipt = adapter.apply_phase_extension((2, 6), now_ms=10)

        self.assertEqual(receipt.active_phases, (2, 6))
        self.assertEqual(backend.closed_gpio_channels, (2, 6))
        decoded = SdlcBiuFrame.decode(backend.sdlc_frames[-1])
        self.assertEqual(decoded.detector_call_mask, 0b00100010)
        self.assertEqual(decoded.biu_address, 1)

    def test_mmu_interlock_blocks_conflicting_green_outputs_before_write(self) -> None:
        backend = InMemoryCabinetBackend()
        adapter = CabinetIoAdapter(backend)
        adapter.apply_phase_extension((2, 6), now_ms=0)

        with self.assertRaises(HardwareConflictError):
            adapter.apply_phase_extension((1, 6), now_ms=100)

        self.assertEqual(backend.closed_gpio_channels, (2, 6))
        self.assertEqual(adapter.interlock_preventions, 1)
        self.assertEqual(adapter.mmu_conflict_trips, 0)

    def test_watchdog_releases_every_output_at_500_milliseconds(self) -> None:
        backend = InMemoryCabinetBackend()
        adapter = CabinetIoAdapter(backend)
        adapter.heartbeat(now_ms=0)
        adapter.apply_phase_extension((1, 5), now_ms=0)

        event = adapter.tick(now_ms=500)

        self.assertIsNotNone(event)
        self.assertEqual(event.recovery_latency_ms if event else None, 500)
        self.assertEqual(backend.closed_gpio_channels, ())
        self.assertTrue(adapter.local_fallback_active)

    def test_first_remote_output_starts_watchdog_without_explicit_heartbeat(self) -> None:
        backend = InMemoryCabinetBackend()
        adapter = CabinetIoAdapter(backend)
        adapter.apply_phase_extension((1, 5), now_ms=10)

        event = adapter.tick(now_ms=510)

        self.assertIsNotNone(event)
        self.assertEqual(backend.closed_gpio_channels, ())
        self.assertTrue(adapter.local_fallback_active)

    def test_accelerated_hil_run_recovers_every_injected_watchdog_fault(self) -> None:
        report = run_hil_simulation(hours=72, seed=42, fail_safe_check=True)

        self.assertEqual(report.simulated_hours, 72)
        self.assertEqual(report.mmu_conflict_trips, 0)
        self.assertGreater(report.watchdog_faults_injected, 0)
        self.assertEqual(report.watchdog_faults_injected, report.watchdog_recoveries)
        self.assertLessEqual(report.maximum_watchdog_recovery_ms, 500)


if __name__ == "__main__":
    unittest.main()
