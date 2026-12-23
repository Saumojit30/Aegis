"""Harmonising the real CGMacros release into Aegis's canonical schema.

The released participant files come in several header variants, so I select
columns by name through a variant map and never by position. Dexcom is my
primary CGM; Libre stays a separate column. Activity arrives as METs stored
x10 for most participants and as an ordinal Intensity level for the rest,
which I keep as its own flagged column instead of inventing METs.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from aegis.data.patients import parse_patient_profiles
from aegis.data.samples import build_samples_for_cohort

logger = logging.getLogger(__name__)

# Canonical column -> accepted source header spellings (matched case-insensitively).
COLUMN_VARIANTS: dict[str, list[str]] = {
    "timestamp": ["Timestamp", "Time", "Datetime"],
    "dexcom_gl": ["Dexcom GL", "Dexcom"],
    "libre_gl": ["Libre GL", "Libre"],
    "hr": ["HR", "Heart Rate"],
    "calories_activity": ["Calories (Activity)", "Activity Calories"],
    "mets_x10": ["METs", "Mets", "MET"],
    "activity_intensity": ["Intensity"],
    "steps": ["Steps"],
    "meal_type": ["Meal Type"],
    "calories": ["Calories"],
    "carbs": ["Carbs", "Carbohydrates"],
    "protein": ["Protein"],
    "fat": ["Fat"],
    "fiber": ["Fiber", "Fibre"],
    "amount_consumed": ["Amount Consumed"],
    "image_path": ["Image path", "Image Path"],
}

REQUIRED_COLUMNS = ["timestamp", "dexcom_gl"]
NUMERIC_COLUMNS = [
    "dexcom_gl",
    "libre_gl",
    "hr",
    "calories_activity",
    "activity_intensity",
    "steps",
    "calories",
    "carbs",
    "protein",
    "fat",
    "fiber",
    "amount_consumed",
]

# Approximate METs for ordinal intensity levels, used only where a downstream
# feature needs a METs value; the intensity column itself stays untouched.
INTENSITY_TO_METS = {0: 1.0, 1: 1.8, 2: 3.5, 3: 6.0}

PARTICIPANT_RE = re.compile(r"CGMacros-(\d+)\.csv$", re.IGNORECASE)


def _column_map(columns: list[str]) -> dict[str, str]:
    """Map canonical names to the actual header present in this file."""
    by_lower = {c.strip().lower(): c for c in columns}
    mapping: dict[str, str] = {}
    for canonical, spellings in COLUMN_VARIANTS.items():
        for spelling in spellings:
            if spelling.lower() in by_lower:
                mapping[canonical] = by_lower[spelling.lower()]
                break
    return mapping


def harmonise_participant(df: pd.DataFrame) -> pd.DataFrame:
    """Map one raw participant frame onto the canonical schema."""
    mapping = _column_map(list(df.columns))
    missing = [c for c in REQUIRED_COLUMNS if c not in mapping]
    if missing:
        raise ValueError(f"Missing required columns {missing}; headers: {list(df.columns)}")

    out = pd.DataFrame(index=df.index)
    out["timestamp"] = pd.to_datetime(df[mapping["timestamp"]], errors="coerce")
    for canonical in NUMERIC_COLUMNS:
        if canonical in mapping:
            out[canonical] = pd.to_numeric(df[mapping[canonical]], errors="coerce")
        else:
            out[canonical] = np.nan
    if "mets_x10" in mapping:
        out["activity_mets"] = pd.to_numeric(df[mapping["mets_x10"]], errors="coerce") / 10.0
    else:
        out["activity_mets"] = np.nan
    out["activity_source"] = (
        "mets"
        if "mets_x10" in mapping
        else "intensity"
        if "activity_intensity" in mapping
        else "steps"
        if "steps" in mapping
        else "none"
    )
    for canonical in ["meal_type", "image_path"]:
        out[canonical] = df[mapping[canonical]] if canonical in mapping else np.nan
    return out


def discover_layout(raw_dir: Path | str) -> dict[str, Any]:
    """Find participant CSVs and bio.csv wherever the extracted zip put them."""
    root = Path(raw_dir)
    participants: dict[str, Path] = {}
    bio: Path | None = None
    for path in sorted(root.rglob("*.csv")):
        match = PARTICIPANT_RE.search(path.name)
        if match:
            participants[f"P{int(match.group(1)):03d}"] = path
        elif path.name.lower() == "bio.csv":
            bio = path
    if not participants:
        raise FileNotFoundError(f"No CGMacros participant CSVs found under {root}")
    if bio is None:
        raise FileNotFoundError(f"No bio.csv found under {root}")
    return {"participants": participants, "bio": bio}


def ingest(raw_dir: Path | str, processed_dir: Path | str) -> dict[str, Any]:
    """Harmonise every participant, write processed CSVs, return audit inputs."""
    layout = discover_layout(raw_dir)
    out_dir = Path(processed_dir)
    (out_dir / "cgmacros").mkdir(parents=True, exist_ok=True)

    patients = parse_patient_profiles(layout["bio"])
    patients.to_csv(out_dir / "patients.csv", index=False)

    frames: dict[str, pd.DataFrame] = {}
    stats: dict[str, dict[str, Any]] = {}
    for pid, path in sorted(layout["participants"].items()):
        raw = pd.read_csv(path, low_memory=False)
        frame = harmonise_participant(raw)
        invalid_ts = int(frame["timestamp"].isna().sum())
        frame = frame.dropna(subset=["timestamp"]).sort_values("timestamp")
        duplicates = int(frame.duplicated(subset=["timestamp"]).sum())
        frame = frame.drop_duplicates(subset=["timestamp"], keep="first")
        out_of_range = int(((frame["dexcom_gl"] < 20) | (frame["dexcom_gl"] > 600)).sum())
        frame.loc[(frame["dexcom_gl"] < 20) | (frame["dexcom_gl"] > 600), "dexcom_gl"] = np.nan
        frame.to_csv(out_dir / "cgmacros" / f"{pid}.csv", index=False)
        frames[pid] = frame
        stats[pid] = {
            "rows": len(frame),
            "invalid_timestamps": invalid_ts,
            "duplicate_timestamps": duplicates,
            "dexcom_out_of_range": out_of_range,
            "activity_source": str(frame["activity_source"].iloc[0]) if len(frame) else "none",
            "headers": list(raw.columns),
        }
        logger.info("%s: %d rows from %s", pid, len(frame), path.name)
    return {"patients": patients, "frames": frames, "stats": stats, "layout": layout}


def extract_meals(frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Meal events from harmonised frames, macros as logged (unscaled)."""
    meals = []
    for pid, frame in sorted(frames.items()):
        meal_rows = frame[
            frame["meal_type"].notna() & (frame["meal_type"].astype(str).str.strip() != "")
        ]
        prev_ts: pd.Timestamp | None = None
        for idx, (_, row) in enumerate(meal_rows.iterrows()):
            ts = row["timestamp"]
            meals.append(
                {
                    "meal_id": f"{pid}_M{idx + 1:03d}",
                    "patient_id": pid,
                    "ts_start": ts,
                    "meal_type": str(row["meal_type"]).strip().lower(),
                    "calories": row["calories"],
                    "carbs_g": row["carbs"],
                    "protein_g": row["protein"],
                    "fat_g": row["fat"],
                    "fiber_g": row["fiber"],
                    "amount_consumed": row["amount_consumed"],
                    "minutes_since_prev_meal": (
                        (ts - prev_ts).total_seconds() / 60.0 if prev_ts is not None else 720.0
                    ),
                }
            )
            prev_ts = ts
    return pd.DataFrame(meals)


def sensor_5min(frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """5-minute sensor grid per participant in the shape the sample builder eats.

    Glucose gaps up to 15 minutes are interpolated for feature continuity, but
    coverage for meal selection is computed separately from raw Dexcom
    presence, so interpolation never inflates a coverage claim.
    """
    parts = []
    for pid, frame in sorted(frames.items()):
        indexed = frame.set_index("timestamp").sort_index()
        mets = indexed["activity_mets"].copy()
        if mets.isna().all() and indexed["activity_intensity"].notna().any():
            mets = indexed["activity_intensity"].map(INTENSITY_TO_METS)
        grid = (
            pd.DataFrame(
                {
                    "glucose": indexed["dexcom_gl"],
                    "glucose_libre": indexed["libre_gl"],
                    "hr": indexed["hr"],
                    "mets": mets,
                    "cal_activity": indexed["calories_activity"],
                }
            )
            .resample("5min")
            .first()
        )
        raw_missing = grid["glucose"].isna()
        grid["glucose"] = grid["glucose"].interpolate(
            method="time", limit=3, limit_direction="forward"
        )
        grid["glucose_missing"] = grid["glucose"].isna()
        grid["glucose_interpolated"] = raw_missing & grid["glucose"].notna()
        grid["dexcom_observed"] = ~raw_missing
        grid["hr_missing"] = grid["hr"].isna()
        grid["mets_missing"] = grid["mets"].isna()
        grid["patient_id"] = pid
        parts.append(grid.reset_index().rename(columns={"timestamp": "ts"}))
    return pd.concat(parts, ignore_index=True)


def meal_coverage(sensor: pd.DataFrame, meals: pd.DataFrame) -> pd.DataFrame:
    """Per-meal isolation and raw Dexcom coverage on the 5-minute grid."""
    sensor = sensor.sort_values("ts")
    observed = {
        pid: grp.set_index("ts")["dexcom_observed"] for pid, grp in sensor.groupby("patient_id")
    }
    rows = []
    meals = meals.sort_values(["patient_id", "ts_start"]).reset_index(drop=True)
    for idx, meal in meals.iterrows():
        pid, t0 = meal["patient_id"], pd.Timestamp(meal["ts_start"]).floor("5min")
        same = meals[meals["patient_id"] == pid]
        later = same[same["ts_start"] > meal["ts_start"]]
        next_ts = later["ts_start"].iloc[0] if len(later) else None
        isolated = next_ts is None or next_ts > meal["ts_start"] + pd.Timedelta(minutes=180)
        series = observed.get(pid)
        if series is None:
            pre_cov = win_cov = 0.0
        else:
            pre = series[(series.index > t0 - pd.Timedelta(minutes=60)) & (series.index <= t0)]
            win = series[(series.index > t0) & (series.index <= t0 + pd.Timedelta(minutes=180))]
            pre_cov = float(pre.sum()) / 12.0
            win_cov = float(win.sum()) / 36.0
        rows.append(
            {
                "meal_id": meal["meal_id"],
                "patient_id": pid,
                "ts_start": meal["ts_start"],
                "t0_grid": t0,
                "carbs_g": meal["carbs_g"],
                "isolated": bool(isolated),
                "pre_coverage": pre_cov,
                "window_coverage": win_cov,
            }
        )
    return pd.DataFrame(rows)


def select_isolated_meals(
    meals: pd.DataFrame, coverage: pd.DataFrame, threshold: float = 0.8
) -> pd.DataFrame:
    """Meals passing isolation, coverage, and carbs rules at a threshold."""
    keep = coverage[
        coverage["isolated"]
        & (coverage["pre_coverage"] >= threshold)
        & (coverage["window_coverage"] >= threshold)
        & (coverage["carbs_g"] > 0)
    ]
    selected = meals[meals["meal_id"].isin(keep["meal_id"])].copy()
    selected = selected.merge(keep[["meal_id", "t0_grid"]], on="meal_id", how="left")
    selected["ts_start"] = selected["t0_grid"]
    return selected.drop(columns=["t0_grid"])


def build_cgmacros_samples(
    patients: pd.DataFrame, meals: pd.DataFrame, sensor: pd.DataFrame, threshold: float = 0.8
) -> list[dict[str, Any]]:
    """Isolated-meal samples in the existing sample format."""
    coverage = meal_coverage(sensor, meals)
    selected = select_isolated_meals(meals, coverage, threshold)
    logger.info("Isolated meals at %.0f%% coverage: %d", threshold * 100, len(selected))
    samples = build_samples_for_cohort(
        patients, selected, sensor, min_history_fraction=threshold, min_target_fraction=threshold
    )
    amount = dict(zip(meals["meal_id"], meals["amount_consumed"]))
    for sample in samples:
        value = amount.get(sample["meal_id"])
        sample["amount_consumed"] = None if value is None or pd.isna(value) else float(value)
        sample["source"] = "cgmacros"
    return samples


def save_samples(samples: list[dict[str, Any]], path: Path | str) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(samples, f)
    logger.info("Saved %d samples to %s", len(samples), path)
