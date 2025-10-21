"""YOLO vehicle detection / tracking wrapper."""

from __future__ import annotations

from typing import Any

from qvet_demo.config.settings import VEHICLE_CLASSES

# BGR  -  cyan / green family (matches on-screen legend)
CLASS_COLORS: dict[str, tuple[int, int, int]] = {
    "car": (255, 255, 0),
    "bus": (220, 255, 60),
    "truck": (255, 230, 0),
    "motorcycle": (0, 255, 160),
}
DEFAULT_BOX_COLOR = (255, 255, 0)
COUNTING_LINE_COLOR = (0, 255, 255)
COUNTING_LINE_ACCENT = (0, 0, 255)


def run_tracking(model: Any, frame: Any, conf: float) -> Any:
    try:
        return model.track(
            frame,
            persist=True,
            conf=conf,
            verbose=False,
            tracker="bytetrack.yaml",
            iou=0.45,
        )[0]
    except Exception:
        try:
            return model.track(frame, persist=True, conf=conf, verbose=False)[0]
        except Exception:
            return model(frame, conf=conf, verbose=False)[0]


def is_vehicle_class(model: Any, class_id: int) -> tuple[bool, str]:
    name = str(model.names.get(class_id, "")).lower()
    return name in VEHICLE_CLASSES, name
