"""Canonical JSON support shared by QVET boundary contracts."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import fields, is_dataclass
from math import isfinite
from typing import ClassVar, Self, TypeAlias, cast

JsonScalar: TypeAlias = None | bool | int | float | str
JsonValue: TypeAlias = JsonScalar | list["JsonValue"] | dict[str, "JsonValue"]


def _canonical_number(value: int | float) -> str:
    if isinstance(value, int):
        return str(value)
    if not isfinite(value):
        raise ValueError("canonical JSON does not support non-finite numbers")
    if value == 0.0:
        return "0"
    magnitude = abs(value)
    if magnitude < 1e-6 or magnitude >= 1e21:
        raise ValueError("number is outside the QVET canonical schema range")
    if value.is_integer():
        return str(int(value))
    encoded = repr(value).lower()
    if "e" not in encoded:
        return encoded
    coefficient, exponent = encoded.split("e", 1)
    sign = ""
    if exponent.startswith(("+", "-")):
        sign, exponent = exponent[0], exponent[1:]
    return f"{coefficient}e{sign}{exponent.lstrip('0') or '0'}"


def canonical_json(value: JsonValue) -> str:
    """Match the recursive key ordering used by lib/solana/canonical.ts."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return _canonical_number(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if isinstance(value, list):
        return f"[{','.join(canonical_json(item) for item in value)}]"
    encoded = (
        f"{json.dumps(key, ensure_ascii=False)}:{canonical_json(value[key])}"
        for key in sorted(value)
    )
    return f"{{{','.join(encoded)}}}"


def serialize_value(value: object) -> JsonValue:
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, tuple | list):
        return [serialize_value(item) for item in value]
    if isinstance(value, Mapping):
        result: dict[str, JsonValue] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise TypeError("contract mappings require string keys")
            result[key] = serialize_value(item)
        return result
    if is_dataclass(value) and not isinstance(value, type):
        result = {}
        schema = getattr(value, "schema", None)
        if isinstance(schema, str):
            result["schema"] = schema
        for contract_field in fields(value):
            result[contract_field.name] = serialize_value(
                getattr(value, contract_field.name)
            )
        return result
    raise TypeError(f"unsupported contract value: {type(value).__name__}")


class JsonContract:
    schema: ClassVar[str]

    def to_dict(self) -> dict[str, JsonValue]:
        value = serialize_value(self)
        if not isinstance(value, dict):
            raise TypeError("contract serialization must produce an object")
        return value

    def to_json(self) -> str:
        return canonical_json(self.to_dict())

    @classmethod
    def from_json(cls, payload: str) -> Self:
        value = json.loads(payload)
        if not isinstance(value, dict):
            raise TypeError("contract JSON must contain an object")
        return cls.from_dict(cast(dict[str, object], value))

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> Self:
        raise NotImplementedError

    @classmethod
    def _check_schema(cls, payload: Mapping[str, object]) -> None:
        if payload.get("schema") != cls.schema:
            raise ValueError(f"expected schema {cls.schema}")
