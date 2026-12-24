"""Register two recorded Boreas visits and report repeat-visit pose error."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import time
import tracemalloc
import urllib.request
from dataclasses import asdict

import numpy as np

from qvet_autonomy.world.registration import Points, evaluate_registration

_ROOT = "https://boreas.s3.amazonaws.com"
_VISITS = (
    ("boreas-2020-11-26-13-58", "1606417118244019", "1606417121873169"),
    ("boreas-2020-12-01-13-26", "1606847209831970", "1606847213461121"),
)


class BoreasSample:
    def __init__(self) -> None:
        self.objects: dict[str, dict[str, object]] = {}
        self.size = 0

    def read(self, key: str, cap: int, *, prefix: bool = False) -> bytes:
        url = f"{_ROOT}/{key}"
        request = urllib.request.Request(
            url, headers={"Range": f"bytes=0-{cap - 1}"} if prefix else {}
        )
        with urllib.request.urlopen(request, timeout=25) as response:
            raw = bytes(response.read(cap if prefix else cap + 1))
        if len(raw) > cap:
            raise ValueError(f"Boreas object exceeds budget: {key}")
        self.size += len(raw)
        self.objects[key] = {
            "url": url,
            "bytes": len(raw),
            "prefix_only": prefix,
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
        return raw

    def visit(
        self, run: str, fit: str, holdout: str
    ) -> tuple[Points, Points, Points, Points]:
        raw = self.read(f"{run}/applanix/lidar_poses.csv", 524288, prefix=True)
        rows = {
            row[0]: np.array([float(value) for value in row[1:10]])
            for row in list(
                csv.reader(io.StringIO(raw[: raw.rfind(b"\n")].decode("ascii")))
            )[1:]
            if row and row[0] in (fit, holdout)
        }
        calibration = np.loadtxt(
            io.BytesIO(self.read(f"{run}/calib/T_applanix_lidar.txt", 16_384))
        )
        if (
            calibration.shape != (4, 4)
            or not np.all(np.isfinite(calibration))
            or not np.allclose(
                calibration[:3, :3].T @ calibration[:3, :3], np.eye(3), atol=1e-4
            )
        ):
            raise ValueError("Boreas LiDAR calibration is not a finite rigid transform")
        return (
            self.cloud(run, fit, rows[fit]),
            self.cloud(run, holdout, rows[holdout]),
            rows[fit][:3],
            rows[holdout][:3],
        )

    def cloud(self, run: str, stamp: str, pose: Points) -> Points:
        raw = self.read(f"{run}/lidar/{stamp}.bin", 6 * 1024 * 1024)
        points = np.frombuffer(raw, dtype="<f4").reshape((-1, 6))[:, :3]
        radius = np.linalg.norm(points[:, :2], axis=1)
        usable = points[(radius > 3) & (radius < 30) & (points[:, 2] > -1.5)]
        rolled, pitched, headed = pose[6:9]
        sr, sp, sh = np.sin((rolled, pitched, headed))
        cr, cp, ch = np.cos((rolled, pitched, headed))
        roll = np.array([[1, 0, 0], [0, cr, sr], [0, -sr, cr]])
        pitch = np.array([[cp, 0, -sp], [0, 1, 0], [sp, 0, cp]])
        heading = np.array([[ch, sh, 0], [-sh, ch, 0], [0, 0, 1]])
        projected = usable @ (roll @ pitch @ heading).T + pose[:3]
        _, keep = np.unique(np.floor(projected / 0.65), axis=0, return_index=True)
        if len(keep) > 2400:
            keep = np.random.default_rng(39).choice(keep, size=2400, replace=False)
        return np.asarray(projected[keep], dtype=np.float64)


def main() -> None:
    tracemalloc.start()
    source = BoreasSample()
    reference_fit, reference_hold, reference_pose, reference_hold_pose = source.visit(
        *_VISITS[0]
    )
    moving_fit, moving_hold, moving_pose, moving_hold_pose = source.visit(*_VISITS[1])
    fit_gap = float(np.linalg.norm(reference_pose[:2] - moving_pose[:2]))
    holdout_gap = float(np.linalg.norm(reference_hold_pose[:2] - moving_hold_pose[:2]))
    if max(fit_gap, holdout_gap) > 8:
        raise ValueError(
            "Boreas sweep pairs do not cover the selected corridor segment"
        )
    start = time.perf_counter()
    result = evaluate_registration(
        reference_fit, moving_fit, reference_hold, moving_hold
    )
    elapsed = time.perf_counter() - start
    _, peak = tracemalloc.get_traced_memory()
    print(
        json.dumps(
            {
                "source": "Boreas original Velodyne release, University of Toronto ASRL, CC BY 4.0",
                "visits": _VISITS,
                "numpy": np.__version__,
                "object_manifest": source.objects,
                "pose_pair_separation_m": [fit_gap, holdout_gap],
                "points": [
                    len(cloud)
                    for cloud in (
                        reference_fit,
                        moving_fit,
                        reference_hold,
                        moving_hold,
                    )
                ],
                "download_bytes": source.size,
                "traced_peak_bytes": peak,
                "registration_seconds": elapsed,
                "evaluation": asdict(result),
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
