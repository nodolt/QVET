"""OpenCV click-based interactive camera profile calibration."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from qvet_demo.config.camera_profile import (
    CameraProfile,
    CountingLineConfig,
    LaneConfig,
)


@dataclass
class _ClickState:
    points: list[tuple[int, int]] = field(default_factory=list)


def print_calibration_why() -> None:
    """Explain purpose before the user clicks anything."""
    print()
    print("WHY CALIBRATE?")
    print("-" * 60)
    print("Every street camera has a different angle. A generic box in the")
    print("middle of the frame counts parked cars, sidewalks, and wrong lanes.")
    print()
    print("You define ONCE for this video/camera:")
    print("  1) ROI polygon  = only the road where traffic matters")
    print("  2) Counting line = where a car must cross to count as 'flow'")
    print("     (optional 2nd line for opposite direction)")
    print()
    print("After saving, perception reuses this profile automatically.")
    print("-" * 60)
    print()
    print("CONTROLS (in the image window, not the terminal):")
    print("  Left-click = add point")
    print("  Enter      = finish this shape")
    print("  R          = undo last point")
    print("  Q          = quit calibration")
    print()


def _mouse_callback(event: int, x: int, y: int, flags: int, param: _ClickState) -> None:
    import cv2

    if event == cv2.EVENT_LBUTTONDOWN:
        param.points.append((x, y))


def collect_points(
    cv2: Any,
    frame: Any,
    *,
    window_name: str,
    instruction: str,
    min_points: int = 1,
) -> list[tuple[int, int]] | None:
    """
  Collect polygon/line points in an OpenCV window.

  Returns None if user quits with Q.
    """
    state = _ClickState()
    display = frame.copy()

    def redraw() -> None:
        nonlocal display
        display = frame.copy()
        for i, (px, py) in enumerate(state.points):
            cv2.circle(display, (px, py), 6, (0, 255, 255), -1)
            cv2.putText(
                display,
                str(i + 1),
                (px + 8, py - 8),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (255, 255, 255),
                2,
            )
        if len(state.points) >= 2:
            for i in range(len(state.points) - 1):
                cv2.line(display, state.points[i], state.points[i + 1], (0, 220, 255), 2)
            if len(state.points) >= 3:
                cv2.line(display, state.points[-1], state.points[0], (0, 220, 255), 2)
        cv2.putText(
            display,
            instruction,
            (20, 36),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (240, 240, 240),
            2,
        )
        cv2.putText(
            display,
            "ENTER=done  R=undo  Q=quit",
            (20, 68),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (200, 200, 200),
            1,
        )

    cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(window_name, min(1280, frame.shape[1]), min(720, frame.shape[0]))
    cv2.setMouseCallback(window_name, _mouse_callback, state)
    cv2.imshow(window_name, display)

    while True:
        redraw()
        cv2.imshow(window_name, display)
        key = cv2.waitKey(30) & 0xFF
        if key == 13 and len(state.points) >= min_points:  # Enter
            break
        if key in (ord("r"), ord("R")) and state.points:
            state.points.pop()
        if key in (ord("q"), ord("Q")):
            try:
                cv2.destroyWindow(window_name)
            except cv2.error:
                pass
            return None

    try:
        cv2.destroyWindow(window_name)
    except cv2.error:
        pass
    return list(state.points)


def collect_counting_line(
    cv2: Any,
    frame: Any,
    *,
    line_number: int,
) -> tuple[tuple[int, int], tuple[int, int]] | None:
    """
    Exactly two clicks define one straight counting line (not a polygon).

    Click 1 = start of line, click 2 = end of line (auto-saves after 2nd click).
    """
    window_name = f"QVET Counting Line {line_number}"
    state = _ClickState()
    print(f"\n--- Counting line #{line_number} (exactly 2 clicks) ---")
    print("This is ONE straight line across the lane  -  not a box, not 4 corners.")
    print("  Click 1 = start of line")
    print("  Click 2 = end of line  (finishes automatically)")

    def redraw() -> Any:
        display = frame.copy()
        if len(state.points) == 1:
            cv2.circle(display, state.points[0], 8, (0, 255, 255), -1)
            cv2.putText(
                display,
                "START - now click END of line",
                (20, 36),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 255, 255),
                2,
            )
        elif len(state.points) >= 2:
            cv2.line(display, state.points[0], state.points[1], (0, 220, 255), 3)
            cv2.circle(display, state.points[0], 8, (0, 255, 0), -1)
            cv2.circle(display, state.points[1], 8, (0, 0, 255), -1)
            cv2.putText(display, "START", (state.points[0][0] + 10, state.points[0][1] - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
            cv2.putText(display, "END", (state.points[1][0] + 10, state.points[1][1] - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
            cv2.putText(
                display,
                "Line OK  -  press Enter or wait",
                (20, 36),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.65,
                (200, 255, 200),
                2,
            )
        else:
            cv2.putText(
                display,
                f"Line {line_number}: click START of line",
                (20, 36),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.65,
                (240, 240, 240),
                2,
            )
        cv2.putText(display, "Q=quit  R=undo", (20, 68), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (180, 180, 180), 1)
        return display

    def on_mouse(event: int, x: int, y: int, flags: int, param: _ClickState) -> None:
        if event == cv2.EVENT_LBUTTONDOWN and len(param.points) < 2:
            param.points.append((x, y))

    cv2.namedWindow(window_name, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(window_name, min(1280, frame.shape[1]), min(720, frame.shape[0]))
    cv2.setMouseCallback(window_name, on_mouse, state)

    done = False
    while not done:
        cv2.imshow(window_name, redraw())
        key = cv2.waitKey(30) & 0xFF
        if len(state.points) >= 2:
            done = True
        if key in (ord("q"), ord("Q")):
            try:
                cv2.destroyWindow(window_name)
            except cv2.error:
                pass
            return None
        if key in (ord("r"), ord("R")):
            state.points.clear()

    try:
        cv2.destroyWindow(window_name)
    except cv2.error:
        pass
    return state.points[0], state.points[1]


def run_interactive_calibration(
    frame: Any,
    *,
    camera_id: str,
    video_path: str | None,
) -> CameraProfile:
    import cv2

    print_calibration_why()

    print("STEP 1/3  -  ROI (road area only)")
    print("Click corners around the ROAD. Avoid sidewalks and parked cars far away.")
    roi_pts = collect_points(
        cv2,
        frame,
        window_name="QVET Step 1 - ROI",
        instruction="ROI: click road corners (3+ points)",
        min_points=3,
    )
    if roi_pts is None:
        raise SystemExit("Calibration cancelled.")

    counting_lines: list[CountingLineConfig] = []
    line_num = 1
    while True:
        segment = collect_counting_line(cv2, frame, line_number=line_num)
        if segment is None:
            if counting_lines:
                print("Stopped adding lines.")
                break
            raise SystemExit("Calibration cancelled.")
        start, end = segment
        default_id = "main_flow" if line_num == 1 else f"line_{line_num}"
        line_id = input(f"Name this line [{default_id}]: ").strip() or default_id
        print("Direction: which way COUNTS when a car crosses the yellow line?")
        print("  down = toward bottom of image (most common)")
        print("  up   = toward top of image")
        print("  any  = both ways (orange arrow hidden; shows 'both ways')")
        print("  Tip: 'any' is easier but less precise for mixed traffic.")
        direction = input("Direction [down/up/any] (default down): ").strip().lower() or "down"
        if direction not in ("up", "down", "any"):
            direction = "down"
        counting_lines.append(
            CountingLineConfig(id=line_id, start=start, end=end, direction=direction)  # type: ignore[arg-type]
        )
        print(f"Saved line '{line_id}' ({direction}).")
        if line_num == 1:
            more = input("Add a second line for opposite traffic? [y/N]: ").strip().lower()
        else:
            more = input("Add another line? [y/N]: ").strip().lower()
        if more not in ("y", "yes"):
            break
        line_num += 1

    lanes: list[LaneConfig] = []
    define_lanes = input("\nOptional: define lane zones for lane-level density? [y/N]: ").strip().lower()
    if define_lanes in ("y", "yes"):
        while True:
            lane_id = input("Lane id (empty to stop): ").strip()
            if not lane_id:
                break
            print(f"Click lane '{lane_id}' polygon, then Enter.")
            poly = collect_points(
                cv2,
                frame,
                window_name=f"QVET Lane - {lane_id}",
                instruction=f"Lane {lane_id}",
                min_points=3,
            )
            if poly is None:
                break
            lanes.append(LaneConfig(id=lane_id, polygon=poly))
            if input("Another lane? [y/N]: ").strip().lower() not in ("y", "yes"):
                break

    cv2.destroyAllWindows()
    print()
    print(f"Profile ready: {len(counting_lines)} counting line(s), {len(lanes)} lane(s).")
    return CameraProfile(
        camera_id=camera_id,
        roi_polygon=roi_pts,
        counting_lines=counting_lines,
        lanes=lanes,
        video=video_path,
        profile_source="file",
    )


def default_camera_id_from_path(video_path: Path, output_profile: Path) -> str:
    if output_profile.stem:
        return output_profile.stem
    return video_path.stem
