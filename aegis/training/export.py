"""Model artifact bundler and clean offline loading interface.

Two bundles exist: the committed synthetic-demo bundle in
``artifacts/bundle/`` and the CGMacros serving bundle I export locally to
``artifacts/bundle-cgmacros/`` (gitignored — trained weights stay out of
git until the licence gate says otherwise). The CGMacros bundle is the
same 3-seed Candidate S ensemble my reported evaluation numbers describe:
trained on the 27-patient train split, early-stopped on validation,
personalisation basis from train patients, conformal quantiles from the
6 calibration patients.
"""

from __future__ import annotations

import json
import logging
import random
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import numpy as np
import torch

from aegis.common.tracking import get_git_commit
from aegis.degradation.scenarios import ALL_SCENARIOS, DegradationScenario, apply_degradation
from aegis.models.dataset import MealForecastingDataset, collate_meal_batch
from aegis.models.meal_head import StructuredMealForecasterS
from aegis.personalisation.adapt import adapt_prediction_with_prior
from aegis.personalisation.basis import ResidualBasis
from aegis.personalisation.similarity import compute_patient_similarity_prior
from aegis.training.train import train_model
from aegis.uncertainty.conformal import (
    ConformalCalibrationTable,
    compute_interval_conformal_bounds,
)
from aegis.uncertainty.reliability import ReliabilityAssessment, assess_reliability

logger = logging.getLogger(__name__)


@dataclass
class AegisBundle:
    """Self-contained runtime forecasting engine for inference service and clinician replay."""

    model: StructuredMealForecasterS
    basis: ResidualBasis
    calibration_table: ConformalCalibrationTable
    reference_static_profiles: Dict[str, np.ndarray]
    reference_alphas: Dict[str, np.ndarray]
    metadata: Dict[str, Any]
    models: Optional[List[StructuredMealForecasterS]] = None

    def predict(
        self,
        seq: Union[np.ndarray, torch.Tensor],
        anchor: Union[np.ndarray, torch.Tensor],
        meal: Union[np.ndarray, torch.Tensor],
        static: Union[np.ndarray, torch.Tensor],
        g_t0: float = 120.0,
        patient_id: str = "P_SIM",
        earlier_residuals: Optional[List[np.ndarray]] = None,
        scenario: Union[DegradationScenario, str] = DegradationScenario.D0_NONE,
        confidence_level: float = 0.90,
        seed: Optional[int] = 42,
        tau_fast_override: Optional[float] = None,
        delay_override: Optional[float] = None,
        phi_override: Optional[float] = None,
        portion_uncertainty_pct: float = 0.0,
    ) -> Dict[str, Any]:
        """Runs end-to-end forecasting, few-shot personalisation, conformal bounds, and reliability assessment.

        Returns:
            Dictionary matching the frozen PredictResponse contract.
        """
        if earlier_residuals is None:
            earlier_residuals = []

        is_torch = isinstance(seq, torch.Tensor)
        if not is_torch:
            seq_t = torch.tensor(seq, dtype=torch.float32)
            anchor_t = torch.tensor(anchor, dtype=torch.float32)
            meal_t = torch.tensor(meal, dtype=torch.float32)
            static_t = torch.tensor(static, dtype=torch.float32)
        else:
            seq_t = seq.float()
            anchor_t = anchor.float()
            meal_t = meal.float()
            static_t = static.float()

        if seq_t.ndim == 2:
            seq_t = seq_t.unsqueeze(0)
            anchor_t = anchor_t.unsqueeze(0)
            meal_t = meal_t.unsqueeze(0)
            static_t = static_t.unsqueeze(0)

        # 1. Apply degradation transforms
        d_seq, d_anchor, d_meal, d_static, deg_meta = apply_degradation(
            seq_t, anchor_t, meal_t, static_t, scenario=scenario, seed=seed
        )

        # 2. Forward pass through Candidate S with optional kinetic overrides.
        # The CGMacros serving bundle is the 3-seed ensemble from the
        # evaluation run, so predictions average across seeds exactly like
        # the reported numbers did.
        ensemble = self.models or [self.model]
        point_deltas, traj_kinetics = [], []
        for member in ensemble:
            member.eval()
            with torch.no_grad():
                point_delta, _, traj_kinetic = member(
                    d_seq,
                    d_static,
                    d_meal,
                    d_anchor,
                    tau_fast_override=tau_fast_override,
                    delay_override=delay_override,
                    phi_override=phi_override,
                    return_components=True,
                )
            point_deltas.append(point_delta.squeeze(0).cpu().numpy())
            traj_kinetics.append(traj_kinetic.squeeze(0).cpu().numpy())
        point_delta_np = np.mean(point_deltas, axis=0)
        traj_kinetic_np = np.mean(traj_kinetics, axis=0)

        # 3. Few-shot adaptation
        static_np = static_t.squeeze(0).cpu().numpy()
        alpha_prior, neighbors = compute_patient_similarity_prior(
            patient_id, static_np, self.reference_static_profiles, self.reference_alphas
        )

        k_count = len(earlier_residuals)
        if deg_meta.get("cold_start") or k_count == 0:
            adapted_delta = adapt_prediction_with_prior(
                point_delta_np, self.basis, past_residuals=[], prior_alpha=alpha_prior
            )
        else:
            adapted_delta = adapt_prediction_with_prior(
                point_delta_np,
                self.basis,
                past_residuals=earlier_residuals[:5],
                prior_alpha=alpha_prior,
            )

        adapted_pred = float(g_t0) + adapted_delta

        # 4. Out of support / physiological bounds clamping
        if deg_meta.get("out_of_support"):
            adapted_pred = np.clip(adapted_pred, 40.0, 400.0)

        # 5. Split-conformal prediction intervals and robust portion uncertainty bounds
        quantiles = self.calibration_table.get_quantiles(
            scenario=scenario, confidence_level=confidence_level
        )
        delta_portion = float(np.clip(portion_uncertainty_pct / 100.0, 0.0, 0.50))
        lower_bound, upper_bound, lower_robust, upper_robust = compute_interval_conformal_bounds(
            adapted_pred,
            traj_kinetic_np,
            quantiles,
            delta_portion=delta_portion,
            clamp_physiological=True,
        )

        # 6. Reliability assessment
        mean_width = float(np.mean(upper_bound - lower_bound))
        anchor_age = float(deg_meta.get("anchor_age_min", 0.0))
        supp_score = 0.1 if deg_meta.get("out_of_support") else 1.0

        rel_assessment: ReliabilityAssessment = assess_reliability(
            scenario=scenario,
            mean_interval_width=mean_width,
            k_personal_meals=k_count,
            support_score=supp_score,
            has_wearables=not (deg_meta.get("scenario") == "D3"),
            anchor_age_min=anchor_age,
        )

        # 7. Summary metrics
        peak_idx = int(np.argmax(adapted_pred))
        peak_glucose = float(adapted_pred[peak_idx])
        time_to_peak_min = (peak_idx + 1) * 5

        return {
            "forecast": [round(float(v), 2) for v in adapted_pred],
            "interval_lower": [round(float(v), 2) for v in lower_bound],
            "interval_upper": [round(float(v), 2) for v in upper_bound],
            "interval_lower_robust": [round(float(v), 2) for v in lower_robust]
            if delta_portion > 0.0
            else None,
            "interval_upper_robust": [round(float(v), 2) for v in upper_robust]
            if delta_portion > 0.0
            else None,
            "traj_kinetic": [round(float(v), 2) for v in traj_kinetic_np],
            "peak_glucose": round(peak_glucose, 1),
            "time_to_peak_min": time_to_peak_min,
            "reliability": rel_assessment.to_dict(),
            "metadata": {
                "scenario": deg_meta.get("scenario", "D0"),
                "is_degraded": deg_meta.get("is_degraded", False),
                "confidence_level": confidence_level,
                "anchor_age_min": anchor_age,
                "portion_uncertainty_pct": portion_uncertainty_pct,
                "warning": deg_meta.get("warning"),
            },
        }


def export_aegis_bundle(
    processed_dir: Path | str = "data/processed",
    output_dir: Path | str = "artifacts/bundle",
    seed: int = 42,
) -> Path:
    """Trains production model on full dataset, fits residual PCA basis, and bundles artifacts."""
    src = Path(processed_dir)
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    torch.manual_seed(seed)
    np.random.seed(seed)

    with open(src / "samples.json", "r", encoding="utf-8") as f:
        samples: List[Dict[str, Any]] = json.load(f)

    with open(src / "MANIFEST.json", "r", encoding="utf-8") as f:
        manifest: Dict[str, Any] = json.load(f)

    logger.info(f"Training production Candidate S on {len(samples)} samples...")
    model = StructuredMealForecasterS(dropout=0.2)
    model, _ = train_model(model, samples, samples, max_epochs=20, lr=0.002)
    model.eval()

    # Save model weights
    model_path = out / "model.pt"
    torch.save(model.state_dict(), model_path)
    logger.info(f"Saved model weights to {model_path}")

    # Fit PCA basis on residuals
    residuals = []
    with torch.no_grad():
        for s in samples:
            batch = collate_meal_batch([MealForecastingDataset([s])[0]])
            pred, _ = model(batch["seq"], batch["static"], batch["meal"], batch["anchor"])
            diff = np.array(s["target_deltas"], dtype=np.float32) - pred.squeeze(0).numpy()
            residuals.append(diff)
    residuals_np = np.vstack(residuals)

    basis = ResidualBasis(n_components=3).fit(residuals_np)

    pca_dict = {
        "n_components": basis.n_components,
        "mean": basis.mean_residual.tolist(),
        "basis_matrix": basis.basis_matrix.tolist(),
    }
    with open(out / "pca_basis.json", "w", encoding="utf-8") as f:
        json.dump(pca_dict, f, indent=2)

    # Compute similarity profiles
    unique_pids = sorted(list(set(s["patient_id"] for s in samples)))
    ref_static_profiles = {
        s["patient_id"]: np.array(s["static"], dtype=np.float32) for s in samples
    }
    ref_alphas = {}
    for pid in unique_pids:
        p_res = [residuals[i] for i, s in enumerate(samples) if s["patient_id"] == pid]
        if p_res:
            ref_alphas[pid] = np.mean([basis.transform(r) for r in p_res], axis=0).tolist()

    sim_dict = {
        "static_profiles": {pid: prof.tolist() for pid, prof in ref_static_profiles.items()},
        "alphas": ref_alphas,
    }
    with open(out / "similarity_priors.json", "w", encoding="utf-8") as f:
        json.dump(sim_dict, f, indent=2)

    # Copy or load uncertainty calibration table
    configs_table = Path("configs/uncertainty_table.json")
    if configs_table.exists():
        table = ConformalCalibrationTable.load(configs_table)
    else:
        table = ConformalCalibrationTable(
            alpha_levels=[0.10, 0.20],
            n_calibration_samples=len(samples),
            scenarios={"D0": {"90%": [12.0] * 36, "80%": [9.0] * 36}},
            inflation_multipliers={"D0": 1.0},
        )
    table.save(out / "uncertainty_table.json")

    # Save bundle metadata
    git_hash = get_git_commit()
    metadata = {
        "model_architecture": "StructuredMealForecasterS",
        "dataset_version": manifest.get("dataset_version", "v1.0.0"),
        "git_commit": git_hash,
        "input_schema": {
            "sequence": [12, 6],
            "anchor": [4],
            "meal": [16],
            "static": [8],
        },
        "output_horizon_steps": 36,
        "personalisation_basis_dim": 3,
        "is_calibrated": True,
    }
    with open(out / "metadata.json", "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)

    logger.info(f"Successfully exported Aegis artifact bundle to {out}")
    return out


def load_aegis_bundle(bundle_dir: Union[str, Path] = "artifacts/bundle") -> AegisBundle:
    """Loads complete runtime forecasting bundle."""
    b_dir = Path(bundle_dir)

    with open(b_dir / "metadata.json", "r", encoding="utf-8") as f:
        metadata = json.load(f)

    seeds = metadata.get("seeds") or []
    ensemble: List[StructuredMealForecasterS] = []
    for seed in seeds:
        member = StructuredMealForecasterS(dropout=0.2)
        member.load_state_dict(torch.load(b_dir / f"model_seed{seed}.pt", weights_only=True))
        member.eval()
        ensemble.append(member)
    if ensemble:
        model = ensemble[0]
    else:
        model = StructuredMealForecasterS(dropout=0.2)
        model.load_state_dict(torch.load(b_dir / "model.pt", weights_only=True))
        model.eval()

    with open(b_dir / "pca_basis.json", "r", encoding="utf-8") as f:
        pca_dict = json.load(f)
    basis = ResidualBasis(n_components=pca_dict["n_components"])
    basis.mean_residual = np.array(pca_dict["mean"], dtype=np.float32)
    basis.basis_matrix = np.array(pca_dict["basis_matrix"], dtype=np.float32)

    with open(b_dir / "similarity_priors.json", "r", encoding="utf-8") as f:
        sim_data = json.load(f)

    ref_static = {
        pid: np.array(vec, dtype=np.float32) for pid, vec in sim_data["static_profiles"].items()
    }
    ref_alphas = {pid: np.array(vec, dtype=np.float32) for pid, vec in sim_data["alphas"].items()}

    cal_table = ConformalCalibrationTable.load(b_dir / "uncertainty_table.json")

    return AegisBundle(
        model=model,
        basis=basis,
        models=ensemble or None,
        calibration_table=cal_table,
        reference_static_profiles=ref_static,
        reference_alphas=ref_alphas,
        metadata=metadata,
    )


CGMACROS_SEEDS = [42, 43, 44]
CGMACROS_DATA_CHECKSUM = "05c8b0e6f1a2757050aced55ce4bf6ab2ac9b30f2fd8ca193056812d9c621d4d"


def _ensemble_delta(models: List[StructuredMealForecasterS], samples: List[Dict[str, Any]]):
    """Seed-averaged delta predictions [N, 36], mirroring the evaluation run."""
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
                chunks.append((out[0] if isinstance(out, tuple) else out).numpy())
        preds.append(np.concatenate(chunks, axis=0))
    return np.mean(preds, axis=0).astype(np.float32)


def export_cgmacros_bundle(
    samples_path: Path | str = "data/processed/samples_cgmacros.json",
    splits_path: Path | str = "configs/cgmacros_splits.json",
    output_dir: Path | str = "artifacts/bundle-cgmacros",
    seeds: Optional[List[int]] = None,
) -> Path:
    """Train the serving bundle exactly as the evaluation run did.

    Same protocol as scripts/evaluate_cgmacros.py: macro-outlier filter,
    train split only for fitting, validation for early stopping, basis and
    similarity references from train patients, conformal quantiles per
    degradation scenario from calibration patients. Test patients are not
    touched. The output directory is gitignored: no trained weights and no
    per-participant reference profiles go into git.
    """
    from aegis.evaluation.cgmacros import filter_macro_outliers, load_splits, samples_for_split
    from aegis.uncertainty.conformal import fit_conformal_quantiles

    seeds = seeds or CGMACROS_SEEDS
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    split_data = load_splits(splits_path)  # raises on any patient overlap
    with open(samples_path, encoding="utf-8") as f:
        all_samples = json.load(f)
    samples, outlier_report = filter_macro_outliers(all_samples)
    train_s = samples_for_split(samples, split_data, "train")
    val_s = samples_for_split(samples, split_data, "validation")
    cal_s = samples_for_split(samples, split_data, "calibration")
    logger.info(
        "CGMacros bundle: train/val/cal meals %d/%d/%d (%d outliers excluded)",
        len(train_s),
        len(val_s),
        len(cal_s),
        outlier_report["excluded_total"],
    )

    models: List[StructuredMealForecasterS] = []
    histories = []
    for seed in seeds:
        random.seed(seed)
        np.random.seed(seed)
        torch.manual_seed(seed)
        model = StructuredMealForecasterS(dropout=0.2)
        model, history = train_model(
            model, train_s, val_s, batch_size=16, max_epochs=50, lr=0.001, patience=10
        )
        model.eval()
        torch.save(model.state_dict(), out / f"model_seed{seed}.pt")
        models.append(model)
        histories.append(
            {
                "seed": seed,
                "epochs_run": len(history["val_loss"]),
                "best_val_loss": round(float(min(history["val_loss"])), 4),
            }
        )
        logger.info("Seed %d done: %s", seed, histories[-1])

    # Personalisation basis + similarity references: train patients only.
    train_pred = _ensemble_delta(models, train_s)
    train_residuals = np.array([s["target_deltas"] for s in train_s], dtype=np.float32) - train_pred
    basis = ResidualBasis(n_components=3).fit(train_residuals)
    with open(out / "pca_basis.json", "w", encoding="utf-8") as f:
        json.dump(
            {
                "n_components": basis.n_components,
                "mean": basis.mean_residual.tolist(),
                "basis_matrix": basis.basis_matrix.tolist(),
            },
            f,
            indent=2,
        )
    ref_static: Dict[str, np.ndarray] = {}
    ref_residuals: Dict[str, List[np.ndarray]] = defaultdict(list)
    for sample, residual in zip(train_s, train_residuals):
        ref_static[sample["patient_id"]] = np.asarray(sample["static"], dtype=np.float32)
        ref_residuals[sample["patient_id"]].append(residual)
    ref_alphas = {
        pid: np.mean([basis.transform(r) for r in residuals], axis=0)
        for pid, residuals in ref_residuals.items()
    }
    with open(out / "similarity_priors.json", "w", encoding="utf-8") as f:
        json.dump(
            {
                "static_profiles": {pid: v.tolist() for pid, v in ref_static.items()},
                "alphas": {pid: v.tolist() for pid, v in ref_alphas.items()},
            },
            f,
            indent=2,
        )

    # Conformal quantiles per scenario from calibration patients only,
    # transformed the same way the evaluation run did (D6 cold-start prior,
    # D7 physiological clamp).
    cal_true = np.array([s["target_deltas"] for s in cal_s], dtype=np.float32)

    def calibration_preds(scenario: DegradationScenario) -> np.ndarray:
        seq = np.array([s["seq"] for s in cal_s], dtype=np.float32)
        static = np.array([s["static"] for s in cal_s], dtype=np.float32)
        meal = np.array([s["meal"] for s in cal_s], dtype=np.float32)
        anchor = np.array([s["anchor"] for s in cal_s], dtype=np.float32)
        d_seq, d_anchor, d_meal, d_static, _ = apply_degradation(
            seq, anchor, meal, static, scenario=scenario, seed=42
        )
        degraded = [
            dict(s, seq=d_seq[i], static=d_static[i], meal=d_meal[i], anchor=d_anchor[i])
            for i, s in enumerate(cal_s)
        ]
        preds = _ensemble_delta(models, degraded)
        if scenario == DegradationScenario.D6:
            adapted = np.zeros_like(preds)
            for i, sample in enumerate(cal_s):
                prior, _ = compute_patient_similarity_prior(
                    sample["patient_id"],
                    np.asarray(sample["static"], dtype=np.float32),
                    ref_static,
                    ref_alphas,
                )
                adapted[i] = adapt_prediction_with_prior(
                    preds[i], basis, past_residuals=[], prior_alpha=prior
                )
            preds = adapted
        if scenario == DegradationScenario.D7:
            g_t0 = np.array([s["g_t0"] for s in cal_s], dtype=np.float32)[:, None]
            preds = np.clip(g_t0 + preds, 40.0, 400.0) - g_t0
        return preds

    scenarios: Dict[str, Dict[str, List[float]]] = {}
    for scenario in ALL_SCENARIOS:
        preds = calibration_preds(scenario)
        scenarios[scenario.value] = {
            "90%": [float(q) for q in fit_conformal_quantiles(cal_true, preds, alpha=0.10)],
            "80%": [float(q) for q in fit_conformal_quantiles(cal_true, preds, alpha=0.20)],
        }
    ConformalCalibrationTable(
        alpha_levels=[0.10, 0.20],
        n_calibration_samples=len(cal_s),
        scenarios=scenarios,
        inflation_multipliers={s.value: 1.0 for s in ALL_SCENARIOS},
    ).save(out / "uncertainty_table.json")

    metadata = {
        "model_architecture": "StructuredMealForecasterS (Candidate S, 3-seed ensemble)",
        "dataset_version": "cgmacros-1.0.0",
        "training_data": (
            "CGMacros (PhysioNet, CC BY-NC-SA 4.0) train split: "
            f"{len(split_data['splits']['train'])} patients, {len(train_s)} isolated meals; "
            "early stopping on validation, conformal quantiles from calibration split"
        ),
        "training_split": "train (27 patients) from configs/cgmacros_splits.json",
        "split_counts": {name: len(pids) for name, pids in split_data["splits"].items()},
        "seeds": seeds,
        "training_histories": histories,
        "data_archive_sha256": CGMACROS_DATA_CHECKSUM,
        "evaluation_results": "reports/results_cgmacros.json",
        "evaluation_link": (
            "https://github.com/Saumojit30/Aegis/blob/main/reports/results_cgmacros.json"
        ),
        "git_commit": get_git_commit(),
        "exported": str(date.today()),
        "input_schema": {"sequence": [12, 6], "anchor": [4], "meal": [16], "static": [8]},
        "output_horizon_steps": 36,
        "personalisation_basis_dim": 3,
        "is_calibrated": True,
    }
    with open(out / "metadata.json", "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)
    logger.info("Exported CGMacros serving bundle to %s", out)
    return out


if __name__ == "__main__":
    export_aegis_bundle()
