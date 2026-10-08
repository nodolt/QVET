"""Overflow-safe integer protocol fee accounting."""

from __future__ import annotations

U64_MAX = (1 << 64) - 1
BASIS_POINT_SCALE = 10_000


def split_protocol_fee(
    gross_reward_atomic: int,
    fee_bps: int,
) -> tuple[int, int]:
    """Return contributor payout and treasury fee using integer atomic units."""

    if not 0 <= gross_reward_atomic <= U64_MAX:
        raise ValueError("gross_reward_atomic must fit in uint64")
    if not 0 <= fee_bps <= BASIS_POINT_SCALE:
        raise ValueError("fee_bps must be within [0, 10000]")
    quotient, remainder = divmod(gross_reward_atomic, BASIS_POINT_SCALE)
    treasury_fee_atomic = (
        quotient * fee_bps + (remainder * fee_bps) // BASIS_POINT_SCALE
    )
    contributor_payout_atomic = gross_reward_atomic - treasury_fee_atomic
    return contributor_payout_atomic, treasury_fee_atomic
