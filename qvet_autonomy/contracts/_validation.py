"""Validation helpers for autonomy contracts."""

from __future__ import annotations

from math import isfinite

U64_MAX = (1 << 64) - 1
JSON_SAFE_INTEGER_MAX = (1 << 53) - 1


def require_identifier(value: str, name: str) -> None:
    if not value.strip():
        raise ValueError(f"{name} must not be empty")


def require_non_negative(value: int | float, name: str) -> None:
    if not isfinite(float(value)) or value < 0:
        raise ValueError(f"{name} must be finite and non-negative")


def require_confidence(value: float, name: str = "confidence") -> None:
    if not isfinite(value) or not 0.0 <= value <= 1.0:
        raise ValueError(f"{name} must be within [0, 1]")


def require_atomic(value: object, name: str) -> int:
    if type(value) is not int:
        raise TypeError(f"{name} must use integer atomic units")
    amount = int(value)
    if amount < 0:
        raise ValueError(f"{name} must be non-negative")
    if amount > U64_MAX:
        raise ValueError(f"{name} must fit in an unsigned 64-bit integer")
    if amount > JSON_SAFE_INTEGER_MAX:
        raise ValueError(f"{name} must fit in the JSON safe-integer range")
    return amount


def require_positive_atomic(value: object, name: str) -> int:
    amount = require_atomic(value, name)
    if amount == 0:
        raise ValueError(f"{name} must be positive")
    return amount


def require_optional_group(
    values: tuple[object | None, ...], confidence: float, name: str
) -> None:
    require_confidence(confidence, f"{name}_confidence")
    missing = tuple(value is None for value in values)
    if all(missing):
        if confidence != 0.0:
            raise ValueError(f"missing {name} requires 0.0 confidence")
        return
    if any(missing):
        raise ValueError(f"{name} fields must be entirely present or null")
    if confidence == 0.0:
        raise ValueError(f"present {name} requires positive confidence")
