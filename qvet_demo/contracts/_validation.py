"""Validation primitives for physical and decision boundary contracts."""

from __future__ import annotations

from math import isfinite


def require_identifier(value: str, name: str) -> None:
    if not value.strip():
        raise ValueError(f"{name} must not be empty")


def require_non_negative(value: int | float, name: str) -> None:
    if not isfinite(float(value)) or value < 0:
        raise ValueError(f"{name} must be finite and non-negative")


def require_positive(value: int | float, name: str) -> None:
    if not isfinite(float(value)) or value <= 0:
        raise ValueError(f"{name} must be finite and positive")


def require_ratio(value: float, name: str) -> None:
    if not isfinite(value) or not 0.0 <= value <= 1.0:
        raise ValueError(f"{name} must be within [0, 1]")


def require_finite(value: float, name: str) -> None:
    if not isfinite(value):
        raise ValueError(f"{name} must be finite")


def require_contract_state(
    *, age_ms: int, confidence: float, valid: bool, name: str = "contract"
) -> None:
    require_non_negative(age_ms, "age_ms")
    require_ratio(confidence, "confidence")
    if not valid and confidence != 0.0:
        raise ValueError(f"invalid {name} must have zero confidence")
