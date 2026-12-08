import importlib.util
import unittest

if any(
    importlib.util.find_spec(name) is None
    for name in ("numpy", "scipy", "lz4", "psutil", "kiss_icp")
):
    raise unittest.SkipTest(
        "field refresh evaluation requires the research environment"
    )

from scripts.field_refresh import Packet, select


class FieldRefreshTests(unittest.TestCase):
    def test_matched_budget_counts_shared_envelope_and_keeps_complete_packets(
        self,
    ) -> None:
        packets = tuple(Packet(i, float(i * 10), 8, 7000) for i in range(8))
        uniform = select(packets, 31, 7, strategy="uniform")
        demand = select(packets, 31, 7, strategy="demand")
        self.assertEqual(len(uniform), 3)
        self.assertEqual(len(demand), 3)
        self.assertTrue(all(item in packets for item in (*uniform, *demand)))
        self.assertEqual(select(packets, 14, 7, strategy="demand"), ())

    def test_demand_covers_each_cell_before_buying_redundant_observations(self) -> None:
        packets = (
            Packet(0, 1.0, 10, 9500),
            Packet(1, 3.0, 10, 8500),
            Packet(2, 14.0, 10, 6000),
        )
        chosen = select(packets, 20, 0, strategy="demand")
        self.assertEqual(tuple(item.index for item in chosen), (0, 2))
