"""Camera calibration profile load/save (YAML)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import yaml

from qvet_demo.perception.roi import ROI_PRESETS, build_roi_polygon

CountDirection = Literal["any", "up", "down"]
CAMERA_PROFILES_DIR = Path(__file__).resolve().parent / "camera_profiles"


@dataclass
class CountingLineConfig:
    id: str
    start: tuple[int, int]
    end: tuple[int, int]
    direction: CountDirection = "any"

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "start": list(self.start),
            "end": list(self.end),
            "direction": self.direction,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CountingLineConfig:
        return cls(
            id=str(data["id"]),
            start=(int(data["start"][0]), int(data["start"][1])),
            end=(int(data["end"][0]), int(data["end"][1])),
            direction=str(data.get("direction", "any")),  # type: ignore[arg-type]
        )


@dataclass
class LaneConfig:
    id: str
    polygon: list[tuple[int, int]]

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "polygon": [list(p) for p in self.polygon]}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> LaneConfig:
        return cls(
            id=str(data["id"]),
            polygon=[(int(p[0]), int(p[1])) for p in data["polygon"]],
        )


@dataclass
class CameraProfile:
    """Saved calibration for one camera / video viewpoint."""

    camera_id: str
    roi_polygon: list[tuple[int, int]]
    counting_lines: list[CountingLineConfig] = field(default_factory=list)
    lanes: list[LaneConfig] = field(default_factory=list)
    video: str | None = None
    profile_source: str = "file"  # file | default

    @property
    def is_custom(self) -> bool:
        return self.profile_source == "file"

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "camera_id": self.camera_id,
            "roi_polygon": [list(p) for p in self.roi_polygon],
            "counting_lines": [line.to_dict() for line in self.counting_lines],
        }
        if self.video:
            data["video"] = self.video
        if self.lanes:
            data["lanes"] = [lane.to_dict() for lane in self.lanes]
        return data

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            yaml.safe_dump(self.to_dict(), sort_keys=False, allow_unicode=True),
            encoding="utf-8",
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any], *, source: str = "file") -> CameraProfile:
        roi = [(int(p[0]), int(p[1])) for p in data["roi_polygon"]]
        lines = [CountingLineConfig.from_dict(item) for item in data.get("counting_lines", [])]
        lanes = [LaneConfig.from_dict(item) for item in data.get("lanes", [])]
        return cls(
            camera_id=str(data.get("camera_id", "camera_01")),
            roi_polygon=roi,
            counting_lines=lines,
            lanes=lanes,
            video=data.get("video"),
            profile_source=source,
        )


def load_camera_profile(path: Path) -> CameraProfile:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Invalid camera profile YAML: {path}")
    profile = CameraProfile.from_dict(raw, source="file")
    if len(profile.roi_polygon) < 3:
        raise ValueError("roi_polygon must have at least 3 points")
    if not profile.counting_lines:
        raise ValueError("counting_lines must define at least one line")
    return profile


def build_default_profile(
    frame_width: int,
    frame_height: int,
    *,
    camera_id: str = "default_camera",
    roi_preset: str = "center-road",
    count_line_ratio: float = 0.55,
    count_direction: CountDirection = "any",
    video: str | None = None,
) -> CameraProfile:
    """Fallback profile: preset ROI + single horizontal counting line."""
    if roi_preset not in ROI_PRESETS:
        roi_preset = "center-road"
    roi = build_roi_polygon(roi_preset, frame_width, frame_height)  # type: ignore[arg-type]
    y = int(frame_height * min(max(count_line_ratio, 0.1), 0.9))
    margin = int(frame_width * 0.08)
    line = CountingLineConfig(
        id="default_main",
        start=(margin, y),
        end=(frame_width - margin, y),
        direction=count_direction,
    )
    return CameraProfile(
        camera_id=camera_id,
        roi_polygon=roi,
        counting_lines=[line],
        lanes=[],
        video=video,
        profile_source="default",
    )


def resolve_profile(
    *,
    profile_path: Path | None,
    frame_width: int,
    frame_height: int,
    roi_preset: str,
    count_line_ratio: float,
    count_direction: CountDirection,
    video: str | None,
) -> CameraProfile:
    if profile_path is not None:
        return load_camera_profile(profile_path)
    return build_default_profile(
        frame_width,
        frame_height,
        roi_preset=roi_preset,
        count_line_ratio=count_line_ratio,
        count_direction=count_direction,
        video=video,
    )
