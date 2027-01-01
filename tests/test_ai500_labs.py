"""Unit tests covering all 4 AI-500 runnable labs in offline mode."""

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


def test_ai500_lab01_architecture_zero_trust_and_memory() -> None:
    lab = _load_lab("ai-500/labs/lab01_multi_agent_architecture_and_memory.py", "test_ai500_lab01")
    result = lab.run_lab()
    assert result["mode"] == "offline"
    assert "MCP" in result["decisions"]["mcp_tool"]["protocol"]
    assert "A2A" in result["decisions"]["a2a_remote"]["protocol"]
    assert "Service Bus" in result["decisions"]["async_fanout"]["protocol"]
    assert result["lateral_check"][0] is False
    assert result["valid_check"][0] is True
    assert result["tool_block"][0] is False
    assert len(result["tenant_a_recall"]) == 1
    assert result["tenant_b_leak_check"] == []
    assert len(result["replay_events"]) == 2


def test_ai500_lab02_orchestration_mcp_a2a_and_cache() -> None:
    lab = _load_lab("ai-500/labs/lab02_orchestration_mcp_a2a_and_caching.py", "test_ai500_lab02")
    result = lab.run_lab()
    assert result["middleware"]["ok"]["status"] == "OK"
    assert result["middleware"]["deny"]["status"] == "DENIED"
    assert result["mcp"]["ok"]["ok"] is True
    assert result["mcp"]["bad"]["ok"] is False
    assert result["a2a"]["status"] == "COMPLETED"
    assert len(result["patterns"]["sequential"]) == 3
    assert len(result["patterns"]["parallel"]["outputs"]) == 3
    assert result["patterns"]["hub"]["status"] == "PAUSED_FOR_HITL"
    assert result["patterns"]["p2p"]["rounds"] == 2
    assert len(result["compacted"]["pinned_facts"]) == 2
    assert result["cache"]["exact"]["hit_type"] == "EXACT"
    assert result["cache"]["semantic"]["hit_type"] == "SEMANTIC"
    assert result["cache"]["semantic"]["prefix_hit"] is True


def test_ai500_lab03_eval_context_diagnostics_and_cost() -> None:
    lab = _load_lab("ai-500/labs/lab03_eval_context_diagnosis_and_cost.py", "test_ai500_lab03")
    result = lab.run_lab()
    assert result["eval_scores"]["tool_selection_accuracy"] == 1.0
    assert result["eval_scores"]["judge_rubric_score_1_to_5"] >= 4.0

    modes = {d["mode"] for d in result["diagnostics"]}
    assert modes == {
        "sliding_window_amnesia",
        "summary_drift",
        "vector_only_recall",
        "entity_continuity_loss",
    }
    assert result["budget_checks"][0][0] is True
    assert result["budget_checks"][1][0] is True
    assert result["budget_checks"][2][0] is False
    assert result["quota_exceeded"] is True


def test_ai500_lab04_obo_guardrails_red_team_and_release() -> None:
    lab = _load_lab("ai-500/labs/lab04_security_obo_guardrails_and_release.py", "test_ai500_lab04")
    result = lab.run_lab()
    assert result["obo_ok"]["allowed"] is True
    assert result["obo_block"]["allowed"] is False
    assert result["kv_check"]["rotation_due"] is True
    assert result["red_team_scan"]["attack_success_rate"] == 0.0
    assert result["red_team_scan"]["gate_passed"] is True
    assert result["prod_rollback"]["decision"] == "ROLLBACK_CANARY"
    assert result["prod_promote"]["decision"] == "PROMOTE_TO_PROD_100_PCT"
