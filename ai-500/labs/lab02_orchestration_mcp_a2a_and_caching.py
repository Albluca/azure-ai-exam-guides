"""AI-500 Domain 2 Lab: Develop Multi-Agent Solutions in Azure (30-35%).

Demonstrates:
  1. Reusable Middleware Chain (Logging, Authorization, Exception Fallback).
  2. Simulated MCP Server/Client (tool schema validation + result quality check)
     and A2A AgentCard + cross-agent task handoff.
  3. All 4 core multi-agent orchestration patterns (mirroring Microsoft Agent
     Framework 1.0 `Workflow` & LangGraph topologies):
       - Sequential (`Intake -> Compliance -> Responder`)
       - Parallel (`asyncio.gather` fan-out with Semaphore + fan-in synthesis)
       - Hub-and-Spoke / Orchestrator-Subagent (dynamic routing + HITL override)
       - Peer-to-Peer (bounded Author <-> Reviewer critique loop)
  4. Context compaction preserving pinned entities while summarizing older turns.
  5. 3-tier caching engine (exact response, prompt-prefix hit, TF-IDF semantic cache).
"""

from __future__ import annotations

import asyncio
import hashlib
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from common.runtime import get_execution_mode, print_lab_header  # noqa: E402


# ---------------------------------------------------------------------------
# 1. Middleware Chain (Logging, Authorization, Exception Fallback)
# ---------------------------------------------------------------------------
class MiddlewareChain:
    """Composable middleware wrapping agent/tool executions."""

    def __init__(self, allowed_roles: set[str]) -> None:
        self.allowed_roles = allowed_roles
        self.logs: list[str] = []

    def invoke(self, context: dict[str, Any], handler: Callable[[dict[str, Any]], Any]) -> dict[str, Any]:
        role = context.get("role", "guest")
        action = context.get("action", "unknown")
        self.logs.append(f"START action={action} role={role}")
        if role not in self.allowed_roles:
            self.logs.append(f"AUTH_DENY action={action} role={role}")
            return {"status": "DENIED", "error": f"Role '{role}' not authorized for '{action}'."}
        try:
            result = handler(context)
            self.logs.append(f"OK action={action}")
            return {"status": "OK", "result": result}
        except Exception as exc:  # noqa: BLE001
            self.logs.append(f"FALLBACK action={action} err={type(exc).__name__}")
            return {"status": "FALLBACK", "error": str(exc), "result": "safe-default-response"}


# ---------------------------------------------------------------------------
# 2. MCP Server/Client & A2A AgentCard / Task Handoff
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class MCPToolSpec:
    name: str
    required_args: tuple[str, ...]
    handler: Callable[[dict[str, Any]], Any]


class MockMCPServer:
    """Offline MCP server exposing discoverable, schema-validated tools."""

    def __init__(self, server_name: str) -> None:
        self.server_name = server_name
        self._tools: dict[str, MCPToolSpec] = {}

    def register_tool(self, spec: MCPToolSpec) -> None:
        self._tools[spec.name] = spec

    def list_tools(self) -> list[dict[str, Any]]:
        return [{"name": t.name, "required_args": list(t.required_args)} for t in self._tools.values()]

    def call_tool(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        spec = self._tools.get(name)
        if spec is None:
            return {"ok": False, "error": f"Unknown MCP tool '{name}'"}
        missing = [k for k in spec.required_args if k not in args]
        if missing:
            return {"ok": False, "error": f"Schema validation failed; missing args: {missing}"}
        output = spec.handler(args)
        if output is None or (isinstance(output, str) and not output.strip()):
            return {"ok": False, "error": "Tool result quality check failed: empty output"}
        return {"ok": True, "server": self.server_name, "tool": name, "output": output}


@dataclass(frozen=True)
class AgentCard:
    """A2A discovery card describing a remote agent's capabilities & auth scheme."""

    name: str
    endpoint: str
    skills: tuple[str, ...]
    auth_scheme: str = "OAuth2-OBO"


class A2ARouter:
    """Routes cross-agent task handoffs using published A2A AgentCards."""

    def __init__(self) -> None:
        self._cards: dict[str, AgentCard] = {}

    def register_card(self, card: AgentCard) -> None:
        self._cards[card.name] = card

    def delegate(self, target_skill: str, payload: dict[str, Any]) -> dict[str, Any]:
        for card in self._cards.values():
            if target_skill in card.skills:
                return {
                    "protocol": "A2A",
                    "target_agent": card.name,
                    "endpoint": card.endpoint,
                    "auth_scheme": card.auth_scheme,
                    "status": "COMPLETED",
                    "result": f"[{card.name}] handled skill '{target_skill}' for {payload.get('task_id')}",
                }
        return {"protocol": "A2A", "status": "UNROUTABLE", "skill": target_skill}


# ---------------------------------------------------------------------------
# 3. Four Core Multi-Agent Orchestration Patterns
# ---------------------------------------------------------------------------
def run_sequential_workflow(request: str) -> list[str]:
    """Sequential pipeline: Intake -> Compliance -> Responder."""
    intake = f"Normalized({request})"
    compliance = f"PolicyChecked[{intake}]"
    responder = f"FinalAnswer[{compliance}]"
    return [intake, compliance, responder]


async def run_parallel_fanout(query: str, max_concurrency: int = 2) -> dict[str, Any]:
    """Parallel fan-out/fan-in with bounded Semaphore concurrency control."""
    sem = asyncio.Semaphore(max_concurrency)

    async def specialist(name: str) -> tuple[str, str]:
        async with sem:
            await asyncio.sleep(0.01)
            return name, f"{name}: verified '{query}'"

    results = await asyncio.gather(
        specialist("RiskAgent"),
        specialist("PolicyAgent"),
        specialist("PricingAgent"),
    )
    return {
        "pattern": "parallel_fanout",
        "max_concurrency": max_concurrency,
        "outputs": dict(results),
        "synthesis": " | ".join(msg for _, msg in results),
    }


def run_hub_and_spoke(
    intent: str,
    *,
    amount_usd: float = 0.0,
    hitl_approved: bool = False,
) -> dict[str, Any]:
    """Orchestrator-subagent router with HITL approval gate for high-value actions."""
    routes = {
        "refund": "BillingAgent",
        "outage": "IncidentAgent",
        "contract": "LegalAgent",
    }
    specialist = routes.get(intent, "GeneralistAgent")
    if intent == "refund" and amount_usd > 500 and not hitl_approved:
        return {
            "pattern": "hub_and_spoke",
            "routed_to": specialist,
            "status": "PAUSED_FOR_HITL",
            "reason": f"Refund ${amount_usd:.2f} exceeds $500 autonomous threshold.",
        }
    return {
        "pattern": "hub_and_spoke",
        "routed_to": specialist,
        "status": "COMPLETED",
    }


def run_peer_to_peer_critique(draft_topic: str, max_rounds: int = 2) -> dict[str, Any]:
    """Bounded peer-to-peer Author <-> Reviewer critique loop."""
    draft = f"Draft v0 on {draft_topic}"
    rounds = 0
    for round_idx in range(1, max_rounds + 1):
        rounds = round_idx
        critique = "approved" if round_idx == max_rounds else "add zero-trust RBAC detail"
        if critique == "approved":
            break
        draft = f"{draft} + [{critique}]"
    return {"pattern": "peer_to_peer", "rounds": rounds, "final_draft": draft}


# ---------------------------------------------------------------------------
# 4. Context Compaction (preserving pinned facts)
# ---------------------------------------------------------------------------
def compact_context_window(
    turns: list[dict[str, str]],
    *,
    max_recent_turns: int = 2,
    pinned_keywords: tuple[str, ...] = ("constraint:", "id:", "policy:"),
) -> dict[str, Any]:
    """Compact older turns into a summary while preserving pinned facts verbatim."""
    if len(turns) <= max_recent_turns:
        return {"pinned_facts": [], "summary": "", "recent_turns": turns}

    older = turns[:-max_recent_turns]
    recent = turns[-max_recent_turns:]
    pinned = [
        t["content"]
        for t in older
        if any(kw in t["content"].lower() for kw in pinned_keywords)
    ]
    summary = f"Compressed {len(older)} earlier turn(s) preserving {len(pinned)} pinned fact(s)."
    return {"pinned_facts": pinned, "summary": summary, "recent_turns": recent}


# ---------------------------------------------------------------------------
# 5. Three-Tier Caching Engine (Exact, Prompt Prefix, Semantic TF-IDF)
# ---------------------------------------------------------------------------
class MultiTierCache:
    """Combines exact response cache, prompt prefix cache, and semantic similarity cache."""

    def __init__(self, semantic_threshold: float = 0.72) -> None:
        self.semantic_threshold = semantic_threshold
        self._exact: dict[str, str] = {}
        self._prefixes: set[str] = set()
        self._semantic_entries: list[tuple[str, str]] = []

    @staticmethod
    def _hash(text: str) -> str:
        return hashlib.sha256(text.strip().lower().encode("utf-8")).hexdigest()[:16]

    def put(self, system_prefix: str, query: str, response: str) -> None:
        self._prefixes.add(self._hash(system_prefix))
        self._exact[self._hash(query)] = response
        self._semantic_entries.append((query, response))

    def lookup(self, system_prefix: str, query: str) -> dict[str, Any]:
        prefix_hit = self._hash(system_prefix) in self._prefixes
        exact_key = self._hash(query)
        if exact_key in self._exact:
            return {"hit_type": "EXACT", "prefix_hit": prefix_hit, "response": self._exact[exact_key]}

        if self._semantic_entries:
            corpus = [q for q, _ in self._semantic_entries] + [query]
            vec = TfidfVectorizer(ngram_range=(1, 1), stop_words="english")
            mat = vec.fit_transform(corpus)
            sims = (mat[:-1] @ mat[-1].T).toarray().ravel()
            best_idx = int(np.argmax(sims))
            best_score = float(sims[best_idx])
            if best_score >= self.semantic_threshold:
                return {
                    "hit_type": "SEMANTIC",
                    "prefix_hit": prefix_hit,
                    "similarity": round(best_score, 3),
                    "response": self._semantic_entries[best_idx][1],
                }
        return {"hit_type": "MISS", "prefix_hit": prefix_hit, "response": None}


def run_lab() -> dict[str, Any]:
    ctx = get_execution_mode(
        required_env_vars=["FOUNDRY_PROJECT_ENDPOINT"],
        required_modules=["azure.ai.projects", "azure.identity"],
    )
    print_lab_header(
        "AI-500",
        "Domain 2 (30-35%)",
        "Orchestration Patterns, MCP, A2A, Compaction & 3-Tier Cache",
        ctx,
    )

    mw = MiddlewareChain(allowed_roles={"agent-runtime"})
    mw_ok = mw.invoke({"role": "agent-runtime", "action": "lookup_policy"}, lambda c: f"done:{c['action']}")
    mw_deny = mw.invoke({"role": "untrusted", "action": "lookup_policy"}, lambda c: "should-not-run")
    print(f"\n[1] Middleware: ok={mw_ok['status']}, denied={mw_deny['status']}")

    mcp = MockMCPServer("enterprise-kb-mcp")
    mcp.register_tool(
        MCPToolSpec(
            name="get_sla",
            required_args=("service_id",),
            handler=lambda a: f"SLA for {a['service_id']} is 99.95%",
        )
    )
    mcp_ok = mcp.call_tool("get_sla", {"service_id": "foundry-prod"})
    mcp_bad = mcp.call_tool("get_sla", {})
    print(f"[2] MCP Tool Calls: valid_ok={mcp_ok['ok']}, missing_arg_ok={mcp_bad['ok']}")

    a2a = A2ARouter()
    a2a.register_card(AgentCard(name="PartnerClaimsAgent", endpoint="https://partner.example/a2a", skills=("claims_adjudication",)))
    a2a_res = a2a.delegate("claims_adjudication", {"task_id": "CLM-902"})
    print(f"[3] A2A Delegation: {a2a_res['target_agent']} -> {a2a_res['status']}")

    seq = run_sequential_workflow("claim-902")
    par = asyncio.run(run_parallel_fanout("claim-902", max_concurrency=2))
    hub_paused = run_hub_and_spoke("refund", amount_usd=1200.0, hitl_approved=False)
    p2p = run_peer_to_peer_critique("A2A security", max_rounds=2)
    print(f"[4] Patterns: seq={len(seq)} stages | par={len(par['outputs'])} agents | hub={hub_paused['status']} | p2p_rounds={p2p['rounds']}")

    turns = [
        {"role": "user", "content": "CONSTRAINT: Keep all data inside EU region."},
        {"role": "user", "content": "ID: Customer ACCT-7782."},
        {"role": "assistant", "content": "Acknowledged, checking EU records."},
        {"role": "user", "content": "Summarize current status."},
    ]
    compacted = compact_context_window(turns, max_recent_turns=2)
    print(f"[5] Context Compaction: pinned={len(compacted['pinned_facts'])}, recent={len(compacted['recent_turns'])}")

    cache = MultiTierCache(semantic_threshold=0.60)
    sys_prefix = "You are a concise Azure multi-agent compliance assistant."
    cache.put(sys_prefix, "What is the refund HITL approval threshold?", "Refunds over $500 require human approval.")
    cache_exact = cache.lookup(sys_prefix, "What is the refund HITL approval threshold?")
    cache_semantic = cache.lookup(sys_prefix, "What is the HITL approval threshold for refunds?")
    print(f"[6] 3-Tier Cache: exact={cache_exact['hit_type']} | semantic={cache_semantic['hit_type']} (prefix_hit={cache_semantic['prefix_hit']})")

    return {
        "mode": ctx.mode,
        "middleware": {"ok": mw_ok, "deny": mw_deny},
        "mcp": {"ok": mcp_ok, "bad": mcp_bad},
        "a2a": a2a_res,
        "patterns": {"sequential": seq, "parallel": par, "hub": hub_paused, "p2p": p2p},
        "compacted": compacted,
        "cache": {"exact": cache_exact, "semantic": cache_semantic},
    }


if __name__ == "__main__":
    run_lab()
