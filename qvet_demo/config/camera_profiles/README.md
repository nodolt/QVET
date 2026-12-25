# Camera calibration profiles

## Why calibrate?

YOLO sees **every car in the frame**. Real traffic control only cares about **your road** and **cars crossing a specific line**.

Calibration tells QVET.AI:

| You draw          | What it does                                                                                           |
| ----------------- | ------------------------------------------------------------------------------------------------------ |
| **ROI polygon**   | Ignore sidewalk, parking, distant background                                                           |
| **Counting line** | **2 clicks** across the lane, **perpendicular to traffic** - +1 when the **orange foot point** crosses |

You do this **once per camera angle**, then reuse the saved YAML.

### Annotated video legend

| Visual                 | Meaning                                                                  |
| ---------------------- | ------------------------------------------------------------------------ |
| Green fill             | ROI - only vehicles here are counted                                     |
| Yellow line            | Virtual detector - crossing adds to flow                                 |
| Orange arrow           | Direction that counts (you chose `down` / `up`; `any` shows “both ways”) |
| Green / red dots       | Start and end of your counting line                                      |
| Orange dot on each car | Point used for counting (bottom of bbox)                                 |

### Counting tips

- Place the yellow line where **every vehicle must pass** (not on the horizon).
- Use `down` or `up` for one-way flow; use `any` only if you want **one total** per track (both directions).
- For inbound vs outbound counts, add **two lines** with opposite directions.
- If counts look low, re-run calibration - the line may be outside the driven path.

## Create a profile (interactive)

Supply your own video. The commands below expect it at `sample_videos/street.mp4`.

```powershell
python -m qvet_demo.cli.qvet camera-calibrate --video .\sample_videos\street.mp4 --output-profile qvet_demo\config\camera_profiles\street.yaml
```

1. Click ROI polygon around the **actual road** (not the full frame).
2. Click **exactly twice** for the counting line (start, then end) - not 4 corners.
3. Enter line `id` and direction (`up` / `down` / `any`).
4. Add a second line for opposite-direction flow if needed.
5. Optionally define lane polygons.

## Run perception

```powershell
python -m qvet_demo.cli.qvet camera --video .\sample_videos\street.mp4 --presentation-mode --model yolov8s.pt --camera-profile qvet_demo\config\camera_profiles\street.yaml
```

Check before recording:

- `outputs/calibration_overlay.jpg` - labeled operator-facing diagram (ROI, line, ignored areas, top info panel)
- `outputs/calibration_report.md` - written explanation for technical walkthrough
