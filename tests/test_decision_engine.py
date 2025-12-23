from __future__ import annotations

import unittest

from qvet_demo.decision_engine.coordinated_max_pressure import (
    CoordinatedMaxPressureController,
    LaneState,
    Movement,
    PhasePlan,
)
from qvet_demo.decision_engine.green_wave import GreenWaveCoordinator, PlatoonPrediction
from qvet_demo.decision_engine.marl import (
    CorridorObservation,
    DecentralizedQLearner,
    Experience,
    ExperienceReplayBuffer,
    IndependentPpoPolicy,
    RewardWeights,
    compute_multi_objective_reward,
    evaluate_policy,
)
from qvet_demo.decision_engine.sumo_adapter import select_sumo_coordinated_phase


class _FakeLaneApi:
    def __init__(self) -> None:
        self.queues = {
            "north_in": 10.0,
            "south_out": 2.0,
            "east_in": 14.0,
            "west_out": 13.0,
        }
        self.lengths = {lane: 75.0 for lane in self.queues}

    def getLastStepHaltingNumber(self, lane_id: str) -> float:
        return self.queues[lane_id]

    def getLength(self, lane_id: str) -> float:
        return self.lengths[lane_id]


class _FakeTrafficLightApi:
    def getControlledLinks(self, _signal_id: str) -> list[list[tuple[str, str, str]]]:
        return [[("north_in", "south_out", "")], [("east_in", "west_out", "")]]


class _FakePhase:
    def __init__(self, state: str) -> None:
        self.state = state


class _FakeSumo:
    def __init__(self) -> None:
        self.lane = _FakeLaneApi()
        self.trafficlight = _FakeTrafficLightApi()


class _FakeSignal:
    def __init__(self) -> None:
        self.id = "intersection-1"
        self.green_phases = [_FakePhase("Gr"), _FakePhase("rG")]
        self.sumo = _FakeSumo()


class CoordinatedMaxPressureTests(unittest.TestCase):
    def setUp(self) -> None:
        self.lanes = {
            "north_in": LaneState(
                "north_in", queue=12.0, capacity=30.0, priority_weight=2.0
            ),
            "south_out": LaneState("south_out", queue=4.0, capacity=30.0),
            "east_in": LaneState("east_in", queue=18.0, capacity=30.0),
            "west_out": LaneState("west_out", queue=27.0, capacity=30.0),
        }
        self.phases = (
            PhasePlan(0, (Movement("north_in", "south_out", turning_ratio=0.6),)),
            PhasePlan(1, (Movement("east_in", "west_out", turning_ratio=1.0),)),
        )

    def test_pressure_uses_priority_and_turning_ratio(self) -> None:
        controller = CoordinatedMaxPressureController(spillback_penalty=100.0)

        score = controller.score_phase(self.phases[0], self.lanes)

        self.assertAlmostEqual(score.raw_pressure, 21.6)
        self.assertEqual(score.spillback_penalty, 0.0)

    def test_downstream_storage_penalty_avoids_spillback(self) -> None:
        controller = CoordinatedMaxPressureController(
            spillback_threshold=0.85,
            spillback_penalty=120.0,
        )

        decision = controller.select_phase(
            phases=self.phases,
            lanes=self.lanes,
            current_phase=1,
            allowed_transitions={1: {0, 1}},
        )

        self.assertEqual(decision.selected_phase, 0)
        congested = next(score for score in decision.scores if score.phase_index == 1)
        self.assertGreater(congested.spillback_penalty, 0.0)
        self.assertLess(congested.adjusted_pressure, 0.0)

    def test_clearance_matrix_prevents_unsafe_phase_selection(self) -> None:
        controller = CoordinatedMaxPressureController()

        decision = controller.select_phase(
            phases=self.phases,
            lanes=self.lanes,
            current_phase=1,
            allowed_transitions={1: {1}},
        )

        self.assertEqual(decision.selected_phase, 1)
        self.assertEqual(decision.reason, "safety-constrained maximum pressure")

    def test_sumo_adapter_uses_receiver_capacity_not_only_incoming_queue(self) -> None:
        decision = select_sumo_coordinated_phase(_FakeSignal(), current_phase=1)

        self.assertIsNotNone(decision)
        assert decision is not None
        self.assertEqual(decision.selected_phase, 0)
        self.assertGreater(decision.scores[1].spillback_penalty, 0.0)


class CorridorCoordinationTests(unittest.TestCase):
    def test_green_wave_offset_follows_measured_platoon_speed(self) -> None:
        coordinator = GreenWaveCoordinator(cycle_seconds=90.0, minimum_speed_mps=2.0)
        prediction = PlatoonPrediction(
            source_node_id="node-a",
            destination_node_id="node-b",
            release_time_seconds=12.0,
            distance_meters=450.0,
            mean_speed_mps=15.0,
            platoon_size=18,
        )

        window = coordinator.progression_window(prediction, window_seconds=8.0)

        self.assertAlmostEqual(window.target_offset_seconds, 42.0)
        self.assertAlmostEqual(window.start_seconds, 38.0)
        self.assertAlmostEqual(window.end_seconds, 46.0)

    def test_reward_balances_delay_fairness_emissions_and_coherence(self) -> None:
        reward = compute_multi_objective_reward(
            queue_delay=10.0,
            wait_variance=4.0,
            emission_proxy=2.0,
            green_wave_coherence=0.75,
            weights=RewardWeights(
                delay=1.0, fairness=0.5, emissions=0.25, coherence=2.0
            ),
        )

        self.assertAlmostEqual(reward, -11.0)

    def test_replay_and_q_learning_are_seeded_and_evaluable(self) -> None:
        observation = CorridorObservation(
            local_lane_queues=(0.4, 0.8),
            upstream_arrivals=(0.2, 0.6),
            phase_elapsed_seconds=12.0,
            neighbor_phase_indices=(1,),
            neighbor_message_ages_ms=(40.0,),
        )
        experience = Experience(observation, 1, 2.0, observation, False)
        replay_a = ExperienceReplayBuffer(capacity=8, seed=7)
        replay_b = ExperienceReplayBuffer(capacity=8, seed=7)
        for action in range(3):
            sample = Experience(observation, action, float(action), observation, False)
            replay_a.add(sample)
            replay_b.add(sample)

        self.assertEqual(replay_a.sample(2), replay_b.sample(2))

        learner = DecentralizedQLearner(actions=(0, 1), seed=9, epsilon=0.0)
        learner.update(experience)
        learner.update(experience)
        report = evaluate_policy(learner, (experience, experience))

        self.assertEqual(learner.select_action(observation, explore=False), 1)
        self.assertEqual(report.steps, 2)
        self.assertAlmostEqual(report.mean_reward, 2.0)

    def test_independent_ppo_policy_is_seeded_and_updates_locally(self) -> None:
        observation = CorridorObservation((0.2, 0.8), (0.5,), 10.0, (2,), (30.0,))
        policy_a = IndependentPpoPolicy(action_count=2, feature_count=6, seed=11)
        policy_b = IndependentPpoPolicy(action_count=2, feature_count=6, seed=11)
        before = policy_a.action_probabilities(observation)
        experience = Experience(observation, 1, 1.5, observation, False)

        advantage = policy_a.clipped_update(experience, old_probability=before[1])

        self.assertEqual(before, policy_b.action_probabilities(observation))
        self.assertGreater(advantage, 0.0)
        self.assertNotEqual(before, policy_a.action_probabilities(observation))


if __name__ == "__main__":
    unittest.main()
