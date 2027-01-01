"""AI-300 Domain 2 Lab: ML Model Lifecycle & Operations (25-30%).

Runs REAL local `scikit-learn` training and REAL `mlflow` experiment tracking
(compatible with `mlflow-skinny`, zero external services required):
  1. Hyperparameter sweep with Bandit early-termination policy simulation.
  2. MLflow tracking: params, metrics (accuracy, F1, ROC-AUC), feature retrieval
     spec JSON, and model artifacts to a local MLflow tracking directory (`mlruns/` or caller-provided `tmp_dir`).
  3. Responsible AI slice evaluation (subgroup accuracy & parity gap).
  4. Managed Online Endpoint blue/green progressive rollout + auto-rollback.
  5. Statistical Data Drift detection (PSI & two-sample KS statistic) with
     automated retrain trigger when `PSI >= 0.2`.
"""

from __future__ import annotations

import json
import os
import pickle
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import mlflow
import numpy as np
from sklearn.datasets import make_classification
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, roc_auc_score
from sklearn.model_selection import train_test_split

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from common.runtime import get_execution_mode, print_lab_header  # noqa: E402


@dataclass(frozen=True)
class SweepTrial:
    """Result of one hyperparameter sweep run logged to MLflow."""

    run_id: str
    c_value: float
    accuracy: float
    f1: float
    roc_auc: float
    terminated_early: bool


def run_mlflow_sweep(
    tracking_dir: Path,
    *,
    experiment_name: str = "ai300-fraud-sweep",
    seed: int = 42,
) -> dict[str, Any]:
    """Train LogisticRegression candidates, apply Bandit termination, log to MLflow."""
    X, y = make_classification(
        n_samples=600,
        n_features=6,
        n_informative=4,
        n_redundant=1,
        random_state=seed,
    )
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.25, random_state=seed, stratify=y
    )

    os.environ.setdefault("MLFLOW_ALLOW_FILE_STORE", "true")
    tracking_uri = tracking_dir.resolve().as_uri()
    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment(experiment_name)

    c_grid = [0.001, 0.05, 0.5, 2.0]
    slack_factor = 0.08  # Bandit early termination if F1 falls >8% below best
    best_f1 = -1.0
    best_trial: SweepTrial | None = None
    trials: list[SweepTrial] = []

    with tempfile.TemporaryDirectory() as tmp_artifacts:
        for idx, c_val in enumerate(c_grid):
            with mlflow.start_run(run_name=f"logreg-C={c_val}") as run:
                model = LogisticRegression(C=c_val, max_iter=500, random_state=seed)
                model.fit(X_train, y_train)
                preds = model.predict(X_test)
                probs = model.predict_proba(X_test)[:, 1]

                acc = float(accuracy_score(y_test, preds))
                f1 = float(f1_score(y_test, preds))
                auc = float(roc_auc_score(y_test, probs))

                # Bandit policy check after warmup trial
                terminated_early = idx > 0 and f1 < (best_f1 * (1.0 - slack_factor))
                mlflow.log_params({"model_family": "LogisticRegression", "C": c_val, "seed": seed})
                mlflow.log_metrics({"accuracy": acc, "f1": f1, "roc_auc": auc})
                mlflow.set_tag("bandit_terminated", str(terminated_early).lower())

                # Package model artifact + feature retrieval spec (Azure ML MLflow convention)
                model_path = Path(tmp_artifacts) / f"model_C_{c_val}.pkl"
                with model_path.open("wb") as fh:
                    pickle.dump(model, fh)
                feature_spec = {
                    "features": [f"f{i}" for i in range(X.shape[1])],
                    "target": "label",
                    "feature_store": "online-risk-store-v1",
                }
                signature = {
                    "inputs": [{"name": f"f{i}", "type": "double"} for i in range(X.shape[1])],
                    "outputs": [{"name": "probability", "type": "double"}],
                }
                mlflow.log_artifact(str(model_path), artifact_path="model")
                mlflow.log_dict(feature_spec, "model/feature_retrieval_spec.json")
                mlflow.log_dict(signature, "model/signature.json")

                trial = SweepTrial(
                    run_id=run.info.run_id,
                    c_value=c_val,
                    accuracy=round(acc, 4),
                    f1=round(f1, 4),
                    roc_auc=round(auc, 4),
                    terminated_early=terminated_early,
                )
                trials.append(trial)
                if f1 > best_f1:
                    best_f1 = f1
                    best_trial = trial

    assert best_trial is not None
    # Responsible AI slice evaluation across a synthetic subgroup column (f0 >= 0 vs < 0)
    best_model = LogisticRegression(C=best_trial.c_value, max_iter=500, random_state=seed)
    best_model.fit(X_train, y_train)
    preds = best_model.predict(X_test)
    group_a_mask = X_test[:, 0] >= 0
    group_b_mask = ~group_a_mask
    acc_a = float(accuracy_score(y_test[group_a_mask], preds[group_a_mask]))
    acc_b = float(accuracy_score(y_test[group_b_mask], preds[group_b_mask]))
    parity_gap = abs(acc_a - acc_b)

    return {
        "tracking_uri": tracking_uri,
        "trials": trials,
        "best_trial": best_trial,
        "rai_slice": {
            "group_a_accuracy": round(acc_a, 4),
            "group_b_accuracy": round(acc_b, 4),
            "accuracy_parity_gap": round(parity_gap, 4),
        },
        "X_reference": X_train[:, 0],
    }


def simulate_blue_green_rollout(
    green_error_rate: float,
    error_threshold: float = 0.02,
) -> dict[str, Any]:
    """Simulate progressive traffic shift (10% -> 50% -> 100%) with safe rollback."""
    steps = [10, 50, 100]
    history: list[dict[str, Any]] = []
    for green_pct in steps:
        if green_error_rate > error_threshold:
            history.append(
                {
                    "step": f"canary-{green_pct}",
                    "blue_pct": 100,
                    "green_pct": 0,
                    "action": "ROLLBACK_TO_BLUE",
                    "reason": (
                        f"Green error rate {green_error_rate:.3f} exceeded "
                        f"threshold {error_threshold:.3f}."
                    ),
                }
            )
            return {"final_traffic": {"blue": 100, "green": 0}, "rolled_back": True, "history": history}
        history.append(
            {
                "step": f"shift-{green_pct}",
                "blue_pct": 100 - green_pct,
                "green_pct": green_pct,
                "action": "PROMOTE",
            }
        )
    return {"final_traffic": {"blue": 0, "green": 100}, "rolled_back": False, "history": history}


def compute_psi(reference: np.ndarray, current: np.ndarray, bins: int = 10) -> float:
    """Calculate Population Stability Index (PSI). >=0.2 indicates major drift."""
    quantiles = np.linspace(0, 100, bins + 1)
    edges = np.percentile(reference, quantiles)
    edges[0] = -np.inf
    edges[-1] = np.inf
    edges = np.unique(edges)
    if len(edges) < 3:
        return 0.0

    ref_hist, _ = np.histogram(reference, bins=edges)
    cur_hist, _ = np.histogram(current, bins=edges)
    ref_pct = np.clip(ref_hist / max(1, ref_hist.sum()), 1e-4, 1.0)
    cur_pct = np.clip(cur_hist / max(1, cur_hist.sum()), 1e-4, 1.0)
    return float(np.sum((cur_pct - ref_pct) * np.log(cur_pct / ref_pct)))


def compute_ks_statistic(reference: np.ndarray, current: np.ndarray) -> float:
    """Two-sample Kolmogorov-Smirnov statistic (max |CDF_ref - CDF_cur|)."""
    all_vals = np.sort(np.concatenate([reference, current]))
    cdf_ref = np.searchsorted(np.sort(reference), all_vals, side="right") / len(reference)
    cdf_cur = np.searchsorted(np.sort(current), all_vals, side="right") / len(current)
    return float(np.max(np.abs(cdf_ref - cdf_cur)))


def detect_data_drift(
    reference: np.ndarray,
    current: np.ndarray,
    psi_threshold: float = 0.2,
) -> dict[str, Any]:
    """Evaluate PSI & KS drift and determine whether to fire a retrain trigger."""
    psi = compute_psi(reference, current)
    ks = compute_ks_statistic(reference, current)
    return {
        "psi": round(psi, 4),
        "ks_statistic": round(ks, 4),
        "retrain_triggered": psi >= psi_threshold,
        "severity": "HIGH" if psi >= 0.2 else ("MODERATE" if psi >= 0.1 else "LOW"),
    }


def run_lab(tracking_dir: Path | None = None) -> dict[str, Any]:
    ctx = get_execution_mode(
        required_env_vars=["AZURE_SUBSCRIPTION_ID", "AZURE_RESOURCE_GROUP", "AZURE_ML_WORKSPACE"],
        required_modules=["azure.ai.ml", "azure.identity"],
    )
    print_lab_header(
        "AI-300",
        "Domain 2 (25-30%)",
        "MLflow Sweep, Responsible AI, Blue/Green Rollout & Drift Detection",
        ctx,
    )

    out_dir = tracking_dir or (REPO_ROOT / "mlruns")
    out_dir.mkdir(parents=True, exist_ok=True)
    sweep = run_mlflow_sweep(out_dir)

    print(f"\n[1] MLflow Tracking URI: {sweep['tracking_uri']}")
    for t in sweep["trials"]:
        print(
            f"  - C={t.c_value:<5} | F1={t.f1:.4f} | AUC={t.roc_auc:.4f} | "
            f"bandit_early_stop={t.terminated_early}"
        )
    print(f"  -> Best model run: {sweep['best_trial'].run_id} (F1={sweep['best_trial'].f1})")
    print(f"\n[2] Responsible AI Slice Report: {json.dumps(sweep['rai_slice'])}")

    healthy_rollout = simulate_blue_green_rollout(green_error_rate=0.008)
    bad_rollout = simulate_blue_green_rollout(green_error_rate=0.045)
    print("\n[3] Blue/Green Progressive Rollouts:")
    print(f"  - Healthy green (0.8% err): {healthy_rollout['final_traffic']} (rolled_back={healthy_rollout['rolled_back']})")
    print(f"  - Failing green (4.5% err): {bad_rollout['final_traffic']} (rolled_back={bad_rollout['rolled_back']})")

    rng = np.random.default_rng(42)
    ref = sweep["X_reference"]
    stable_batch = ref[:150] + rng.normal(0, 0.05, size=150)
    drifted_batch = ref[:150] + 1.8  # Large covariate shift

    stable_report = detect_data_drift(ref, stable_batch)
    drifted_report = detect_data_drift(ref, drifted_batch)
    print("\n[4] Data Drift & Retrain Triggers:")
    print(f"  - Stable batch : {stable_report}")
    print(f"  - Drifted batch: {drifted_report}")

    return {
        "mode": ctx.mode,
        "sweep": sweep,
        "healthy_rollout": healthy_rollout,
        "bad_rollout": bad_rollout,
        "stable_drift": stable_report,
        "drifted_drift": drifted_report,
    }


if __name__ == "__main__":
    run_lab()
