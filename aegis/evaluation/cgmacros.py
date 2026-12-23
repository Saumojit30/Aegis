"""Fixed CGMacros evaluation protocol: splits, outlier rule, scoring helpers.

This module holds the decisions I locked in before running the real-data
evaluation (openspec/changes/cgmacros-training-evaluation): a stratified
patient-level 27/6/6/6 split, explicit macro outlier bounds, adaptation
meals excluded from personalisation scoring, and patient-level bootstrap
intervals. Keeping them here, separate from the runner script, means the
tests can pin the protocol down without training anything.
"""

from __future__ import annotations

import json
import logging
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np

from aegis.evaluation.metrics import compute_trajectory_metrics

logger = logging.getLogger(__name__)

SPLIT_SEED = 42
SPLIT_NAMES = ["train", "validation", "calibration", "test"]
# Patients per split, per glycaemic group (45 total: 15/16/14).
SPLIT_ALLOCATION: Dict[str, Dict[str, int]] = {
    "healthy": {"train": 9, "validation": 2, "calibration": 2, "test": 2},
    "prediabetes": {"train": 10, "validation": 2, "calibration": 2, "test": 2},
    "t2d": {"train": 8, "validation": 2, "calibration": 2, "test": 2},
}

# Plausible single-meal macro bounds, as logged. Meals outside these are
# excluded and counted, never clipped. Decoded from the standardised meal
# vector (see aegis/features/extract.py for the scaling).
MACRO_BOUNDS: Dict[str, Tuple[float, float]] = {
    "calories": (0.0, 2500.0),
    "carbs_g": (0.0, 300.0),
    "protein_g": (0.0, 200.0),
    "fat_g": (0.0, 200.0),
    "fiber_g": (0.0, 100.0),
}
_MEAL_DECODE = {  # meal-vector index -> (raw = z * scale + offset)
    "calories": (0, 250.0, 500.0),
    "carbs_g": (1, 25.0, 55.0),
    "protein_g": (2, 12.0, 25.0),
    "fat_g": (3, 10.0, 20.0),
    "fiber_g": (4, 3.0, 5.0),
}

MAX_ADAPTATION_MEALS = 5
ADAPTATION_KS = [0, 1, 3, 5]


def decode_macros(sample: Dict[str, Any]) -> Dict[str, float]:
    """Recover as-logged macros from the standardised meal vector."""
    meal = sample["meal"]
    return {
        name: float(meal[idx]) * scale + offset
        for name, (idx, scale, offset) in _MEAL_DECODE.items()
    }


def macro_outlier_reasons(sample: Dict[str, Any]) -> List[str]:
    """Names of macros outside the plausible bounds (or non-finite)."""
    reasons = []
    for name, value in decode_macros(sample).items():
        low, high = MACRO_BOUNDS[name]
        # Lower bound is exclusive for calories/carbs (a meal with none of
        # either is a logging error), inclusive for the rest.
        below = value <= low if name in ("calories", "carbs_g") else value < low
        if not np.isfinite(value) or below or value > high:
            reasons.append(name)
    return reasons


def filter_macro_outliers(
    samples: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Split samples into kept and excluded-by-outlier-rule, with counts."""
    kept: List[Dict[str, Any]] = []
    reason_counts: Counter = Counter()
    excluded_by_split_group: Counter = Counter()
    for sample in samples:
        reasons = macro_outlier_reasons(sample)
        if reasons:
            reason_counts.update(reasons)
            excluded_by_split_group[sample.get("group", "unknown")] += 1
        else:
            kept.append(sample)
    report = {
        "bounds": {k: list(v) for k, v in MACRO_BOUNDS.items()},
        "excluded_total": len(samples) - len(kept),
        "excluded_by_macro": dict(sorted(reason_counts.items())),
        "excluded_by_group": dict(sorted(excluded_by_split_group.items())),
        "kept_total": len(kept),
    }
    return kept, report


def make_stratified_split(
    patient_groups: Dict[str, str], seed: int = SPLIT_SEED
) -> Dict[str, Any]:
    """Stratified patient-level 27/6/6/6 split, deterministic given the seed."""
    rng = np.random.default_rng(seed)
    by_group: Dict[str, List[str]] = defaultdict(list)
    for pid, group in patient_groups.items():
        by_group[group].append(pid)

    splits: Dict[str, List[str]] = {name: [] for name in SPLIT_NAMES}
    for group in sorted(by_group):
        allocation = SPLIT_ALLOCATION[group]
        pids = sorted(by_group[group])
        if len(pids) != sum(allocation.values()):
            raise ValueError(
                f"Group {group} has {len(pids)} patients, allocation needs "
                f"{sum(allocation.values())}"
            )
        shuffled = [pids[i] for i in rng.permutation(len(pids))]
        start = 0
        for name in SPLIT_NAMES:
            splits[name].extend(shuffled[start : start + allocation[name]])
            start += allocation[name]

    result = {
        "seed": seed,
        "allocation": SPLIT_ALLOCATION,
        "patient_groups": dict(sorted(patient_groups.items())),
        "splits": {name: sorted(splits[name]) for name in SPLIT_NAMES},
    }
    validate_splits(result)
    return result


def validate_splits(split_data: Dict[str, Any]) -> None:
    """Fail loudly if any patient is in two splits or missing entirely."""
    splits = split_data["splits"]
    seen: Dict[str, str] = {}
    for name in SPLIT_NAMES:
        for pid in splits[name]:
            if pid in seen:
                raise ValueError(f"Patient {pid} in both {seen[pid]} and {name}")
            seen[pid] = name
    expected = set(split_data.get("patient_groups", {}))
    if expected and set(seen) != expected:
        raise ValueError(
            f"Split patients {sorted(seen)} != cohort {sorted(expected)}"
        )
    # Calibration/test disjointness is the conformal honesty guarantee;
    # check it explicitly even though the loop above implies it.
    overlap = set(splits["calibration"]) & set(splits["test"])
    if overlap:
        raise ValueError(f"Calibration/test overlap: {sorted(overlap)}")


def load_splits(path: Path | str) -> Dict[str, Any]:
    """Load and validate the committed splits file."""
    with open(path, encoding="utf-8") as f:
        split_data = json.load(f)
    validate_splits(split_data)
    return split_data


def samples_for_split(
    samples: List[Dict[str, Any]], split_data: Dict[str, Any], name: str
) -> List[Dict[str, Any]]:
    pids = set(split_data["splits"][name])
    return [s for s in samples if s["patient_id"] in pids]


def adaptation_partition(
    test_samples: List[Dict[str, Any]], max_k: int = MAX_ADAPTATION_MEALS
) -> Tuple[Dict[str, List[Dict[str, Any]]], List[Dict[str, Any]]]:
    """First max_k chronological meals per test patient adapt; the rest score.

    The scored set is identical for every K <= max_k, so the K-curve only
    ever changes the adaptation set.
    """
    by_patient: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for sample in test_samples:
        by_patient[sample["patient_id"]].append(sample)
    adaptation: Dict[str, List[Dict[str, Any]]] = {}
    scored: List[Dict[str, Any]] = []
    for pid, patient_samples in by_patient.items():
        ordered = sorted(patient_samples, key=lambda s: s["t0"])
        adaptation[pid] = ordered[:max_k]
        scored.extend(ordered[max_k:])
    scored.sort(key=lambda s: (s["patient_id"], s["t0"]))
    return adaptation, scored


def clarke_error_grid_zone(y_true: float, y_pred: float) -> str:
    """Clarke Error Grid zone for one (reference, predicted) pair in mg/dL."""
    if (y_true <= 70 and abs(y_pred - y_true) <= 20) or (
        y_true > 70 and abs(y_pred - y_true) / y_true <= 0.20
    ):
        return "A"
    if (y_true >= 180 and y_pred <= 70) or (y_true <= 70 and y_pred >= 180):
        return "E"
    if (y_true >= 240 and 70 <= y_pred <= 180) or (
        y_true <= 175 and 40 <= y_pred <= 70 and y_pred < y_true - 70
    ):
        return "D"
    if (70 <= y_true <= 290 and y_pred >= y_true + 110) or (
        130 <= y_true <= 180 and y_pred <= (7 / 5) * (y_true - 130)
    ):
        return "C"
    return "B"


def per_meal_metrics(
    samples: List[Dict[str, Any]], predictions: np.ndarray
) -> List[Dict[str, Any]]:
    """One metric row per scored meal, tagged with patient and group."""
    rows = []
    for sample, pred in zip(samples, predictions):
        metrics = compute_trajectory_metrics(
            np.asarray(pred, dtype=np.float32),
            np.asarray(sample["target_deltas"], dtype=np.float32),
            np.asarray(sample["target_mask"], dtype=np.float32),
        )
        zones: Counter = Counter()
        mask = np.asarray(sample["target_mask"]) > 0
        true_abs = sample["g_t0"] + np.asarray(sample["target_deltas"])[mask]
        pred_abs = sample["g_t0"] + np.asarray(pred)[mask]
        for t_val, p_val in zip(true_abs, pred_abs):
            zones[clarke_error_grid_zone(float(t_val), float(p_val))] += 1
        rows.append(
            {
                "patient_id": sample["patient_id"],
                "group": sample.get("group", "unknown"),
                **metrics,
                "clarke_zones": {z: int(zones.get(z, 0)) for z in "ABCDE"},
            }
        )
    return rows


def _patient_means(rows: List[Dict[str, Any]], metric: str) -> Dict[str, float]:
    by_patient: Dict[str, List[float]] = defaultdict(list)
    for row in rows:
        by_patient[row["patient_id"]].append(float(row[metric]))
    return {pid: float(np.mean(vals)) for pid, vals in by_patient.items()}


def bootstrap_patient_ci(
    patient_values: Dict[str, float],
    n_bootstraps: int = 1000,
    seed: int = 123,
) -> Tuple[float, float, float]:
    """Mean of patient means with a patient-level bootstrap 95% interval."""
    values = np.array(sorted(patient_values.values()), dtype=np.float64)
    if len(values) == 0:
        return 0.0, 0.0, 0.0
    rng = np.random.default_rng(seed)
    draws = rng.choice(values, size=(n_bootstraps, len(values)), replace=True)
    boot_means = draws.mean(axis=1)
    return (
        float(values.mean()),
        float(np.percentile(boot_means, 2.5)),
        float(np.percentile(boot_means, 97.5)),
    )


def summarise_rows(
    rows: List[Dict[str, Any]], n_bootstraps: int = 1000, seed: int = 123
) -> Dict[str, Any]:
    """Aggregate per-meal rows: overall (patient-mean) + per-group descriptive."""
    summary: Dict[str, Any] = {"n_meals": len(rows)}
    for metric in ("mae_0_120", "mae_120_180", "mae_0_180", "peak_error", "time_to_peak_error"):
        mean, low, high = bootstrap_patient_ci(
            _patient_means(rows, metric), n_bootstraps=n_bootstraps, seed=seed
        )
        summary[metric] = {
            "mean_patient_level": round(mean, 3),
            "ci95": [round(low, 3), round(high, 3)],
            "mean_meal_level": round(float(np.mean([r[metric] for r in rows])), 3)
            if rows
            else 0.0,
        }
    zone_totals: Counter = Counter()
    for row in rows:
        zone_totals.update(row["clarke_zones"])
    total_points = sum(zone_totals.values()) or 1
    summary["clarke_zone_pct"] = {
        z: round(100.0 * zone_totals.get(z, 0) / total_points, 2) for z in "ABCDE"
    }
    summary["n_patients"] = len({r["patient_id"] for r in rows})
    by_group: Dict[str, Any] = {}
    for group in sorted({r["group"] for r in rows}):
        group_rows = [r for r in rows if r["group"] == group]
        by_group[group] = {
            "n_meals": len(group_rows),
            "n_patients": len({r["patient_id"] for r in group_rows}),
            "mae_0_120_meal_level": round(
                float(np.mean([r["mae_0_120"] for r in group_rows])), 3
            ),
            "mae_120_180_meal_level": round(
                float(np.mean([r["mae_120_180"] for r in group_rows])), 3
            ),
            "peak_error_meal_level": round(
                float(np.mean([r["peak_error"] for r in group_rows])), 3
            ),
        }
    summary["by_group"] = by_group
    return summary


def paired_difference_ci(
    rows_a: List[Dict[str, Any]],
    rows_b: List[Dict[str, Any]],
    metric: str = "mae_0_120",
    n_bootstraps: int = 1000,
    seed: int = 123,
) -> Dict[str, Any]:
    """Paired patient-level difference A - B with bootstrap interval."""
    means_a = _patient_means(rows_a, metric)
    means_b = _patient_means(rows_b, metric)
    pids = sorted(set(means_a) & set(means_b))
    diffs = {pid: means_a[pid] - means_b[pid] for pid in pids}
    mean, low, high = bootstrap_patient_ci(diffs, n_bootstraps=n_bootstraps, seed=seed)
    return {
        "metric": metric,
        "mean_difference": round(mean, 3),
        "ci95": [round(low, 3), round(high, 3)],
        "n_patients": len(pids),
        "per_patient_difference": {pid: round(diffs[pid], 3) for pid in pids},
    }


def coverage_and_width(
    samples: Sequence[Dict[str, Any]],
    predictions: np.ndarray,
    quantiles: np.ndarray,
) -> Dict[str, float]:
    """Empirical coverage and mean width of pred +/- quantiles, mask-aware."""
    true = np.array([s["target_deltas"] for s in samples], dtype=np.float64)
    mask = np.array([s["target_mask"] for s in samples], dtype=np.float64) > 0
    inside = np.abs(true - np.asarray(predictions, dtype=np.float64)) <= quantiles
    widths = np.broadcast_to(2.0 * quantiles, true.shape)

    def _rate(cols: slice) -> float:
        m = mask[:, cols]
        return float(inside[:, cols][m].mean()) if m.any() else 0.0

    return {
        "coverage_0_180": round(_rate(slice(0, 36)), 4),
        "coverage_0_120": round(_rate(slice(0, 24)), 4),
        "coverage_120_180": round(_rate(slice(24, 36)), 4),
        "mean_width_mg_dl": round(float(widths[mask].mean()), 3),
        "n_meals": int(len(samples)),
    }
