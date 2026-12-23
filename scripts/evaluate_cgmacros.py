"""Train and evaluate Aegis on real CGMacros patients, one reproducible run.

Protocol: openspec/changes/cgmacros-training-evaluation. Fixed stratified
patient split (configs/cgmacros_splits.json), baselines and candidates
fitted on train patients only, early stopping on validation, conformal
quantiles from calibration patients, test patients scored once. Writes
reports/results_cgmacros.json and regenerates the report tables and the
README results section from it.

Usage: python scripts/evaluate_cgmacros.py
"""

from __future__ import annotations

import argparse
import json
import logging
import random
import subprocess
import time
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import torch

from aegis.degradation.scenarios import ALL_SCENARIOS, DegradationScenario, apply_degradation
from aegis.evaluation.cgmacros import (
    ADAPTATION_KS,
    adaptation_partition,
    coverage_and_width,
    filter_macro_outliers,
    load_splits,
    paired_difference_ci,
    per_meal_metrics,
    samples_for_split,
    summarise_rows,
)
from aegis.evaluation.cgmacros_report import regenerate_reports
from aegis.models.baselines import (
    BaselineGbdtB3,
    BaselinePatientMeanB4,
    BaselinePopulationMeanB1,
    BaselineRidgeB2,
)
from aegis.models.gru_fusion import UnstructuredForecasterU
from aegis.models.meal_head import StructuredMealForecasterS
from aegis.personalisation.adapt import adapt_prediction_with_prior
from aegis.personalisation.basis import ResidualBasis
from aegis.personalisation.similarity import compute_patient_similarity_prior
from aegis.training.train import train_model
from aegis.uncertainty.conformal import fit_conformal_quantiles

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("aegis.cgmacros_eval")

SEEDS = [42, 43, 44]
DATA_CHECKSUM = "05c8b0e6f1a2757050aced55ce4bf6ab2ac9b30f2fd8ca193056812d9c621d4d"
MODEL_LABELS = {
    "B0_persistence": "B0 persistence",
    "B1_population_mean": "B1 population mean",
    "B2_ridge": "B2 Ridge",
    "B3_hist_gbdt": "B3 HistGradientBoosting",
    "B4_patient_mean": "B4 patient mean (population fallback for unseen patients)",
    "candidate_u": "Candidate U (unstructured head, 3-seed mean)",
    "candidate_s": "Candidate S (dual-gamma head, 3-seed mean)",
    "adapted_s_k5": "Adapted S (K=5 personalisation)",
}


def predict_neural(models: List[torch.nn.Module], samples: List[Dict[str, Any]]) -> np.ndarray:
    """Seed-averaged delta predictions [N, 36] for a list of samples."""
    if not samples:
        return np.zeros((0, 36), dtype=np.float32)
    seq = torch.tensor(np.array([s["seq"] for s in samples]), dtype=torch.float32)
    static = torch.tensor(np.array([s["static"] for s in samples]), dtype=torch.float32)
    meal = torch.tensor(np.array([s["meal"] for s in samples]), dtype=torch.float32)
    anchor = torch.tensor(np.array([s["anchor"] for s in samples]), dtype=torch.float32)
    preds = []
    for model in models:
        model.eval()
        chunks = []
        with torch.no_grad():
            for start in range(0, len(samples), 256):
                out = model(
                    seq[start : start + 256],
                    static[start : start + 256],
                    meal[start : start + 256],
                    anchor[start : start + 256],
                )
                if isinstance(out, tuple):
                    out = out[0]
                chunks.append(out.numpy())
        preds.append(np.concatenate(chunks, axis=0))
    return np.mean(preds, axis=0).astype(np.float32)


def predict_neural_arrays(
    models: List[torch.nn.Module],
    seq: np.ndarray,
    static: np.ndarray,
    meal: np.ndarray,
    anchor: np.ndarray,
) -> np.ndarray:
    """Seed-averaged predictions from raw feature arrays (degradation path)."""
    tensors = [
        torch.tensor(np.asarray(a), dtype=torch.float32) for a in (seq, static, meal, anchor)
    ]
    preds = []
    for model in models:
        model.eval()
        with torch.no_grad():
            out = model(*tensors)
        if isinstance(out, tuple):
            out = out[0]
        preds.append(out.numpy())
    return np.mean(preds, axis=0).astype(np.float32)


def feature_arrays(samples: List[Dict[str, Any]]):
    return (
        np.array([s["seq"] for s in samples], dtype=np.float32),
        np.array([s["static"] for s in samples], dtype=np.float32),
        np.array([s["meal"] for s in samples], dtype=np.float32),
        np.array([s["anchor"] for s in samples], dtype=np.float32),
    )


def train_neural(
    kind: str, train_samples: List[Dict[str, Any]], val_samples: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """Train one candidate across the fixed seeds; early stop on validation."""
    models, histories = [], []
    for seed in SEEDS:
        random.seed(seed)
        np.random.seed(seed)
        torch.manual_seed(seed)
        model: torch.nn.Module = (
            StructuredMealForecasterS(dropout=0.2)
            if kind == "s"
            else UnstructuredForecasterU(dropout=0.2)
        )
        model, history = train_model(
            model, train_samples, val_samples, batch_size=16, max_epochs=50, lr=0.001, patience=10
        )
        models.append(model)
        histories.append(
            {
                "seed": seed,
                "epochs_run": len(history["val_loss"]),
                "best_val_loss": round(float(min(history["val_loss"])), 4),
            }
        )
        logger.info(
            "Candidate %s seed %d: %d epochs, best val loss %.4f",
            kind.upper(),
            seed,
            histories[-1]["epochs_run"],
            histories[-1]["best_val_loss"],
        )
    return {"models": models, "histories": histories}


def adapted_predictions(
    base_preds: np.ndarray,
    scored: List[Dict[str, Any]],
    adaptation: Dict[str, List[Dict[str, Any]]],
    adaptation_preds: Dict[str, np.ndarray],
    basis: ResidualBasis,
    priors: Dict[str, np.ndarray],
    k: int,
) -> np.ndarray:
    """Adapt scored-meal predictions using each patient's first K meals."""
    out = np.zeros_like(base_preds)
    for i, sample in enumerate(scored):
        pid = sample["patient_id"]
        past = []
        for adapt_sample, adapt_pred in zip(adaptation[pid][:k], adaptation_preds[pid][:k]):
            past.append(np.asarray(adapt_sample["target_deltas"], dtype=np.float32) - adapt_pred)
        out[i] = adapt_prediction_with_prior(
            base_preds[i], basis, past_residuals=past, prior_alpha=priors[pid]
        )
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", default="data/processed/samples_cgmacros.json")
    parser.add_argument("--splits", default="configs/cgmacros_splits.json")
    parser.add_argument("--results", default="reports/results_cgmacros.json")
    args = parser.parse_args()
    started = time.time()

    split_data = load_splits(args.splits)  # raises on any patient overlap
    with open(args.samples, encoding="utf-8") as f:
        all_samples = json.load(f)
    samples, outlier_report = filter_macro_outliers(all_samples)
    logger.info(
        "Samples: %d total, %d excluded by macro outlier rule, %d kept",
        len(all_samples),
        outlier_report["excluded_total"],
        len(samples),
    )

    by_split = {name: samples_for_split(samples, split_data, name) for name in split_data["splits"]}
    excluded_by_split = {}
    for name, pids in split_data["splits"].items():
        raw = [s for s in all_samples if s["patient_id"] in set(pids)]
        excluded_by_split[name] = len(raw) - len(by_split[name])
    outlier_report["excluded_by_split"] = excluded_by_split

    train_s, val_s, cal_s, test_s = (
        by_split["train"],
        by_split["validation"],
        by_split["calibration"],
        by_split["test"],
    )
    adaptation, scored = adaptation_partition(test_s)
    logger.info(
        "Meals train/val/cal/test=%d/%d/%d/%d, scored test meals=%d",
        len(train_s),
        len(val_s),
        len(cal_s),
        len(test_s),
        len(scored),
    )

    predictions: Dict[str, np.ndarray] = {}
    predictions["B0_persistence"] = np.zeros((len(scored), 36), dtype=np.float32)
    predictions["B1_population_mean"] = BaselinePopulationMeanB1().fit(train_s).predict(scored)
    predictions["B2_ridge"] = BaselineRidgeB2(alpha=1.0).fit(train_s).predict(scored)
    predictions["B3_hist_gbdt"] = (
        BaselineGbdtB3(max_iter=50, random_state=42).fit(train_s).predict(scored)
    )
    # B4 fitted on train patients only: test patients are unseen, so this is
    # the population-mean fallback by design (noted in the report).
    predictions["B4_patient_mean"] = BaselinePatientMeanB4().fit(train_s).predict(scored)

    trained: Dict[str, Dict[str, Any]] = {}
    per_seed_mae: Dict[str, List[float]] = {}
    for kind, key in (("u", "candidate_u"), ("s", "candidate_s")):
        trained[key] = train_neural(kind, train_s, val_s)
        predictions[key] = predict_neural(trained[key]["models"], scored)
        per_seed_mae[key] = []
        for model in trained[key]["models"]:
            rows = per_meal_metrics(scored, predict_neural([model], scored))
            per_seed_mae[key].append(round(float(np.mean([r["mae_0_120"] for r in rows])), 3))

    # Personalisation: basis and similarity references from train patients only.
    s_models = trained["candidate_s"]["models"]
    train_pred = predict_neural(s_models, train_s)
    train_residuals = np.array([s["target_deltas"] for s in train_s], dtype=np.float32) - train_pred
    basis = ResidualBasis(n_components=3).fit(train_residuals)
    ref_static: Dict[str, np.ndarray] = {}
    ref_residuals: Dict[str, List[np.ndarray]] = defaultdict(list)
    for sample, residual in zip(train_s, train_residuals):
        ref_static[sample["patient_id"]] = np.asarray(sample["static"], dtype=np.float32)
        ref_residuals[sample["patient_id"]].append(residual)
    ref_alphas = {
        pid: np.mean([basis.transform(r) for r in residuals], axis=0)
        for pid, residuals in ref_residuals.items()
    }

    def prior_for(sample: Dict[str, Any]) -> np.ndarray:
        prior, _ = compute_patient_similarity_prior(
            sample["patient_id"],
            np.asarray(sample["static"], dtype=np.float32),
            ref_static,
            ref_alphas,
        )
        return prior

    test_priors = {pid: prior_for(adaptation[pid][0]) for pid in adaptation if adaptation[pid]}
    adaptation_preds = {pid: predict_neural(s_models, meals) for pid, meals in adaptation.items()}
    k_curve: Dict[str, Any] = {}
    adapted_rows: Dict[int, List[Dict[str, Any]]] = {}
    for k in ADAPTATION_KS:
        preds_k = adapted_predictions(
            predictions["candidate_s"], scored, adaptation, adaptation_preds, basis, test_priors, k
        )
        adapted_rows[k] = per_meal_metrics(scored, preds_k)
        k_curve[f"k{k}"] = summarise_rows(adapted_rows[k])
        if k == 5:
            predictions["adapted_s_k5"] = preds_k

    rows = {key: per_meal_metrics(scored, pred) for key, pred in predictions.items()}
    models_summary = {key: summarise_rows(r) for key, r in rows.items()}
    for key in ("candidate_u", "candidate_s"):
        models_summary[key]["per_seed_mae_0_120_meal_level"] = per_seed_mae[key]
        models_summary[key]["seed_spread_std"] = round(float(np.std(per_seed_mae[key])), 3)
        models_summary[key]["training"] = trained[key]["histories"]

    paired = {
        "candidate_s_minus_b1": paired_difference_ci(
            rows["candidate_s"], rows["B1_population_mean"]
        ),
        "candidate_s_minus_b2": paired_difference_ci(rows["candidate_s"], rows["B2_ridge"]),
        "adapted_k5_minus_candidate_s": paired_difference_ci(adapted_rows[5], rows["candidate_s"]),
        "adapted_k5_minus_adapted_k0": paired_difference_ci(adapted_rows[5], adapted_rows[0]),
    }
    s_mae = models_summary["candidate_s"]["mae_0_120"]["mean_patient_level"]
    success = {
        "criterion": "Candidate S test MAE 0-120 (patient-level mean) below B1 and B2",
        "candidate_s_mae_0_120": s_mae,
        "b1_mae_0_120": models_summary["B1_population_mean"]["mae_0_120"]["mean_patient_level"],
        "b2_mae_0_120": models_summary["B2_ridge"]["mae_0_120"]["mean_patient_level"],
        "beats_b1": bool(
            s_mae < models_summary["B1_population_mean"]["mae_0_120"]["mean_patient_level"]
        ),
        "beats_b2": bool(s_mae < models_summary["B2_ridge"]["mae_0_120"]["mean_patient_level"]),
    }
    success["met"] = bool(success["beats_b1"] and success["beats_b2"])

    # Conformal: quantiles from calibration patients only (Candidate S, D0).
    cal_pred = predict_neural(s_models, cal_s)
    cal_true = np.array([s["target_deltas"] for s in cal_s], dtype=np.float32)
    quantiles_90 = fit_conformal_quantiles(cal_true, cal_pred, alpha=0.10)
    quantiles_80 = fit_conformal_quantiles(cal_true, cal_pred, alpha=0.20)
    conformal = {
        "model": "candidate_s",
        "nominal_90": coverage_and_width(scored, predictions["candidate_s"], quantiles_90),
        "nominal_80": coverage_and_width(scored, predictions["candidate_s"], quantiles_80),
        "quantiles_90_half_width_mg_dl": [round(float(q), 3) for q in quantiles_90],
        "quantiles_80_half_width_mg_dl": [round(float(q), 3) for q in quantiles_80],
        "n_calibration_meals": len(cal_s),
        "n_calibration_patients": len(split_data["splits"]["calibration"]),
    }

    # Degradation D0-D7: transform calibration and test the same way,
    # recalibrate quantiles on calibration only, score on test.
    def degraded_preds(samples_: List[Dict[str, Any]], scenario: DegradationScenario) -> np.ndarray:
        seq, static, meal, anchor = feature_arrays(samples_)
        d_seq, d_anchor, d_meal, d_static, _ = apply_degradation(
            seq, anchor, meal, static, scenario=scenario, seed=42
        )
        preds = predict_neural_arrays(s_models, d_seq, d_static, d_meal, d_anchor)
        if scenario == DegradationScenario.D6:
            # Cold start: similarity-prior adaptation with zero past meals.
            adapted = np.zeros_like(preds)
            for i, sample in enumerate(samples_):
                adapted[i] = adapt_prediction_with_prior(
                    preds[i], basis, past_residuals=[], prior_alpha=prior_for(sample)
                )
            preds = adapted
        if scenario == DegradationScenario.D7:
            g_t0 = np.array([s["g_t0"] for s in samples_], dtype=np.float32)[:, None]
            preds = np.clip(g_t0 + preds, 40.0, 400.0) - g_t0
        return preds

    degradation: Dict[str, Any] = {}
    for scenario in ALL_SCENARIOS:
        cal_preds_sc = degraded_preds(cal_s, scenario)
        q90 = fit_conformal_quantiles(cal_true, cal_preds_sc, alpha=0.10)
        test_preds_sc = degraded_preds(scored, scenario)
        sc_rows = per_meal_metrics(scored, test_preds_sc)
        degradation[scenario.value] = {
            "mae_0_120": summarise_rows(sc_rows)["mae_0_120"],
            "mae_0_180": summarise_rows(sc_rows)["mae_0_180"],
            "peak_error": summarise_rows(sc_rows)["peak_error"],
            "conformal_90": coverage_and_width(scored, test_preds_sc, q90),
        }
        logger.info(
            "%s MAE0-120 %.3f coverage %.3f width %.1f",
            scenario.value,
            degradation[scenario.value]["mae_0_120"]["mean_patient_level"],
            degradation[scenario.value]["conformal_90"]["coverage_0_180"],
            degradation[scenario.value]["conformal_90"]["mean_width_mg_dl"],
        )

    try:
        commit = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()
    except Exception:
        commit = "unknown"

    results = {
        "provenance": {
            "generated": str(date.today()),
            "git_commit_at_run": commit,
            "data_archive_sha256": DATA_CHECKSUM,
            "samples_file": args.samples,
            "splits_file": args.splits,
            "split_seed": split_data["seed"],
            "neural_seeds": SEEDS,
            "command": "python scripts/evaluate_cgmacros.py",
            "runtime_seconds": round(time.time() - started, 1),
        },
        "cohort": {
            "n_patients": len(split_data["patient_groups"]),
            "splits": {
                name: {
                    "patients": split_data["splits"][name],
                    "n_patients": len(split_data["splits"][name]),
                    "n_meals_after_outlier_filter": len(by_split[name]),
                }
                for name in split_data["splits"]
            },
            "scored_test_meals": len(scored),
            "adaptation_meals_per_test_patient": 5,
        },
        "macro_outliers": outlier_report,
        "model_labels": MODEL_LABELS,
        "models": models_summary,
        "personalisation_k_curve": k_curve,
        "paired_differences": paired,
        "success_criterion": success,
        "conformal": conformal,
        "degradation": degradation,
    }
    out = Path(args.results)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    regenerate_reports(results)
    logger.info("Wrote %s and regenerated reports in %.1fs", out, time.time() - started)
    logger.info("Success criterion met: %s (%s)", success["met"], success)


if __name__ == "__main__":
    main()
