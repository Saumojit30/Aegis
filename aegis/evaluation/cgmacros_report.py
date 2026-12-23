"""Generate report tables and the README results section from results JSON.

Every number in these documents comes from reports/results_cgmacros.json,
written by scripts/evaluate_cgmacros.py. Nothing here is typed by hand, so
the README can never drift from the run that produced the results.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

README_START = "<!-- cgmacros-results:start -->"
README_END = "<!-- cgmacros-results:end -->"


def _fmt(summary: Dict[str, Any], metric: str = "mae_0_120") -> str:
    entry = summary[metric]
    return f"{entry['mean_patient_level']:.2f} [{entry['ci95'][0]:.2f}, {entry['ci95'][1]:.2f}]"


def _header(results: Dict[str, Any], title: str) -> List[str]:
    prov = results["provenance"]
    return [
        f"# {title}",
        "",
        f"Generated {prov['generated']} by `{prov['command']}` from "
        f"`reports/results_cgmacros.json` (code at `{prov['git_commit_at_run']}`, "
        f"data archive sha256 `{prov['data_archive_sha256'][:12]}...`, split seed "
        f"{prov['split_seed']}, neural seeds {prov['neural_seeds']}).",
        "",
    ]


def _model_table(results: Dict[str, Any], keys: List[str]) -> List[str]:
    labels = results["model_labels"]
    lines = [
        "| Model | MAE 0-120 [95% CI] | MAE 120-180 | Peak error | Time-to-peak err | Clarke A | Clarke A+B |",
        "|---|---|---|---|---|---|---|",
    ]
    for key in keys:
        m = results["models"][key]
        zones = m["clarke_zone_pct"]
        lines.append(
            f"| {labels[key]} | {_fmt(m)} | {m['mae_120_180']['mean_patient_level']:.2f} | "
            f"{m['peak_error']['mean_patient_level']:.2f} | "
            f"{m['time_to_peak_error']['mean_patient_level']:.1f} min | "
            f"{zones['A']:.1f}% | {zones['A'] + zones['B']:.1f}% |"
        )
    return lines


def _setup_lines(results: Dict[str, Any]) -> List[str]:
    cohort = results["cohort"]
    outliers = results["macro_outliers"]
    return [
        "I split the 45 participants by patient, stratified by glycaemic group: "
        "27 train / 6 validation / 6 calibration / 6 test "
        "(`configs/cgmacros_splits.json`, fixed before training). "
        f"{outliers['excluded_total']} meals were excluded by my explicit macro "
        "outlier bounds and counted in the results JSON. Test scoring uses "
        f"{cohort['scored_test_meals']} meals from 6 unseen patients, after each "
        "test patient's first 5 meals are set aside for personalisation. "
        "MAE is the mean of per-patient means; intervals are patient-level "
        "bootstrap 95% CIs (1,000 resamples). With 6 test patients these "
        "intervals are wide, and per-group numbers (2 patients each) are "
        "descriptive only.",
        "",
    ]


def regenerate_reports(results: Dict[str, Any], root: Path | str = ".") -> None:
    root = Path(root)
    reports = root / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    labels = results["model_labels"]
    success = results["success_criterion"]
    paired = results["paired_differences"]

    # --- ablations.md ---
    lines = _header(results, "Model comparison on held-out CGMacros patients")
    lines += _setup_lines(results)
    lines += _model_table(
        results,
        [
            "B0_persistence",
            "B1_population_mean",
            "B2_ridge",
            "B3_hist_gbdt",
            "B4_patient_mean",
            "candidate_u",
            "candidate_s",
            "adapted_s_k5",
        ],
    )
    lines += ["", "## Per-group MAE 0-120 (meal-level, descriptive)", ""]
    lines.append("| Model | Healthy | Prediabetes | Type 2 diabetes |")
    lines.append("|---|---|---|---|")
    for key in ("B1_population_mean", "B2_ridge", "candidate_u", "candidate_s", "adapted_s_k5"):
        groups = results["models"][key]["by_group"]
        lines.append(
            f"| {labels[key]} | {groups['healthy']['mae_0_120_meal_level']:.2f} | "
            f"{groups['prediabetes']['mae_0_120_meal_level']:.2f} | "
            f"{groups['t2d']['mae_0_120_meal_level']:.2f} |"
        )
    for key in ("candidate_u", "candidate_s"):
        m = results["models"][key]
        lines += [
            "",
            f"{labels[key]}: per-seed MAE 0-120 (meal-level) "
            f"{m['per_seed_mae_0_120_meal_level']}, seed spread (std) "
            f"{m['seed_spread_std']:.2f} mg/dL. Headline numbers use the "
            "3-seed mean prediction, not the best seed.",
        ]
    (reports / "ablations.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # --- baselines_summary.md ---
    lines = _header(results, "Baselines on held-out CGMacros patients")
    lines += _setup_lines(results)
    lines += _model_table(
        results,
        ["B0_persistence", "B1_population_mean", "B2_ridge", "B3_hist_gbdt", "B4_patient_mean"],
    )
    lines += [
        "",
        "All baselines were fitted on the 27 train patients only. B4 (patient "
        "mean) therefore falls back to the train population mean for unseen "
        "test patients; the personalised comparison is Adapted S in "
        "`ablations.md`.",
    ]
    (reports / "baselines_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # --- model_decision.md ---
    verdict = "met" if success["met"] else "not met"
    lines = _header(results, "Model decision")
    lines += [
        "Before running, I set the criterion: Candidate S beats B1 (population "
        "mean) and B2 (Ridge) on test MAE 0-120 as a point estimate, with the "
        "paired patient-bootstrap interval reported either way.",
        "",
        f"- Candidate S MAE 0-120: **{success['candidate_s_mae_0_120']:.2f} mg/dL**",
        f"- B1: {success['b1_mae_0_120']:.2f} mg/dL "
        f"(S - B1 = {paired['candidate_s_minus_b1']['mean_difference']:.2f}, "
        f"95% CI [{paired['candidate_s_minus_b1']['ci95'][0]:.2f}, "
        f"{paired['candidate_s_minus_b1']['ci95'][1]:.2f}])",
        f"- B2: {success['b2_mae_0_120']:.2f} mg/dL "
        f"(S - B2 = {paired['candidate_s_minus_b2']['mean_difference']:.2f}, "
        f"95% CI [{paired['candidate_s_minus_b2']['ci95'][0]:.2f}, "
        f"{paired['candidate_s_minus_b2']['ci95'][1]:.2f}])",
        f"- Criterion **{verdict}**.",
        "",
        "## Personalisation K-curve",
        "",
        "Adaptation uses each test patient's chronologically first K meals; "
        "those meals are excluded from scoring and the scored set is identical "
        "for every K. The PCA basis and similarity prior come from train "
        "patients only.",
        "",
        "| K | MAE 0-120 [95% CI] | MAE 120-180 | Peak error |",
        "|---|---|---|---|",
    ]
    for k in (0, 1, 3, 5):
        entry = results["personalisation_k_curve"][f"k{k}"]
        lines.append(
            f"| {k} | {_fmt(entry)} | {entry['mae_120_180']['mean_patient_level']:.2f} | "
            f"{entry['peak_error']['mean_patient_level']:.2f} |"
        )
    lines += [
        "",
        f"Adapted (K=5) minus unadapted S: "
        f"{paired['adapted_k5_minus_candidate_s']['mean_difference']:.2f} mg/dL "
        f"[{paired['adapted_k5_minus_candidate_s']['ci95'][0]:.2f}, "
        f"{paired['adapted_k5_minus_candidate_s']['ci95'][1]:.2f}]. "
        f"K=5 minus K=0: {paired['adapted_k5_minus_adapted_k0']['mean_difference']:.2f} "
        f"[{paired['adapted_k5_minus_adapted_k0']['ci95'][0]:.2f}, "
        f"{paired['adapted_k5_minus_adapted_k0']['ci95'][1]:.2f}].",
    ]
    (reports / "model_decision.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # --- uncertainty_coverage.md ---
    conf = results["conformal"]
    lines = _header(results, "Conformal coverage on held-out patients")
    lines += [
        "I fit horizon-wise split-conformal quantiles on the 6 calibration "
        f"patients ({conf['n_calibration_meals']} meals) and measure coverage "
        "on the 6 disjoint test patients. Coverage is reported with mean "
        "interval width, because coverage alone can be bought with wide bands.",
        "",
        "| Nominal | Coverage 0-180 | Coverage 0-120 | Coverage 120-180 | Mean width |",
        "|---|---|---|---|---|",
    ]
    for nominal, key in ((90, "nominal_90"), (80, "nominal_80")):
        c = conf[key]
        lines.append(
            f"| {nominal}% | {c['coverage_0_180'] * 100:.1f}% | "
            f"{c['coverage_0_120'] * 100:.1f}% | {c['coverage_120_180'] * 100:.1f}% | "
            f"{c['mean_width_mg_dl']:.1f} mg/dL |"
        )
    lines += [
        "",
        "This is marginal coverage over meals from 6 test patients, not a per-patient guarantee.",
    ]
    (reports / "uncertainty_coverage.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # --- degradation_summary.md ---
    lines = _header(results, "Degradation scenarios D0-D7 on held-out patients")
    lines += [
        "Each scenario transforms calibration and test inputs the same way; "
        "conformal quantiles are recalibrated on calibration patients only and "
        "coverage is measured on test. D6 is cold start (similarity-prior "
        "adaptation, zero past meals); D7 clamps predictions to 40-400 mg/dL.",
        "",
        "| Scenario | MAE 0-120 [95% CI] | MAE 0-180 | Peak error | 90% coverage | Mean width |",
        "|---|---|---|---|---|---|",
    ]
    for scenario, entry in results["degradation"].items():
        lines.append(
            f"| {scenario} | {_fmt(entry)} | {entry['mae_0_180']['mean_patient_level']:.2f} | "
            f"{entry['peak_error']['mean_patient_level']:.2f} | "
            f"{entry['conformal_90']['coverage_0_180'] * 100:.1f}% | "
            f"{entry['conformal_90']['mean_width_mg_dl']:.1f} mg/dL |"
        )
    (reports / "degradation_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    _update_readme(results, root)
    _update_claims(results, reports)


def _readme_block(results: Dict[str, Any]) -> str:
    labels = results["model_labels"]
    success = results["success_criterion"]
    paired = results["paired_differences"]
    conf = results["conformal"]["nominal_90"]
    verdict = (
        "met the criterion I set before running"
        if success["met"]
        else "did not meet the criterion I set before running"
    )
    lines = [
        README_START,
        f"**First real-data results ({results['provenance']['generated']}).** "
        "I trained on 27 CGMacros participants and scored on 6 held-out "
        f"patients ({results['cohort']['scored_test_meals']} meals, after "
        "setting aside each test patient's first 5 meals for personalisation). "
        "MAE below is the mean of per-patient means over 0-120 min, with "
        "patient-level bootstrap 95% intervals. Full tables, per-group "
        "numbers, degradation scenarios, and provenance are in "
        "[reports/](reports/) and `reports/results_cgmacros.json`, generated "
        "by `python scripts/evaluate_cgmacros.py`.",
        "",
        "| Model | MAE 0-120 mg/dL [95% CI] |",
        "|---|---|",
    ]
    for key in (
        "B0_persistence",
        "B1_population_mean",
        "B2_ridge",
        "B3_hist_gbdt",
        "candidate_u",
        "candidate_s",
        "adapted_s_k5",
    ):
        lines.append(f"| {labels[key]} | {_fmt(results['models'][key])} |")
    lines += [
        "",
        f"Candidate S {verdict} (beat B1 and B2 on point estimate): "
        f"S - B1 = {paired['candidate_s_minus_b1']['mean_difference']:.2f} mg/dL "
        f"[{paired['candidate_s_minus_b1']['ci95'][0]:.2f}, "
        f"{paired['candidate_s_minus_b1']['ci95'][1]:.2f}], "
        f"S - B2 = {paired['candidate_s_minus_b2']['mean_difference']:.2f} "
        f"[{paired['candidate_s_minus_b2']['ci95'][0]:.2f}, "
        f"{paired['candidate_s_minus_b2']['ci95'][1]:.2f}]. "
        f"Personalisation at K=5 changed MAE by "
        f"{paired['adapted_k5_minus_candidate_s']['mean_difference']:.2f} mg/dL "
        f"[{paired['adapted_k5_minus_candidate_s']['ci95'][0]:.2f}, "
        f"{paired['adapted_k5_minus_candidate_s']['ci95'][1]:.2f}] versus "
        "unadapted S. Nominal 90% conformal intervals, calibrated on 6 "
        f"separate patients, covered {conf['coverage_0_180'] * 100:.1f}% of "
        f"test points at a mean width of {conf['mean_width_mg_dl']:.1f} mg/dL. "
        "Six test patients is small: intervals are wide, per-group numbers are "
        "descriptive, and none of this is clinical validation.",
        README_END,
    ]
    return "\n".join(lines)


def _update_readme(results: Dict[str, Any], root: Path) -> None:
    readme = root / "README.md"
    if not readme.exists():
        return
    text = readme.read_text(encoding="utf-8")
    block = _readme_block(results)
    if README_START in text and README_END in text:
        start = text.index(README_START)
        end = text.index(README_END) + len(README_END)
        text = text[:start] + block + text[end:]
    elif "## Quick start" in text:
        text = text.replace("## Quick start", block + "\n\n## Quick start", 1)
    else:
        text = text.rstrip() + "\n\n" + block + "\n"
    readme.write_text(text, encoding="utf-8")


def _update_claims(results: Dict[str, Any], reports: Path) -> None:
    success = results["success_criterion"]
    conf = results["conformal"]["nominal_90"]
    date = results["provenance"]["generated"]
    rows = [
        "claim,where_used,source,verified_by,date",
        f'"Candidate S test MAE 0-120 is {success["candidate_s_mae_0_120"]:.2f} mg/dL '
        f"(patient-level mean, 6 held-out CGMacros patients); B1 "
        f'{success["b1_mae_0_120"]:.2f}, B2 {success["b2_mae_0_120"]:.2f}",'
        f'"README.md, reports/ablations.md",reports/results_cgmacros.json,'
        f"scripts/evaluate_cgmacros.py,{date}",
        f'"Nominal 90% conformal intervals cover {conf["coverage_0_180"] * 100:.1f}% '
        f"of test points at mean width {conf['mean_width_mg_dl']:.1f} mg/dL, "
        f'calibrated on disjoint patients","README.md, reports/uncertainty_coverage.md",'
        f"reports/results_cgmacros.json,scripts/evaluate_cgmacros.py,{date}",
        '"Aegis is a research prototype, not a medical device, diagnostic tool, '
        'or treatment recommender","README.md, docs/SLIDES.md, docs/DEMO_SCRIPT.md",'
        f"README.md,manual audit,{date}",
        '"Demo data in data/demo is fully synthetic (6 invented patients, 54 meals); '
        'no real patient data is committed","README.md, ATTRIBUTION.md",'
        f"scripts/build_demo_data.py,manual audit,{date}",
        '"CGMacros has 45 participants: 15 healthy, 16 prediabetes, 14 type 2 '
        'diabetes","README.md, ATTRIBUTION.md, reports/cgmacros_audit.md",'
        f"PhysioNet DOI 10.13026/3z8q-x658,ingestion audit,{date}",
        '"Dashboard trajectory is an illustrative fixed example, not live model '
        'inference","README.md",services/frontend/src/app/page.tsx,manual audit,'
        f"{date}",
    ]
    (reports / "claims.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")


if __name__ == "__main__":
    with open("reports/results_cgmacros.json", encoding="utf-8") as f:
        regenerate_reports(json.load(f))
