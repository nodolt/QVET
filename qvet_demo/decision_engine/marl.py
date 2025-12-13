"""Deterministic decentralized learning primitives for corridor agents."""

from __future__ import annotations

from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass
from math import exp
from random import Random
from statistics import fmean
from typing import Protocol


@dataclass(frozen=True, slots=True)
class CorridorObservation:
    local_lane_queues: tuple[float, ...]
    upstream_arrivals: tuple[float, ...]
    phase_elapsed_seconds: float
    neighbor_phase_indices: tuple[int, ...]
    neighbor_message_ages_ms: tuple[float, ...]

    def feature_vector(self) -> tuple[float, ...]:
        return (
            *self.local_lane_queues,
            *self.upstream_arrivals,
            self.phase_elapsed_seconds / 120.0,
            *(float(value) / 8.0 for value in self.neighbor_phase_indices),
            *(min(value, 1_000.0) / 1_000.0 for value in self.neighbor_message_ages_ms),
        )

    def discrete_key(self, bins: int = 10) -> tuple[int, ...]:
        return tuple(round(value * bins) for value in self.feature_vector())


@dataclass(frozen=True, slots=True)
class RewardWeights:
    delay: float = 1.0
    fairness: float = 0.35
    emissions: float = 0.2
    coherence: float = 0.5


_DEFAULT_REWARD_WEIGHTS = RewardWeights()


def compute_multi_objective_reward(
    *,
    queue_delay: float,
    wait_variance: float,
    emission_proxy: float,
    green_wave_coherence: float,
    weights: RewardWeights = _DEFAULT_REWARD_WEIGHTS,
) -> float:
    return (
        -(weights.delay * queue_delay)
        - (weights.fairness * wait_variance)
        - (weights.emissions * emission_proxy)
        + (weights.coherence * green_wave_coherence)
    )


@dataclass(frozen=True, slots=True)
class Experience:
    observation: CorridorObservation
    action: int
    reward: float
    next_observation: CorridorObservation
    terminal: bool


class ExperienceReplayBuffer:
    def __init__(self, *, capacity: int, seed: int) -> None:
        if capacity <= 0:
            raise ValueError("capacity must be positive")
        self._items: deque[Experience] = deque(maxlen=capacity)
        self._random = Random(seed)

    def __len__(self) -> int:
        return len(self._items)

    def add(self, experience: Experience) -> None:
        self._items.append(experience)

    def sample(self, batch_size: int) -> tuple[Experience, ...]:
        if batch_size <= 0 or batch_size > len(self._items):
            raise ValueError("batch_size must be within the stored experience count")
        return tuple(self._random.sample(tuple(self._items), batch_size))


class DecentralizedPolicy(Protocol):
    def select_action(
        self, observation: CorridorObservation, *, explore: bool = False
    ) -> int: ...


class DecentralizedQLearner:
    def __init__(
        self,
        *,
        actions: tuple[int, ...],
        seed: int,
        learning_rate: float = 0.2,
        discount: float = 0.95,
        epsilon: float = 0.05,
    ) -> None:
        if not actions:
            raise ValueError("actions must not be empty")
        self._actions = tuple(sorted(set(actions)))
        self._learning_rate = learning_rate
        self._discount = discount
        self._epsilon = epsilon
        self._random = Random(seed)
        self._q_values: dict[tuple[tuple[int, ...], int], float] = {}

    def _value(self, state: tuple[int, ...], action: int) -> float:
        return self._q_values.get((state, action), 0.0)

    def select_action(
        self, observation: CorridorObservation, *, explore: bool = False
    ) -> int:
        if explore and self._random.random() < self._epsilon:
            return self._random.choice(self._actions)
        state = observation.discrete_key()
        return max(
            self._actions, key=lambda action: (self._value(state, action), -action)
        )

    def update(self, experience: Experience) -> float:
        if experience.action not in self._actions:
            raise ValueError("experience action is outside the action space")
        state = experience.observation.discrete_key()
        next_state = experience.next_observation.discrete_key()
        current = self._value(state, experience.action)
        future = (
            0.0
            if experience.terminal
            else max(self._value(next_state, action) for action in self._actions)
        )
        target = experience.reward + self._discount * future
        updated = current + self._learning_rate * (target - current)
        self._q_values[(state, experience.action)] = updated
        return updated


class IndependentPpoPolicy:
    """Small linear actor-critic implementing clipped independent PPO updates."""

    def __init__(self, *, action_count: int, feature_count: int, seed: int) -> None:
        if action_count <= 0 or feature_count <= 0:
            raise ValueError("action_count and feature_count must be positive")
        random = Random(seed)
        self._actor = [
            [random.uniform(-0.05, 0.05) for _ in range(feature_count)]
            for _ in range(action_count)
        ]
        self._critic = [0.0 for _ in range(feature_count)]

    def action_probabilities(
        self, observation: CorridorObservation
    ) -> tuple[float, ...]:
        features = observation.feature_vector()
        if len(features) != len(self._critic):
            raise ValueError("observation feature count does not match the policy")
        logits = [
            sum(weight * feature for weight, feature in zip(row, features))
            for row in self._actor
        ]
        maximum = max(logits)
        exponentials = [exp(logit - maximum) for logit in logits]
        total = sum(exponentials)
        return tuple(value / total for value in exponentials)

    def select_action(
        self, observation: CorridorObservation, *, explore: bool = False
    ) -> int:
        probabilities = self.action_probabilities(observation)
        return max(
            range(len(probabilities)),
            key=lambda action: (probabilities[action], -action),
        )

    def clipped_update(
        self,
        experience: Experience,
        *,
        old_probability: float,
        clip_ratio: float = 0.2,
        learning_rate: float = 0.01,
    ) -> float:
        probabilities = self.action_probabilities(experience.observation)
        if old_probability <= 0.0:
            raise ValueError("old_probability must be positive")
        features = experience.observation.feature_vector()
        value = sum(weight * feature for weight, feature in zip(self._critic, features))
        advantage = experience.reward - value
        ratio = probabilities[experience.action] / old_probability
        clipped_ratio = min(max(ratio, 1.0 - clip_ratio), 1.0 + clip_ratio)
        scale = learning_rate * min(ratio * advantage, clipped_ratio * advantage)
        for index, feature in enumerate(features):
            self._actor[experience.action][index] += scale * feature
            self._critic[index] += learning_rate * advantage * feature
        return advantage


@dataclass(frozen=True, slots=True)
class EvaluationReport:
    steps: int
    total_reward: float
    mean_reward: float
    actions: tuple[int, ...]


def evaluate_policy(
    policy: DecentralizedPolicy,
    experiences: Sequence[Experience],
) -> EvaluationReport:
    actions = tuple(
        policy.select_action(item.observation, explore=False) for item in experiences
    )
    rewards = tuple(item.reward for item in experiences)
    return EvaluationReport(
        steps=len(experiences),
        total_reward=sum(rewards),
        mean_reward=fmean(rewards) if rewards else 0.0,
        actions=actions,
    )
