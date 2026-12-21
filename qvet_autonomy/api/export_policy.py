"""Rights configuration for the corridor artifact boundary."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ExportPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    version: Literal["qvet.export/1"]
    source: Literal["owned"]
    purpose: Literal["landmark_discovery"]
    fields: Literal["static_radar_landmarks/1"]
    destination: Literal["entitled_corridor_buyer"]
    rights_reference: str = Field(pattern=r"^[a-zA-Z0-9./_-]{1,128}$")
    expires_ns: int = Field(gt=0)
    retain_until_ns: int = Field(gt=0)

    @model_validator(mode="after")
    def ordered(self) -> ExportPolicy:
        if self.expires_ns > self.retain_until_ns:
            raise ValueError("delivery extends past authorized retention")
        return self

    def validate_use(self, rights: str, now_ns: int) -> None:
        if self.rights_reference != rights or not 0 <= now_ns < self.expires_ns:
            raise ValueError("missing or expired release authority")


def check_properties(properties: dict[str, object]) -> None:
    if set(properties) != {
        "tile_id",
        "tile_version",
        "confidence",
        "first_seen_ns",
        "last_seen_ns",
    }:
        raise ValueError("undeclared release field")
