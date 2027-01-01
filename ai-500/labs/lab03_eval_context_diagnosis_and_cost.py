"""AI-500 Domain 3 Lab: Evaluate, Optimize & Monitor Multi-Agent Solutions (20-25%).

Demonstrates:
  1. Component-level multi-agent evaluator scoring Memory Recall, Knowledge
     Grounding, Tool Selection Accuracy, and Task Adherence (+ LLM-as-a-Judge rubric).
  2. Programmatic diagnostics for all 4 exam-named context window failure modes:
       - `sliding_window_amnesia`
       - `summary_drift`
       - `vector_only_recall`
       - `entity_continuity_loss`
  3. Runaway loop & token-budget circuit breaker (`AgentBudgetGuard`).
  4. Cross-agent OpenTelemetry correlation & Cost Chargeback Ledger by tenant/dept.
"""

from __future__ import annotations

import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from opentelemetry import trace

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from common.runtime import get_execution_mode, print_lab_header  # noqa: E402


def _word_set(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if len(t) > 2}


def evaluate_multi_agent_run(
    *,
    expected_memory_facts: list[str],
    recalled_memory_text: str,
    context_text: str,
    final_response: str,
    expected_tools: list[str],
    called_tools: list[str],
    required_task_keywords: list[str],
) -> dict[str, Any]:
    """Score all 4 multi-agent layers independently plus composite judge rubric."""
    mem_hits = sum(1 for f in expected_memory_facts if f.lower() in recalled_memory_text.lower())
    memory_recall = mem_hits / max(1, len(expected_memory_facts))

    resp_words = _word_set(final_response)
    ctx_words = _word_set(context_text)
    knowledge_grounding = len(resp_words & ctx_words) / max(1, len(resp_words))

    exp_set = set(expected_tools)
    got_set = set(called_tools)
    tool_accuracy = len(exp_set & got_set) / max(1, len(exp_set | got_set))

    task_hits = sum(1 for kw in required_task_keywords if kw.lower() in final_response.lower())
    task_adherence = task_hits / max(1, len(required_task_keywords))

    # LLM-as-a-judge style composite score scaled 1.0 - 5.0
    composite = 1.0 + 4.0 * (
        0.25 * memory_recall
        + 0.30 * knowledge_grounding
        + 0.25 * tool_accuracy
        + 0.20 * task_adherence
    )
    return {
        "memory_recall": round(memory_recall, 3),
        "knowledge_grounding": round(knowledge_grounding, 3),
        "tool_selection_accuracy": round(tool_accuracy, 3),
        "task_adherence": round(task_adherence, 3),
        "judge_rubric_score_1_to_5": round(composite, 2),
    }


def diagnose_context_window(
    *,
    early_constraints: list[str],
    active_window_text: str,
    original_facts: dict[str, str],
    summary_text: str,
    exact_entity_ids: list[str],
    retrieval_mode: str,
    handoff_message: str,
) -> list[dict[str, str]]:
    """Detect all 4 AI-500 context window failure modes."""
    findings: list[dict[str, str]] = []

    dropped = [c for c in early_constraints if c.lower() not in active_window_text.lower()]
    if dropped:
        findings.append(
            {
                "mode": "sliding_window_amnesia",
                "detail": f"Dropped early constraint(s): {dropped}",
                "fix": "Pin system/constraint tokens outside the rolling window.",
            }
        )

    mutated = [
        k
        for k, expected_val in original_facts.items()
        if not re.search(rf"\b{re.escape(expected_val)}\b", summary_text)
    ]
    if mutated:
        findings.append(
            {
                "mode": "summary_drift",
                "detail": f"Summarizer altered/dropped exact fact keys: {mutated}",
                "fix": "Store authoritative numeric/policy facts in structured state, not prose summaries.",
            }
        )

    if retrieval_mode == "vector_only":
        missing_ids = [eid for eid in exact_entity_ids if eid not in active_window_text]
        if missing_ids:
            findings.append(
                {
                    "mode": "vector_only_recall",
                    "detail": f"Exact identifier(s) missed with vector-only search: {missing_ids}",
                    "fix": "Switch to hybrid search (BM25 + dense vectors + RRF).",
                }
            )

    ambiguous_pronouns = bool(re.search(r"\b(?:it|they|this one|that account)\b", handoff_message.lower()))
    has_explicit_id = any(eid in handoff_message for eid in exact_entity_ids)
    if ambiguous_pronouns and not has_explicit_id:
        findings.append(
            {
                "mode": "entity_continuity_loss",
                "detail": f"Handoff uses pronoun without explicit entity ID: '{handoff_message}'",
                "fix": "Inject canonical entity IDs into structured handoff envelopes.",
            }
        )

    return findings


@dataclass
class AgentBudgetGuard:
    """Loop-control & token-budget circuit breaker preventing runaway multi-agent cost."""

    max_steps: int
    max_tool_calls: int
    max_tokens: int
    steps_used: int = 0
    tool_calls_used: int = 0
    tokens_used: int = 0

    def check_and_consume(self, *, tokens: int, tool_calls: int = 0) -> tuple[bool, str]:
        if self.steps_used + 1 > self.max_steps:
            return False, f"CIRCUIT_OPEN: max_steps ({self.max_steps}) reached"
        if self.tool_calls_used + tool_calls > self.max_tool_calls:
            return False, f"CIRCUIT_OPEN: max_tool_calls ({self.max_tool_calls}) reached"
        if self.tokens_used + tokens > self.max_tokens:
            return False, f"CIRCUIT_OPEN: max_tokens ({self.max_tokens}) reached"
        self.steps_used += 1
        self.tool_calls_used += tool_calls
        self.tokens_used += tokens
        return True, "OK"


class CostChargebackLedger:
    """Aggregates multi-agent token usage & USD by correlation_id, tenant, and department."""

    def __init__(self, usd_per_1k_tokens: float = 0.002, dept_quota_usd: float = 0.05) -> None:
        self.usd_per_1k_tokens = usd_per_1k_tokens
        self.dept_quota_usd = dept_quota_usd
        self._by_dept: dict[str, float] = defaultdict(float)
        self._by_trace: dict[str, int] = defaultdict(int)
        self._tracer = trace.get_tracer("ai500.multiagent.obs")

    def record(self, *, correlation_id: str, agent_id: str, department: str, tokens: int) -> dict[str, Any]:
        cost = (tokens / 1000.0) * self.usd_per_1k_tokens
        self._by_dept[department] += cost
        self._by_trace[correlation_id] += tokens
        with self._tracer.start_as_current_span(f"agent.hop.{agent_id}") as span:
            span.set_attribute("correlation.id", correlation_id)
            span.set_attribute("gen_ai.usage.total_tokens", tokens)
            span.set_attribute("chargeback.department", department)
        return {
            "correlation_id": correlation_id,
            "department_total_usd": round(self._by_dept[department], 6),
            "quota_exceeded": self._by_dept[department] > self.dept_quota_usd,
        }

    def summary(self) -> dict[str, Any]:
        return {
            "cost_by_department_usd": {k: round(v, 6) for k, v in self._by_dept.items()},
            "tokens_by_correlation_id": dict(self._by_trace),
        }


def run_lab() -> dict[str, Any]:
    ctx = get_execution_mode(
        required_env_vars=["FOUNDRY_PROJECT_ENDPOINT"],
        required_modules=["azure.ai.projects", "azure.identity"],
    )
    print_lab_header(
        "AI-500",
        "Domain 3 (20-25%)",
        "Component Eval, Context Diagnostics, Loop Breaker & Chargebacks",
        ctx,
    )

    eval_scores = evaluate_multi_agent_run(
        expected_memory_facts=["EU residency", "HITL over 500"],
        recalled_memory_text="Tenant requires EU residency and HITL over 500 for payouts.",
        context_text="Refunds above 500 USD require supervisor HITL approval and EU residency compliance.",
        final_response="Refunds above 500 USD require supervisor HITL approval under EU residency compliance.",
        expected_tools=["search_policy", "create_approval"],
        called_tools=["search_policy", "create_approval"],
        required_task_keywords=["HITL", "EU"],
    )
    print(f"\n[1] Component Evaluation Scores: {eval_scores}")

    diag = diagnose_context_window(
        early_constraints=["Never disclose PII"],
        active_window_text="Customer asked for status update on order.",
        original_facts={"cap_usd": "500"},
        summary_text="Customer has a payout cap of 5000.",
        exact_entity_ids=["ACCT-9921"],
        retrieval_mode="vector_only",
        handoff_message="Please escalate it for review immediately.",
    )
    print(f"\n[2] Context Diagnostics Detected ({len(diag)} modes):")
    for item in diag:
        print(f"  - {item['mode']}: {item['detail']}")

    guard = AgentBudgetGuard(max_steps=3, max_tool_calls=2, max_tokens=1500)
    checks = [
        guard.check_and_consume(tokens=500, tool_calls=1),
        guard.check_and_consume(tokens=500, tool_calls=1),
        guard.check_and_consume(tokens=600, tool_calls=0),  # trips max_tokens!
    ]
    print(f"\n[3] Loop/Budget Circuit Breaker: {checks}")

    ledger = CostChargebackLedger(usd_per_1k_tokens=0.002, dept_quota_usd=0.003)
    ledger.record(correlation_id="corr-101", agent_id="router", department="finops", tokens=600)
    last_entry = ledger.record(correlation_id="corr-101", agent_id="billing", department="finops", tokens=1200)
    print(f"\n[4] Chargeback Summary: {ledger.summary()} | quota_exceeded={last_entry['quota_exceeded']}")

    return {
        "mode": ctx.mode,
        "eval_scores": eval_scores,
        "diagnostics": diag,
        "budget_checks": checks,
        "chargeback": ledger.summary(),
        "quota_exceeded": last_entry["quota_exceeded"],
    }


if __name__ == "__main__":
    run_lab()
