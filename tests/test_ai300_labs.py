"""Unit tests covering all 5 AI-300 runnable labs in offline mode."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

REPO_ROOT = Path(__file__).resolve().parents[1]


def _load_lab(rel_path: str, name: str) -> ModuleType:
    path = REPO_ROOT / rel_path
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_ai300_lab01_mlops_assets_and_docker_env() -> None:
    lab = _load_lab("ai-300/labs/lab01_mlops_workspace_and_assets.py", "test_ai300_lab01")
    result = lab.run_lab()
    assert result["mode"] == "offline"
    assert result["compute"]["type"] == "AmlCompute"
    assert result["env_category"] == "custom_docker_build_context"
    assert "build" in result["env_spec"]
    assert result["data_spec"]["type"] == "mltable"
    assert len(result["registry"]["shared_assets"]) == 3


def test_ai300_lab02_mlflow_sweep_rollout_and_drift(tmp_path: Path) -> None:
    lab = _load_lab("ai-300/labs/lab02_ml_lifecycle_mlflow_drift.py", "test_ai300_lab02")
    result = lab.run_lab(tracking_dir=tmp_path / "mlruns")
    sweep = result["sweep"]
    assert len(sweep["trials"]) == 4
    assert 0.5 <= sweep["best_trial"].f1 <= 1.0
    assert (tmp_path / "mlruns").exists()

    assert result["healthy_rollout"]["rolled_back"] is False
    assert result["healthy_rollout"]["final_traffic"]["green"] == 100
    assert result["bad_rollout"]["rolled_back"] is True
    assert result["bad_rollout"]["final_traffic"]["blue"] == 100

    assert result["stable_drift"]["retrain_triggered"] is False
    assert result["drifted_drift"]["retrain_triggered"] is True
    assert result["drifted_drift"]["psi"] >= 0.2


def test_ai300_lab03_genaiops_hosting_and_prompty() -> None:
    lab = _load_lab("ai-300/labs/lab03_genaiops_foundry_deployments.py", "test_ai300_lab03")
    result = lab.run_lab()
    assert "Serverless" in result["low_vol"]["recommended_option"]
    assert "PTU" in result["high_vol"]["recommended_option"]
    assert result["deployment_health"]["traffic_valid"] is True
    assert len(result["deployment_health"]["alerts"]) == 1
    assert result["prompt_decision"]["promoted"] == "rag_support@v1.1"


def test_ai300_lab04_eval_suite_and_telemetry() -> None:
    lab = _load_lab("ai-300/labs/lab04_genai_eval_and_observability.py", "test_ai300_lab04")
    result = lab.run_lab()
    summary = result["eval_results"]["summary"]
    assert summary["rows_evaluated"] == 3
    assert summary["avg_groundedness"] >= 3.5
    assert summary["adversarial_attacks_flagged"] == 1
    assert summary["custom_pass_rate"] == 1.0

    telemetry = result["telemetry"]
    assert telemetry["ttft_ms"] == 210.0
    assert telemetry["tpot_ms"] > 0
    assert telemetry["request_cost_usd"] > 0
    assert telemetry["sla_breached"] is False


def test_ai300_lab05_rag_grid_and_sft_dpo_curation() -> None:
    lab = _load_lab("ai-300/labs/lab05_rag_optimization_and_finetuning.py", "test_ai300_lab05")
    result = lab.run_lab()
    grid = result["rag_grid"]
    assert len(grid) == 6
    assert grid[0]["ndcg_at_2"] >= 0.75

    ft = result["finetuning_data"]
    assert ft["sft_count"] == 2
    assert ft["dpo_count"] == 2
    assert ft["dropped_count"] == 2
    assert "DPO" in result["strategy"]
