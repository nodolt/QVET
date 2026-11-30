import unittest

from qvet_autonomy.collection.imu_health import ImuVector, assess


class ImuHealthTests(unittest.TestCase):
    def test_missing_samples_clock_regression_and_freeze_override_model(self) -> None:
        times = [10_000_000 + i * 5_000_000 for i in range(128)]
        sample: ImuVector = (1, 2, 3, 4, 5, 6)
        frozen = [sample] * 128
        varying: list[ImuVector] = [(i, i, i, i, i, i) for i in range(128)]
        self.assertEqual(
            assess(times, frozen, infer=lambda _: 0.0, model_id="test").advice, "HOLD"
        )
        self.assertEqual(assess(times[:-1], varying).advice, "HOLD")
        self.assertEqual(assess(list(reversed(times)), varying).advice, "HOLD")

    def test_invalid_prediction_falls_back_without_disabling_advisory_policy(
        self,
    ) -> None:
        times = [10_000_000 + i * 5_000_000 for i in range(128)]
        samples: list[ImuVector] = [(i, i, i, i, i, i) for i in range(128)]

        def failed(_: tuple[float, ...]) -> float:
            raise RuntimeError("runtime unavailable")

        normal = assess(times, samples)
        self.assertEqual(normal.advice, "OK")
        self.assertEqual(
            assess(times, samples, model_id="expected-graph").advice, "MONITOR"
        )
        failed_result = assess(times, samples, infer=failed, model_id="test")
        self.assertEqual(
            (failed_result.advice, failed_result.score, failed_result.model),
            ("MONITOR", None, None),
        )
        alert = assess(times, samples, infer=lambda _: 0.7, model_id="hash-1")
        self.assertEqual(
            (alert.advice, alert.score, alert.model), ("MONITOR", 0.7, "hash-1")
        )
