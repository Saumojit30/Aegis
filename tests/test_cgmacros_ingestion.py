"""Ingestion tests against a mini fixture mimicking the real CGMacros layout."""

from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from aegis.data.cgmacros import (
    extract_meals,
    harmonise_participant,
    ingest,
    meal_coverage,
    select_isolated_meals,
    sensor_5min,
)
from aegis.data.download import ChecksumError, download_cgmacros


def _participant_frame(hours: int = 8, meal_hours: tuple[int, ...] = (2,)) -> pd.DataFrame:
    ts = pd.date_range("2026-01-01", periods=hours * 60, freq="min")
    df = pd.DataFrame(
        {
            "Timestamp": ts.strftime("%m/%d/%Y %H:%M"),
            "Libre GL": 100.0,
            "Dexcom GL": 110.0,
            "HR": 70.0,
            "Calories (Activity)": 1.2,
            "METs": 12.0,
            "Meal Type": "",
            "Calories": np.nan,
            "Carbs": np.nan,
            "Protein": np.nan,
            "Fat": np.nan,
            "Fiber": np.nan,
            "Amount Consumed": np.nan,
            "Image path": "",
        }
    )
    for hour in meal_hours:
        row = hour * 60
        df.loc[row, ["Meal Type", "Calories", "Carbs", "Protein", "Fat", "Fiber"]] = [
            "lunch",
            500.0,
            60.0,
            20.0,
            15.0,
            5.0,
        ]
        df.loc[row, "Amount Consumed"] = 100.0
    return df


def test_harmonise_swapped_cgm_order_and_mets_scaling():
    df = _participant_frame()
    swapped = df[["Timestamp", "Dexcom GL", "Libre GL"] + list(df.columns[3:])]
    out = harmonise_participant(swapped)
    assert (out["dexcom_gl"] == 110.0).all()
    assert (out["libre_gl"] == 100.0).all()
    assert (out["activity_mets"] == 1.2).all()  # stored x10 in the source
    assert out["activity_source"].iloc[0] == "mets"


def test_harmonise_intensity_only_participant():
    df = _participant_frame().drop(columns=["METs"])
    df["Intensity"] = 1
    out = harmonise_participant(df)
    assert out["activity_source"].iloc[0] == "intensity"
    assert out["activity_mets"].isna().all()
    assert (out["activity_intensity"] == 1).all()


def test_harmonise_missing_required_column_raises():
    with pytest.raises(ValueError, match="Missing required columns"):
        harmonise_participant(_participant_frame().drop(columns=["Dexcom GL"]))


def test_checksum_failure_aborts_without_extracting(tmp_path: Path):
    archive = tmp_path / "src" / "CGMacros_dateshifted365.zip"
    archive.parent.mkdir()
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("bio.csv", "x")
    bad_hash = hashlib.sha256(b"not the archive").hexdigest()
    (archive.parent / "SHA256SUMS.txt").write_text(
        f"{bad_hash} CGMacros_dateshifted365.zip\n", encoding="utf-8"
    )
    dest = tmp_path / "dest"
    with pytest.raises(ChecksumError, match="Checksum mismatch"):
        download_cgmacros(dest, base_url=archive.parent.as_uri() + "/")
    assert not (dest / "bio.csv").exists()
    assert not (dest / "CGMacros_dateshifted365.zip").exists()


def _write_fixture(root: Path) -> None:
    (root / "CGMacros-001").mkdir(parents=True)
    _participant_frame(hours=10, meal_hours=(2, 6)).to_csv(
        root / "CGMacros-001" / "CGMacros-001.csv", index=False
    )
    intensity = _participant_frame(hours=4).drop(columns=["METs"])
    intensity["Intensity"] = 2
    (root / "CGMacros-002").mkdir(parents=True)
    intensity.to_csv(root / "CGMacros-002" / "CGMacros-002.csv", index=False)
    pd.DataFrame(
        {
            "Participant ID": ["P001", "P002"],
            "Gender": ["Female", "Male"],
            "Age": [40, 55],
            "Height (inches)": [65.0, 70.0],
            "Body weight (pounds)": [150.0, 200.0],
            "BMI": [25.0, 28.7],
            "A1c": [5.4, 7.1],
            "Fasting glucose": [90.0, 140.0],
            "Insulin": [8.0, 15.0],
            "Triglycerides": [100.0, 180.0],
            "HDL": [55.0, 40.0],
            "LDL": [110.0, 130.0],
        }
    ).to_csv(root / "bio.csv", index=False)


def test_ingest_fixture_layout(tmp_path: Path):
    raw = tmp_path / "raw"
    _write_fixture(raw)
    ingested = ingest(raw, tmp_path / "processed")
    assert set(ingested["frames"]) == {"P001", "P002"}
    assert ingested["stats"]["P002"]["activity_source"] == "intensity"
    assert (tmp_path / "processed" / "cgmacros" / "P001.csv").exists()
    assert (tmp_path / "processed" / "patients.csv").exists()
    groups = dict(zip(ingested["patients"]["patient_id"], ingested["patients"]["group"]))
    assert groups == {"P001": "healthy", "P002": "t2d"}


def test_isolated_meal_rule(tmp_path: Path):
    raw = tmp_path / "raw"
    _write_fixture(raw)
    ingested = ingest(raw, tmp_path / "processed")
    meals = extract_meals(ingested["frames"])
    sensor = sensor_5min(ingested["frames"])
    coverage = meal_coverage(sensor, meals)
    # P001 meals at hour 2 and hour 6 are 4h apart: both isolated, full coverage.
    # P002 single meal at hour 2 with only 2h of record after it: window is
    # truncated by the record end, so coverage falls short at 80%.
    selected = select_isolated_meals(meals, coverage, threshold=0.8)
    assert set(selected["patient_id"]) == {"P001"}
    assert len(selected) == 2

    overlapping = meals.copy()
    overlapping.loc[overlapping["meal_id"] == "P001_M002", "ts_start"] = overlapping.loc[
        overlapping["meal_id"] == "P001_M001", "ts_start"
    ].iloc[0] + pd.Timedelta(minutes=90)
    coverage = meal_coverage(sensor, overlapping)
    first = coverage[coverage["meal_id"] == "P001_M001"].iloc[0]
    assert not first["isolated"]
