"""Deterministic Proof of Traffic reward, slash, and municipal burn model."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal, localcontext
from random import Random


@dataclass(frozen=True, slots=True)
class TokenomicsPolicy:
    daily_emission_atomic: int = 64_000_000_000
    token_decimals: int = 6
    uptime_weight: Decimal = Decimal("0.45")
    traffic_weight: Decimal = Decimal("0.35")
    progression_weight: Decimal = Decimal("0.20")
    slash_rate: Decimal = Decimal("0.20")

    def __post_init__(self) -> None:
        if self.daily_emission_atomic < 0:
            raise ValueError("daily emission must be non-negative")
        if not 0 <= self.token_decimals <= 18:
            raise ValueError("token decimals must be within [0, 18]")
        if self.uptime_weight + self.traffic_weight + self.progression_weight != 1:
            raise ValueError("Proof of Traffic weights must sum to one")
        if not Decimal("0") <= self.slash_rate <= Decimal("1"):
            raise ValueError("slash rate must be within [0, 1]")


@dataclass(frozen=True, slots=True)
class NodeTrafficProof:
    node_id: str
    committed_epochs: int
    expected_epochs: int
    watchdog_trips: int
    reported_vehicle_count: int
    adjacent_verified_vehicle_count: int
    progression_efficiency: float
    spillback_events: int
    collateral_atomic: int
    state_discrepancies: int = 0
    invalid_transition_claims: int = 0

    def __post_init__(self) -> None:
        if not self.node_id:
            raise ValueError("node_id must not be empty")
        if self.expected_epochs <= 0:
            raise ValueError("expected epochs must be positive")
        if not 0 <= self.committed_epochs <= self.expected_epochs:
            raise ValueError("committed epochs must be within expected epochs")
        integer_metrics = (
            self.watchdog_trips,
            self.reported_vehicle_count,
            self.adjacent_verified_vehicle_count,
            self.spillback_events,
            self.collateral_atomic,
            self.state_discrepancies,
            self.invalid_transition_claims,
        )
        if any(value < 0 for value in integer_metrics):
            raise ValueError("Proof of Traffic metrics must be non-negative")
        if not 0.0 <= self.progression_efficiency <= 1.0:
            raise ValueError("progression efficiency must be within [0, 1]")


@dataclass(frozen=True, slots=True)
class NodeSettlement:
    node_id: str
    uptime_score: Decimal
    verified_vehicle_count: int
    progression_score: Decimal
    proof_score: Decimal
    reward_share: Decimal
    reward_atomic: int
    slashed_atomic: int
    collateral_after_atomic: int
    challenge_status: str


@dataclass(frozen=True, slots=True)
class DailySettlement:
    nodes: tuple[NodeSettlement, ...]
    emission_atomic: int
    distributed_atomic: int
    unallocated_atomic: int


@dataclass(frozen=True, slots=True)
class MunicipalBurn:
    license_fee: Decimal
    token_price: Decimal
    payment_asset: str

    def __post_init__(self) -> None:
        if self.license_fee < 0 or self.token_price <= 0:
            raise ValueError("license fee must be non-negative and token price positive")
        if self.payment_asset not in {"USD", "USDC", "USDT"}:
            raise ValueError("payment asset must be USD, USDC, or USDT")


@dataclass(frozen=True, slots=True)
class MunicipalBurnResult:
    license_fee: Decimal
    token_price: Decimal
    payment_asset: str
    tokens_burned_atomic: int


class ProofOfTrafficEngine:
    """Settle verified infrastructure work with exact atomic-unit accounting."""

    def __init__(self, policy: TokenomicsPolicy = TokenomicsPolicy()) -> None:
        self.policy = policy

    def settle_day(self, proofs: tuple[NodeTrafficProof, ...]) -> DailySettlement:
        if not proofs:
            raise ValueError("daily settlement requires at least one node proof")
        if len({proof.node_id for proof in proofs}) != len(proofs):
            raise ValueError("node proofs must have unique identities")
        verified_counts = tuple(
            min(proof.reported_vehicle_count, proof.adjacent_verified_vehicle_count)
            for proof in proofs
        )
        maximum_volume = max(verified_counts, default=0)
        rows: list[
            tuple[NodeTrafficProof, Decimal, int, Decimal, Decimal, int, str]
        ] = []
        for proof, verified_count in zip(proofs, verified_counts, strict=True):
            uptime = Decimal(proof.committed_epochs) / Decimal(proof.expected_epochs)
            watchdog_factor = max(
                Decimal("0"),
                Decimal("1")
                - (Decimal(proof.watchdog_trips) / Decimal(proof.expected_epochs)),
            )
            uptime *= watchdog_factor
            traffic = (
                Decimal(verified_count) / Decimal(maximum_volume)
                if maximum_volume > 0
                else Decimal("0")
            )
            progression = Decimal(str(proof.progression_efficiency)) / (
                Decimal("1") + Decimal(proof.spillback_events) * Decimal("0.05")
            )
            challenged = (
                proof.state_discrepancies > 0 or proof.invalid_transition_claims > 0
            )
            slash = (
                int(
                    (Decimal(proof.collateral_atomic) * self.policy.slash_rate).to_integral_value(
                        rounding=ROUND_DOWN
                    )
                )
                if challenged
                else 0
            )
            score = (
                Decimal("0")
                if challenged
                else self.policy.uptime_weight * uptime
                + self.policy.traffic_weight * traffic
                + self.policy.progression_weight * progression
            )
            rows.append(
                (
                    proof,
                    uptime,
                    verified_count,
                    progression,
                    score,
                    slash,
                    "slashed" if challenged else "clear",
                )
            )

        total_score = sum((row[4] for row in rows), Decimal("0"))
        allocations = self._allocate_rewards(rows, total_score)
        shares: dict[str, Decimal] = {}
        eligible = [row for row in rows if row[4] > 0]
        running_share = Decimal("0")
        for row in eligible[:-1]:
            share = row[4] / total_score
            shares[row[0].node_id] = share
            running_share += share
        if eligible:
            shares[eligible[-1][0].node_id] = Decimal("1") - running_share
        settlements = tuple(
            NodeSettlement(
                node_id=row[0].node_id,
                uptime_score=row[1],
                verified_vehicle_count=row[2],
                progression_score=row[3],
                proof_score=row[4],
                reward_share=shares.get(row[0].node_id, Decimal("0")),
                reward_atomic=allocations.get(row[0].node_id, 0),
                slashed_atomic=row[5],
                collateral_after_atomic=row[0].collateral_atomic - row[5],
                challenge_status=row[6],
            )
            for row in rows
        )
        distributed = sum(item.reward_atomic for item in settlements)
        return DailySettlement(
            nodes=settlements,
            emission_atomic=self.policy.daily_emission_atomic,
            distributed_atomic=distributed,
            unallocated_atomic=self.policy.daily_emission_atomic - distributed,
        )

    def _allocate_rewards(
        self,
        rows: list[tuple[NodeTrafficProof, Decimal, int, Decimal, Decimal, int, str]],
        total_score: Decimal,
    ) -> dict[str, int]:
        if total_score <= 0 or self.policy.daily_emission_atomic == 0:
            return {}
        with localcontext() as context:
            context.prec = 50
            exact = {
                row[0].node_id: Decimal(self.policy.daily_emission_atomic)
                * row[4]
                / total_score
                for row in rows
                if row[4] > 0
            }
        allocations = {
            node_id: int(value.to_integral_value(rounding=ROUND_DOWN))
            for node_id, value in exact.items()
        }
        remainder = self.policy.daily_emission_atomic - sum(allocations.values())
        ranking = sorted(
            exact,
            key=lambda node_id: (exact[node_id] - allocations[node_id], node_id),
            reverse=True,
        )
        for node_id in ranking[:remainder]:
            allocations[node_id] += 1
        return allocations

    def calculate_municipal_burn(
        self, request: MunicipalBurn
    ) -> MunicipalBurnResult:
        scale = Decimal(10) ** self.policy.token_decimals
        atomic = int(
            ((request.license_fee / request.token_price) * scale).to_integral_value(
                rounding=ROUND_DOWN
            )
        )
        return MunicipalBurnResult(
            license_fee=request.license_fee,
            token_price=request.token_price,
            payment_asset=request.payment_asset,
            tokens_burned_atomic=atomic,
        )


@dataclass(frozen=True, slots=True)
class TokenomicsSimulation:
    settlement: DailySettlement
    burn: MunicipalBurnResult
    average_reward_atomic: int
    highest_reward_node: str


def simulate_tokenomics(
    *,
    node_count: int,
    epochs: int,
    municipal_burn: Decimal,
    seed: int,
    policy: TokenomicsPolicy = TokenomicsPolicy(),
) -> TokenomicsSimulation:
    if node_count <= 0 or epochs <= 0:
        raise ValueError("node count and epochs must be positive")
    random = Random(seed)
    proofs: list[NodeTrafficProof] = []
    for index in range(node_count):
        missed = random.randint(0, max(1, epochs // 80))
        vehicles = random.randint(6_000, 18_000)
        neighbor_delta = random.randint(0, max(1, vehicles // 50))
        proofs.append(
            NodeTrafficProof(
                node_id=f"QVET-NODE-{index + 1:03d}",
                committed_epochs=epochs - missed,
                expected_epochs=epochs,
                watchdog_trips=random.randint(0, 2),
                reported_vehicle_count=vehicles,
                adjacent_verified_vehicle_count=vehicles - neighbor_delta,
                progression_efficiency=round(random.uniform(0.72, 0.97), 6),
                spillback_events=random.randint(0, 3),
                collateral_atomic=5_000_000_000,
            )
        )
    engine = ProofOfTrafficEngine(policy)
    settlement = engine.settle_day(tuple(proofs))
    burn = engine.calculate_municipal_burn(
        MunicipalBurn(municipal_burn, Decimal("1"), "USDC")
    )
    highest = max(settlement.nodes, key=lambda item: item.reward_atomic)
    return TokenomicsSimulation(
        settlement=settlement,
        burn=burn,
        average_reward_atomic=settlement.distributed_atomic // node_count,
        highest_reward_node=highest.node_id,
    )
