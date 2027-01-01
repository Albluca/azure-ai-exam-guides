"""AI-300 Domain 3 Lab: Design & Implement GenAIOps Infrastructure (20-25%).

Demonstrates:
  1. Hosting & capacity planning: Serverless API (MaaS / PAYG) vs Managed Compute
     vs Provisioned Throughput Units (PTUs).
  2. Model deployment lifecycle manager (blue/green promotion, deprecation warnings,
     safe fallback routing).
  3. Git-friendly `.prompty`-style prompt registry with YAML frontmatter versioning,
     variant A/B score comparison, and promotion gate.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from common.runtime import get_execution_mode, print_lab_header  # noqa: E402


def plan_genai_hosting(
    *,
    requests_per_minute: float,
    avg_input_tokens: int,
    avg_output_tokens: int,
    requires_custom_weights: bool = False,
    strict_p99_latency_sla: bool = False,
    input_usd_per_1m: float = 1.50,
    output_usd_per_1m: float = 6.00,
    ptu_monthly_usd: float = 2600.0,
) -> dict[str, Any]:
    """Compare Serverless API (PAYG), Managed Compute, and PTU hosting options."""
    monthly_requests = requests_per_minute * 60 * 24 * 30
    monthly_in_m = (monthly_requests * avg_input_tokens) / 1_000_000
    monthly_out_m = (monthly_requests * avg_output_tokens) / 1_000_000
    payg_cost = monthly_in_m * input_usd_per_1m + monthly_out_m * output_usd_per_1m
    peak_tps = (requests_per_minute * (avg_input_tokens + avg_output_tokens)) / 60.0

    if requires_custom_weights:
        choice = "Managed Compute (Online Endpoint)"
        reason = "Custom open-weight or adapter-heavy model requires dedicated GPU compute."
        est_monthly = 1850.0
    elif strict_p99_latency_sla and payg_cost >= ptu_monthly_usd * 0.75:
        choice = "Provisioned Throughput Units (PTU)"
        reason = "High sustained volume + strict p99 SLA makes reserved PTU predictable and cost-effective."
        est_monthly = ptu_monthly_usd
    else:
        choice = "Serverless API (MaaS / Pay-As-You-Go)"
        reason = "Bursty or moderate volume avoids idle GPU/PTU reservation spend."
        est_monthly = payg_cost

    return {
        "recommended_option": choice,
        "reason": reason,
        "monthly_input_tokens_m": round(monthly_in_m, 2),
        "monthly_output_tokens_m": round(monthly_out_m, 2),
        "avg_tokens_per_sec": round(peak_tps, 1),
        "payg_monthly_usd": round(payg_cost, 2),
        "ptu_monthly_usd": round(ptu_monthly_usd, 2),
        "estimated_monthly_usd": round(est_monthly, 2),
    }


@dataclass(frozen=True)
class ModelDeployment:
    """Represents a versioned foundation model deployment in Foundry."""

    name: str
    model: str
    version: str
    lifecycle_status: str  # "GenerallyAvailable" | "Deprecating" | "Retired"
    traffic_pct: int


def check_deployment_health(deployments: list[ModelDeployment]) -> dict[str, Any]:
    """Detect deprecating/retired deployments (mirrors Bicep ServiceModelDeprecating)."""
    alerts = [
        f"ALERT: Deployment '{d.name}' ({d.model} v{d.version}) is {d.lifecycle_status}; migrate traffic."
        for d in deployments
        if d.lifecycle_status in {"Deprecating", "Retired"}
    ]
    total_traffic = sum(d.traffic_pct for d in deployments)
    return {
        "total_traffic_pct": total_traffic,
        "traffic_valid": total_traffic == 100,
        "alerts": alerts,
        "safe_to_promote": total_traffic == 100 and not any("Retired" in a for a in alerts),
    }


@dataclass(frozen=True)
class PromptVersion:
    """Git-versioned `.prompty`-style prompt asset."""

    name: str
    version: str
    model: str
    temperature: float
    system_template: str
    user_template: str
    groundedness_score: float
    avg_latency_ms: float

    def to_prompty_text(self) -> str:
        frontmatter = yaml.safe_dump(
            {
                "name": self.name,
                "version": self.version,
                "model": {
                    "api": "responses",
                    "configuration": {"deployment": self.model},
                    "parameters": {"temperature": self.temperature},
                },
            },
            sort_keys=False,
        )
        return (
            f"---\n{frontmatter}---\n\n"
            f"system:\n{self.system_template}\n\n"
            f"user:\n{self.user_template}\n"
        )


def compare_and_select_prompt_variant(
    variants: list[PromptVersion],
    min_groundedness: float = 4.0,
) -> dict[str, Any]:
    """Select the winning Git-tracked prompt variant passing the quality gate."""
    eligible = [v for v in variants if v.groundedness_score >= min_groundedness]
    if not eligible:
        return {"promoted": None, "reason": "No prompt variant passed groundedness gate."}
    winner = max(eligible, key=lambda v: (v.groundedness_score, -v.avg_latency_ms))
    return {
        "promoted": f"{winner.name}@{winner.version}",
        "groundedness_score": winner.groundedness_score,
        "avg_latency_ms": winner.avg_latency_ms,
        "reason": "Highest groundedness score with lowest latency tie-breaker.",
    }


def run_lab() -> dict[str, Any]:
    ctx = get_execution_mode(
        required_env_vars=["FOUNDRY_PROJECT_ENDPOINT"],
        required_modules=["azure.ai.projects", "azure.identity"],
    )
    print_lab_header(
        "AI-300",
        "Domain 3 (20-25%)",
        "GenAIOps Hosting (MaaS vs PTU), Lifecycle & .prompty Versioning",
        ctx,
    )

    low_vol = plan_genai_hosting(
        requests_per_minute=20,
        avg_input_tokens=600,
        avg_output_tokens=200,
    )
    high_vol = plan_genai_hosting(
        requests_per_minute=450,
        avg_input_tokens=1200,
        avg_output_tokens=400,
        strict_p99_latency_sla=True,
    )
    print("\n[1] Hosting Cost & Capacity Plans:")
    print(f"  - Low vol  : {low_vol['recommended_option']} (${low_vol['estimated_monthly_usd']}/mo)")
    print(f"  - High vol : {high_vol['recommended_option']} (${high_vol['estimated_monthly_usd']}/mo)")

    deployments = [
        ModelDeployment("prod-blue", "gpt-4.1", "2025-04-14", "Deprecating", 80),
        ModelDeployment("prod-green", "gpt-5-mini", "2026-01-01", "GenerallyAvailable", 20),
    ]
    health = check_deployment_health(deployments)
    print("\n[2] Model Lifecycle Check:")
    print(f"  - Traffic valid={health['traffic_valid']}, safe_to_promote={health['safe_to_promote']}")
    for alert in health["alerts"]:
        print(f"  - {alert}")

    variants = [
        PromptVersion(
            name="rag_support",
            version="v1.0",
            model="gpt-5-mini",
            temperature=0.7,
            system_template="Answer the user question.",
            user_template="{{query}}",
            groundedness_score=3.4,
            avg_latency_ms=420,
        ),
        PromptVersion(
            name="rag_support",
            version="v1.1",
            model="gpt-5-mini",
            temperature=0.0,
            system_template="Answer ONLY using the provided context. Cite source IDs.",
            user_template="Context:\n{{context}}\n\nQuestion: {{query}}",
            groundedness_score=4.6,
            avg_latency_ms=390,
        ),
    ]
    decision = compare_and_select_prompt_variant(variants)
    print(f"\n[3] Prompt Variant Gate Decision: {decision}")
    print("\n[4] Promoted .prompty File Preview:\n" + variants[1].to_prompty_text())

    return {
        "mode": ctx.mode,
        "low_vol": low_vol,
        "high_vol": high_vol,
        "deployment_health": health,
        "prompt_decision": decision,
    }


if __name__ == "__main__":
    run_lab()
