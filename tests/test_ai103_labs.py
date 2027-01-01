"""Unit tests covering all 5 AI-103 runnable labs in offline mode."""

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


def test_ai103_lab01_setup_quotas_and_guardrails() -> None:
    lab = _load_lab("ai-103/labs/lab01_foundry_setup_and_security.py", "test_ai103_lab01")
    result = lab.run_lab()
    assert result["mode"] == "offline"
    plans = result["plans"]
    assert plans[0].model_tier == "SLM (Small Language Model)"
    assert "PTU" in plans[1].deployment_sku
    assert "Content Understanding" in plans[2].foundry_service

    # Third 300-token request exceeds 1000 TPM cap (400 + 400 + 300 = 1100).
    assert result["quota_checks"][0][0] is True
    assert result["quota_checks"][1][0] is True
    assert result["quota_checks"][2][0] is False

    decisions = [e.decision for e in result["audit_events"]]
    assert decisions == ["ALLOW", "BLOCK", "ESCALATE_HITL", "BLOCK"]
    assert "[REDACTED_EMAIL]" in result["audit_events"][0].redacted_input


def test_ai103_lab02_foundry_v2_agents_hitl_and_tracing() -> None:
    lab = _load_lab("ai-103/labs/lab02_foundry_agents_and_rag.py", "test_ai103_lab02")
    result = lab.run_lab()
    assert result["mode"] == "offline"
    assert result["agent_version"] == "1"
    assert "Paris" in result["turn2_output"]
    statuses = [(r["tool"], r["status"]) for r in result["tool_results"]]
    assert ("search_kb", "OK") in statuses
    assert ("issue_refund", "PENDING_APPROVAL") in statuses
    assert ("issue_refund", "EXECUTED") in statuses
    assert "Critic review:" in result["reflection"]["critique"]
    assert len(result["spans"]) >= 4


def test_ai103_lab03_vision_watermark_and_indirect_injection() -> None:
    lab = _load_lab("ai-103/labs/lab03_multimodal_vision_safety.py", "test_ai103_lab03")
    result = lab.run_lab()
    assert result["mode"] == "offline"
    assert result["png_size_bytes"] > 200
    assert len(result["accessibility"]["concise_alt_text"]) <= 125
    assert result["pro_mode"].confidence > result["single_task"].confidence

    actions = [c["risk_action"] for c in result["ocr_checks"]]
    assert actions == ["QUARANTINE_AND_ALERT", "BLOCK_PUBLICATION", "ALLOW"]
    assert result["ocr_checks"][0]["prompt_injection_detected"] is True


def test_ai103_lab04_structured_text_translation_and_speech() -> None:
    lab = _load_lab("ai-103/labs/lab04_text_and_speech_pipelines.py", "test_ai103_lab04")
    result = lab.run_lab()
    report = result["report"]
    assert report.pii_redacted is True
    assert report.sentiment == "mixed"
    assert "GDPR" in report.entities
    assert "Custom Translator" in result["route_bulk"]["service"]
    assert "LLM" in result["route_brand"]["service"]
    assert "Microsoft Foundry" in result["speech_turn"]["stt_boosted"]
    assert "Foundry Agents" in result["speech_turn"]["stt_boosted"]


def test_ai103_lab05_content_understanding_and_hybrid_rrf() -> None:
    lab = _load_lab("ai-103/labs/lab05_info_extraction_and_search.py", "test_ai103_lab05")
    result = lab.run_lab()
    assert result["extraction"].fields["InvoiceId"] == "INV-8841"
    assert result["extraction"].fields["InvoiceTotal"] == 2400.0
    assert "RBAC" in result["hybrid_hits"][0][0].title
