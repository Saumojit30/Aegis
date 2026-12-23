"""Tests pinning the CGMacros evaluation protocol (splits, adaptation, outliers)."""

import json
from pathlib import Path

import pytest

from aegis.evaluation.cgmacros import (
    SPLIT_ALLOCATION,
    adaptation_partition,
    filter_macro_outliers,
    load_splits,
    macro_outlier_reasons,
    make_stratified_split,
    validate_splits,
)

ROOT = Path(__file__).parent.parent


def _cohort():
    groups = {}
    for group, count in (("healthy", 15), ("prediabetes", 16), ("t2d", 14)):
        for i in range(count):
            groups[f"{group}-{i:02d}"] = group
    return groups


def test_split_is_stratified_disjoint_and_complete():
    split = make_stratified_split(_cohort(), seed=42)
    validate_splits(split)
    for group, allocation in SPLIT_ALLOCATION.items():
        for name, expected in allocation.items():
            actual = sum(
                1 for pid in split["splits"][name] if split["patient_groups"][pid] == group
            )
            assert actual == expected
    assert [len(split["splits"][n]) for n in ("train", "validation", "calibration", "test")] == [
        27,
        6,
        6,
        6,
    ]


def test_split_is_deterministic():
    assert make_stratified_split(_cohort(), seed=42) == make_stratified_split(_cohort(), seed=42)


def test_overlap_fails_validation():
    split = make_stratified_split(_cohort(), seed=42)
    split["splits"]["test"].append(split["splits"]["calibration"][0])
    with pytest.raises(ValueError, match="in both"):
        validate_splits(split)


def test_committed_splits_file_is_valid():
    split = load_splits(ROOT / "configs" / "cgmacros_splits.json")
    assert len(split["patient_groups"]) == 45
    assert not set(split["splits"]["calibration"]) & set(split["splits"]["test"])
    # The committed file is exactly what the fixed seed generates.
    assert split == make_stratified_split(split["patient_groups"], seed=split["seed"])


def _sample(pid, t0, meal=None):
    return {
        "patient_id": pid,
        "group": "healthy",
        "t0": t0,
        "meal": meal if meal is not None else [0.0, 0.0, 0.0, 0.0, 0.0] + [0.0] * 11,
    }


def test_adaptation_meals_excluded_and_scored_set_fixed():
    samples = [_sample("P1", f"2020-05-{day:02d}T12:00:00") for day in range(1, 11)] + [
        _sample("P2", f"2020-05-{day:02d}T12:00:00") for day in range(1, 8)
    ]
    adaptation, scored = adaptation_partition(samples, max_k=5)
    assert [s["t0"] for s in adaptation["P1"]] == [
        f"2020-05-{day:02d}T12:00:00" for day in range(1, 6)
    ]
    scored_ids = {(s["patient_id"], s["t0"]) for s in scored}
    assert len(scored) == 5 + 2
    for meals in adaptation.values():
        for meal in meals:
            assert (meal["patient_id"], meal["t0"]) not in scored_ids


def test_macro_outlier_bounds():
    # Standardised meal vector: carbs z=28.24 -> 761 g, beyond the 300 g bound.
    meal = [0.0, 28.24, 0.0, 0.0, 0.0] + [0.0] * 11
    assert macro_outlier_reasons(_sample("P1", "2020-05-01T12:00:00", meal)) == ["carbs_g"]
    kept, report = filter_macro_outliers(
        [_sample("P1", "2020-05-01T12:00:00"), _sample("P1", "2020-05-02T12:00:00", meal)]
    )
    assert len(kept) == 1
    assert report["excluded_total"] == 1
    assert report["excluded_by_macro"] == {"carbs_g": 1}


def test_results_json_provenance_if_present():
    path = ROOT / "reports" / "results_cgmacros.json"
    if not path.exists():
        pytest.skip("results not generated yet")
    results = json.loads(path.read_text(encoding="utf-8"))
    assert results["provenance"]["command"] == "python scripts/evaluate_cgmacros.py"
    assert results["cohort"]["n_patients"] == 45
