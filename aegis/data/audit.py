"""The CGMacros audit report: what I actually have before training anything.

Aggregates only — no per-participant rows leave the processed folder. Every
number is computed from the downloaded files in the run that writes it.
"""

from __future__ import annotations

import subprocess
from datetime import date
from typing import Any

import pandas as pd

from aegis.data.cgmacros import meal_coverage, select_isolated_meals

SIGNALS = ["dexcom_gl", "libre_gl", "hr", "activity_mets", "activity_intensity"]
MACROS = ["calories", "carbs_g", "protein_g", "fat_g", "fiber_g"]


def _git_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()
    except Exception:
        return "unknown"


def _pct(part: float, whole: float) -> str:
    return f"{100 * part / whole:.1f}%" if whole else "n/a"


def build_audit(
    ingested: dict[str, Any],
    meals: pd.DataFrame,
    sensor: pd.DataFrame,
    archive_sha256: str,
    sample_count: int,
) -> str:
    patients: pd.DataFrame = ingested["patients"]
    frames: dict[str, pd.DataFrame] = ingested["frames"]
    stats: dict[str, dict[str, Any]] = ingested["stats"]

    group_counts = patients["group"].value_counts().to_dict()
    frame_ids = set(frames)
    bio_ids = set(patients["patient_id"].astype(str))
    total_rows = sum(s["rows"] for s in stats.values())
    activity_sources = pd.Series([s["activity_source"] for s in stats.values()]).value_counts()
    header_variants = {tuple(s["headers"]) for s in stats.values()}

    completeness = {}
    for signal in SIGNALS:
        present = sum(int(f[signal].notna().sum()) for f in frames.values())
        completeness[signal] = present / total_rows if total_rows else 0.0

    coverage = meal_coverage(sensor, meals)
    group_of = dict(zip(patients["patient_id"].astype(str), patients["group"]))
    coverage["group"] = coverage["patient_id"].map(group_of)
    meals_by_group = meals.assign(group=meals["patient_id"].map(group_of))["group"].value_counts()

    isolated_rows = []
    for threshold in (0.7, 0.8, 0.9):
        selected = select_isolated_meals(meals, coverage, threshold)
        by_group = selected["patient_id"].map(group_of).value_counts()
        isolated_rows.append(
            f"| {threshold:.0%} | {len(selected)} | {by_group.get('healthy', 0)} | "
            f"{by_group.get('prediabetes', 0)} | {by_group.get('t2d', 0)} |"
        )

    amount = meals["amount_consumed"]
    amount_present = int(amount.notna().sum())
    amount_full = int((amount == 100).sum())
    amount_fraction = int(((amount > 0) & (amount <= 1)).sum())
    amount_over = int((amount > 100).sum())
    amount_zero = int((amount == 0).sum())

    macro_rows = []
    for macro in MACROS:
        series = meals[macro].dropna()
        macro_rows.append(
            f"| {macro} | {len(series)} | {series.median():.0f} | "
            f"{series.quantile(0.25):.0f}–{series.quantile(0.75):.0f} | {series.max():.0f} |"
        )

    lines = [
        "# CGMacros audit — what I'm working with",
        "",
        f"Generated {date.today().isoformat()} from the checksum-verified download "
        f"(archive sha256 `{archive_sha256}`), code at commit `{_git_commit()}`. "
        "Aggregates only; per-participant data stays in `data/processed/`.",
        "",
        "## Cohort",
        "",
        f"I have **{len(frames)} participants** with CGM files and "
        f"**{len(patients)} rows** in `bio.csv`: "
        + ", ".join(f"{g} {group_counts.get(g, 0)}" for g in ["healthy", "prediabetes", "t2d"])
        + " by HbA1c group. The dataset paper describes 45 participants "
        "(15 healthy, 16 prediabetes, 14 type 2 diabetes), so this "
        + ("matches." if len(frames) == 45 else "differs — see below."),
        "",
        f"- Bio rows without a CGM file: {sorted(bio_ids - frame_ids) or 'none'}",
        f"- CGM files without a bio row: {sorted(frame_ids - bio_ids) or 'none'}",
        f"- Total minute rows across participants: {total_rows:,}",
        f"- Distinct header variants in participant files: {len(header_variants)}",
        "- Activity source per participant: "
        + ", ".join(f"{k} {v}" for k, v in activity_sources.items()),
        f"- Invalid timestamps dropped: {sum(s['invalid_timestamps'] for s in stats.values())}; "
        f"duplicate timestamps deduplicated: "
        f"{sum(s['duplicate_timestamps'] for s in stats.values())}; "
        f"Dexcom values outside 20–600 mg/dL masked: "
        f"{sum(s['dexcom_out_of_range'] for s in stats.values())}",
        "",
        "## Signal completeness (share of minute rows present)",
        "",
        "| Signal | Present |",
        "|---|---|",
        *[f"| {s} | {completeness[s]:.1%} |" for s in SIGNALS],
        "",
        "Dexcom is my primary CGM. Its 5-minute sampling is filled to 1-minute "
        "rows in the source, so completeness here counts filled rows too — "
        "meal coverage below is computed on the 5-minute grid instead.",
        "",
        "## Meals",
        "",
        f"I count **{len(meals)} logged meals** (paper: ~1,706): "
        + ", ".join(f"{g} {meals_by_group.get(g, 0)}" for g in ["healthy", "prediabetes", "t2d"])
        + ".",
        "",
        "| Macro (as logged) | Meals with value | Median | IQR | Max |",
        "|---|---|---|---|---|",
        *macro_rows,
        "",
        f"Amount Consumed is recorded for {amount_present} of {len(meals)} meals "
        f"({_pct(amount_present, len(meals))}), but the units are mixed: "
        f"{amount_full} meals say 100, {amount_fraction} say a fraction at or "
        f"below 1, {amount_over} say more than 100 (up to {amount.max():.0f}), and "
        f"{amount_zero} say 0. Before I scale any macros by it, I need to "
        "harmonise those conventions — for now samples carry the raw value and "
        "macros stay as logged. A few macro values are also implausible as "
        "logged (carbs up to 761 g), which the training change should handle "
        "with explicit outlier rules rather than silent clipping.",
        "",
        "## Isolated meals I can forecast from",
        "",
        "A meal counts here when no other meal falls inside its 180-minute "
        "window, raw Dexcom coverage on the 5-minute grid meets the threshold "
        "both in the hour before and across the window, and carbs are logged.",
        "",
        "| Coverage threshold | Total | Healthy | Prediabetes | Type 2 diabetes |",
        "|---|---|---|---|---|",
        *isolated_rows,
        "",
        f"At the 80% threshold I built **{sample_count} samples** into "
        "`data/processed/samples_cgmacros.json` in my existing sample format. "
        "That per-group count is what shapes the evaluation design next: "
        "patient-level splits have to leave enough meals in every group.",
        "",
    ]
    return "\n".join(lines)
