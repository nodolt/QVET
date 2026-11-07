from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

Points = NDArray[np.float64]


@dataclass(frozen=True, slots=True)
class RegistrationEvaluation:
    accepted: bool
    reason: str
    baseline_holdout_m: float
    corrected_holdout_m: float
    baseline_p90_m: float
    corrected_p90_m: float
    fit_overlap: float
    holdout_overlap: float
    translation_m: float
    rotation_deg: float


def _nearest(source: Points, target: Points) -> tuple[NDArray[np.intp], Points]:
    indices = np.empty(len(source), dtype=np.intp)
    distances = np.empty(len(source))
    for start in range(0, len(source), 64):
        block = source[start : start + 64]
        squared = np.sum((block[:, None, :] - target[None, :, :]) ** 2, axis=2)
        chosen = np.argmin(squared, axis=1)
        indices[start : start + len(block)] = chosen
        distances[start : start + len(block)] = np.sqrt(
            squared[np.arange(len(block)), chosen]
        )
    return indices, distances


def evaluate_registration(
    reference_fit: Points,
    moving_fit: Points,
    reference_holdout: Points,
    moving_holdout: Points,
) -> RegistrationEvaluation:
    for cloud in (reference_fit, moving_fit, reference_holdout, moving_holdout):
        if (
            cloud.ndim != 2
            or cloud.shape[1] != 3
            or not 30 <= len(cloud) <= 4096
            or not np.all(np.isfinite(cloud))
            or np.max(np.abs(cloud)) > 1_000_000
        ):
            raise ValueError(
                "registration requires 30 to 4096 finite, bounded XYZ points per scan"
            )
    pivot = np.mean(reference_fit, axis=0)
    target = reference_fit - pivot
    moving = moving_fit - pivot
    reference = reference_holdout - pivot
    held = moving_holdout - pivot
    _, before = _nearest(held, reference)
    rotation = np.eye(3)
    translation = np.zeros(3)
    overlap = 0.0
    reason = "insufficient_overlap"
    for _ in range(8):
        aligned = moving @ rotation.T + translation
        indexes, distances = _nearest(aligned, target)
        reverse, _ = _nearest(target, aligned)
        valid = np.flatnonzero(
            (distances <= 1.0) & (reverse[indexes] == np.arange(len(aligned)))
        )
        overlap = len(valid) / min(len(aligned), len(target))
        if overlap < 0.30 or len(valid) < 24:
            reason = "insufficient_overlap"
            break
        selected = valid[
            np.argsort(distances[valid], kind="stable")[
                : max(24, int(len(valid) * 0.8))
            ]
        ]
        a, b = aligned[selected], target[indexes[selected]]
        ac, bc = a.mean(axis=0), b.mean(axis=0)
        u, singular, vt = np.linalg.svd((a - ac).T @ (b - bc))
        if singular[1] < singular[0] * 0.01 or singular[1] < 1e-8:
            reason = "degenerate_geometry"
            break
        if np.linalg.det(vt.T @ u.T) < 0:
            vt[-1] *= -1
        step = vt.T @ u.T
        translation = step @ (translation - ac) + bc
        rotation = step @ rotation
        reason = "candidate"
    translation_m = float(np.linalg.norm(translation))
    rotation_deg = float(
        np.degrees(np.arccos(np.clip((np.trace(rotation) - 1) / 2, -1, 1)))
    )
    _, after = _nearest(held @ rotation.T + translation, reference)
    baseline, corrected = float(np.median(before)), float(np.median(after))
    baseline_p90, corrected_p90 = (
        float(np.quantile(before, 0.9)),
        float(np.quantile(after, 0.9)),
    )
    holdout_overlap = float(np.mean(after <= 1.0))
    if reason == "candidate":
        if translation_m > 0.75 or rotation_deg > 2.0:
            reason = "correction_out_of_bounds"
        elif (
            holdout_overlap < 0.30
            or corrected > 0.90 * baseline
            or corrected_p90 > baseline_p90 + 0.05
        ):
            reason = "holdout_not_improved"
        else:
            reason = "accepted"
    return RegistrationEvaluation(
        reason == "accepted",
        reason,
        baseline,
        corrected,
        baseline_p90,
        corrected_p90,
        overlap,
        holdout_overlap,
        translation_m,
        rotation_deg,
    )
