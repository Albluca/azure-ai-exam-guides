"""AI-500 Domain 1 Lab: Architect Multi-Agent Solutions (15-20%).

Demonstrates:
  1. Protocol & Azure compute selection:
       - Protocol: MCP (agent-to-tool/knowledge) vs A2A (agent-to-agent delegation)
         vs Azure Service Bus / Event Grid (async decoupled fan-out).
       - Compute: Foundry Agent Service vs Container Apps vs Azure Functions vs AKS.
  2. Zero Trust agent identity registry enforcing per-agent allowed peers/tools
     and blocking lateral movement between agents.
  3. Multi-tier tenant-isolated memory store (`session_state`, `shared_team_state`,
     `long_term_semantic_memory`) with TTL eviction.
  4. Deterministic `AgentReplayRecorder` for reproducible debugging & audit replay.
"""

from __future__ import annotations

import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from common.runtime import get_execution_mode, print_lab_header  # noqa: E402


@dataclass(frozen=True)
class ArchitectureRequirement:
    """Inputs for selecting multi-agent communication protocol and hosting compute."""

    interaction_type: str  # "agent_to_tool" | "agent_to_agent" | "async_event"
    cross_vendor_or_trust_boundary: bool = False
    long_running_stateful_orchestrator: bool = True
    event_driven_short_burst: bool = False
    needs_custom_gpu_or_kernel: bool = False


def select_protocol_and_compute(req: ArchitectureRequirement) -> dict[str, str]:
    """Recommend communication protocol and Azure compute target for multi-agent workloads."""
    if req.interaction_type == "agent_to_tool":
        protocol = "Model Context Protocol (MCP)"
        protocol_reason = "Standardized discovery and invocation of external tools and knowledge sources."
    elif req.interaction_type == "async_event":
        protocol = "Azure Service Bus / Event Grid"
        protocol_reason = "Decoupled, durable pub/sub messaging with dead-letter queues for async fan-out."
    elif req.cross_vendor_or_trust_boundary:
        protocol = "Agent2Agent (A2A) Protocol"
        protocol_reason = "Interoperable agent-to-agent task delegation across trust or vendor boundaries."
    else:
        protocol = "In-Process Microsoft Agent Framework Workflow (optional A2A for remote peers)"
        protocol_reason = "Lowest latency for co-located agents sharing a single trust boundary."

    if req.needs_custom_gpu_or_kernel:
        compute = "Azure Kubernetes Service (AKS)"
        compute_reason = "Full node/GPU scheduling, custom networking, and daemonset control."
    elif req.event_driven_short_burst and not req.long_running_stateful_orchestrator:
        compute = "Azure Functions"
        compute_reason = "Serverless scale-to-zero execution for short MCP tool endpoints or event triggers."
    elif req.long_running_stateful_orchestrator:
        compute = "Microsoft Foundry Agent Service / Azure Container Apps"
        compute_reason = "Managed runtime or elastic containers with KEDA scaling for multi-step workflows."
    else:
        compute = "Microsoft Foundry Agent Service"
        compute_reason = "Fully managed lifecycle, built-in thread state, and Foundry observability."

    return {
        "protocol": protocol,
        "protocol_reason": protocol_reason,
        "compute": compute,
        "compute_reason": compute_reason,
    }


@dataclass(frozen=True)
class AgentIdentitySpec:
    """Zero Trust per-agent identity, persona scope, and lateral-movement boundary."""

    agent_id: str
    entra_object_id: str
    persona: str
    autonomy_level: str  # "advisory" | "semi-autonomous" | "autonomous-bounded"
    allowed_peers: frozenset[str] = field(default_factory=frozenset)
    allowed_tools: frozenset[str] = field(default_factory=frozenset)


class ZeroTrustAgentRegistry:
    """Enforces explicit peer-to-peer and tool allowlists to prevent lateral movement."""

    def __init__(self) -> None:
        self._agents: dict[str, AgentIdentitySpec] = {}

    def register(self, spec: AgentIdentitySpec) -> None:
        self._agents[spec.agent_id] = spec

    def authorize_peer_call(self, caller_id: str, target_id: str) -> tuple[bool, str]:
        caller = self._agents.get(caller_id)
        if caller is None:
            return False, f"DENIED: unknown caller identity '{caller_id}'"
        if target_id not in self._agents:
            return False, f"DENIED: unknown target agent '{target_id}'"
        if target_id not in caller.allowed_peers:
            return (
                False,
                f"DENIED (lateral movement blocked): '{caller_id}' cannot delegate to '{target_id}'",
            )
        return True, f"ALLOWED: '{caller_id}' -> '{target_id}'"

    def authorize_tool_call(self, caller_id: str, tool_name: str) -> tuple[bool, str]:
        caller = self._agents.get(caller_id)
        if caller is None:
            return False, f"DENIED: unknown caller identity '{caller_id}'"
        if tool_name not in caller.allowed_tools:
            return False, f"DENIED: '{caller_id}' lacks scope for tool '{tool_name}'"
        return True, f"ALLOWED: '{caller_id}' -> tool:{tool_name}"


@dataclass
class _MemoryRecord:
    key: str
    value: Any
    tenant_id: str
    expires_at: float | None = None

    def is_expired(self, now: float) -> bool:
        return self.expires_at is not None and now >= self.expires_at


class MultiTierMemoryStore:
    """Tenant-isolated 3-tier memory: session state, shared team state, long-term semantic memory."""

    def __init__(self) -> None:
        self._sessions: dict[tuple[str, str], list[_MemoryRecord]] = {}
        self._team_blackboard: dict[tuple[str, str], dict[str, _MemoryRecord]] = {}
        self._semantic_memory: dict[str, list[_MemoryRecord]] = {}

    def append_session_turn(
        self,
        *,
        tenant_id: str,
        session_id: str,
        role: str,
        content: str,
        ttl_seconds: float = 3600.0,
    ) -> None:
        key = (tenant_id, session_id)
        rec = _MemoryRecord(
            key=role,
            value=content,
            tenant_id=tenant_id,
            expires_at=time.time() + ttl_seconds,
        )
        self._sessions.setdefault(key, []).append(rec)

    def get_session_turns(self, *, tenant_id: str, session_id: str) -> list[dict[str, str]]:
        now = time.time()
        records = [r for r in self._sessions.get((tenant_id, session_id), []) if not r.is_expired(now)]
        self._sessions[(tenant_id, session_id)] = records
        return [{"role": r.key, "content": str(r.value)} for r in records]

    def write_team_state(
        self,
        *,
        tenant_id: str,
        workflow_id: str,
        slot: str,
        value: Any,
        ttl_seconds: float = 1800.0,
    ) -> None:
        board = self._team_blackboard.setdefault((tenant_id, workflow_id), {})
        board[slot] = _MemoryRecord(
            key=slot,
            value=value,
            tenant_id=tenant_id,
            expires_at=time.time() + ttl_seconds,
        )

    def read_team_state(self, *, tenant_id: str, workflow_id: str) -> dict[str, Any]:
        now = time.time()
        board = self._team_blackboard.get((tenant_id, workflow_id), {})
        active = {k: v for k, v in board.items() if not v.is_expired(now)}
        self._team_blackboard[(tenant_id, workflow_id)] = active
        return {k: v.value for k, v in active.items()}

    def store_semantic_fact(self, *, tenant_id: str, fact_id: str, text: str) -> None:
        self._semantic_memory.setdefault(tenant_id, []).append(
            _MemoryRecord(key=fact_id, value=text, tenant_id=tenant_id, expires_at=None)
        )

    def recall_semantic_facts(self, *, tenant_id: str, query: str, top_k: int = 2) -> list[dict[str, Any]]:
        """Tenant-scoped keyword-overlap recall simulating vector/hybrid long-term memory."""
        q_tokens = set(re.findall(r"[a-z0-9]+", query.lower()))
        scored: list[tuple[int, _MemoryRecord]] = []
        for rec in self._semantic_memory.get(tenant_id, []):
            doc_tokens = set(re.findall(r"[a-z0-9]+", str(rec.value).lower()))
            overlap = len(q_tokens & doc_tokens)
            if overlap > 0:
                scored.append((overlap, rec))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [{"fact_id": r.key, "text": r.value, "score": s} for s, r in scored[:top_k]]


class AgentReplayRecorder:
    """Captures deterministic execution events for reproducible debugging and replay."""

    def __init__(self, workflow_id: str) -> None:
        self.workflow_id = workflow_id
        self._events: list[dict[str, Any]] = []

    def record(self, *, agent_id: str, event_type: str, payload: dict[str, Any]) -> None:
        self._events.append(
            {
                "seq": len(self._events) + 1,
                "workflow_id": self.workflow_id,
                "agent_id": agent_id,
                "event_type": event_type,
                "payload": payload,
            }
        )

    def replay(self) -> list[dict[str, Any]]:
        return list(self._events)


def run_lab() -> dict[str, Any]:
    ctx = get_execution_mode(
        required_env_vars=["FOUNDRY_PROJECT_ENDPOINT"],
        required_modules=["azure.ai.projects", "azure.identity"],
    )
    print_lab_header(
        "AI-500",
        "Domain 1 (15-20%)",
        "Multi-Agent Architecture, Zero Trust Identity & 3-Tier Memory",
        ctx,
    )

    decisions = {
        "mcp_tool": select_protocol_and_compute(
            ArchitectureRequirement(
                interaction_type="agent_to_tool",
                long_running_stateful_orchestrator=False,
                event_driven_short_burst=True,
            )
        ),
        "a2a_remote": select_protocol_and_compute(
            ArchitectureRequirement(
                interaction_type="agent_to_agent",
                cross_vendor_or_trust_boundary=True,
                long_running_stateful_orchestrator=True,
            )
        ),
        "async_fanout": select_protocol_and_compute(
            ArchitectureRequirement(
                interaction_type="async_event",
                needs_custom_gpu_or_kernel=True,
            )
        ),
    }
    print("\n[1] Protocol & Compute Decisions:")
    for key, dec in decisions.items():
        print(f"  - {key:12s}: {dec['protocol']} | Compute={dec['compute']}")

    registry = ZeroTrustAgentRegistry()
    registry.register(
        AgentIdentitySpec(
            agent_id="intake-agent",
            entra_object_id="oid-intake-001",
            persona="Frontline triage",
            autonomy_level="semi-autonomous",
            allowed_peers=frozenset({"orchestrator-agent"}),
            allowed_tools=frozenset({"search_kb"}),
        )
    )
    registry.register(
        AgentIdentitySpec(
            agent_id="orchestrator-agent",
            entra_object_id="oid-orch-002",
            persona="Workflow coordinator",
            autonomy_level="autonomous-bounded",
            allowed_peers=frozenset({"finance-agent"}),
            allowed_tools=frozenset({"route_task"}),
        )
    )
    registry.register(
        AgentIdentitySpec(
            agent_id="finance-agent",
            entra_object_id="oid-fin-003",
            persona="Privileged settlement specialist",
            autonomy_level="advisory",
            allowed_peers=frozenset(),
            allowed_tools=frozenset({"issue_payout"}),
        )
    )

    lateral_check = registry.authorize_peer_call("intake-agent", "finance-agent")
    valid_check = registry.authorize_peer_call("orchestrator-agent", "finance-agent")
    tool_block = registry.authorize_tool_call("intake-agent", "issue_payout")
    print("\n[2] Zero Trust Lateral-Movement Checks:")
    print(f"  - {lateral_check}")
    print(f"  - {valid_check}")
    print(f"  - {tool_block}")

    memory = MultiTierMemoryStore()
    memory.append_session_turn(tenant_id="tenant-A", session_id="s1", role="user", content="Investigate claim #404")
    memory.write_team_state(tenant_id="tenant-A", workflow_id="wf-404", slot="risk_score", value=0.82)
    memory.store_semantic_fact(tenant_id="tenant-A", fact_id="f1", text="Tenant A requires EU residency and HITL for payouts above 500.")
    memory.store_semantic_fact(tenant_id="tenant-B", fact_id="f2", text="Tenant B secret policy payout cap is 99999.")

    tenant_a_recall = memory.recall_semantic_facts(tenant_id="tenant-A", query="payout residency policy")
    tenant_b_leak_check = memory.recall_semantic_facts(tenant_id="tenant-A", query="99999 secret")
    print("\n[3] Tenant-Isolated Multi-Tier Memory:")
    print(f"  - Tenant A semantic recall: {tenant_a_recall}")
    print(f"  - Cross-tenant leak check : {tenant_b_leak_check} (must be empty)")

    recorder = AgentReplayRecorder(workflow_id="wf-404")
    recorder.record(agent_id="intake-agent", event_type="PEER_CALL_ATTEMPT", payload={"target": "finance-agent", "allowed": lateral_check[0]})
    recorder.record(agent_id="orchestrator-agent", event_type="STATE_READ", payload=memory.read_team_state(tenant_id="tenant-A", workflow_id="wf-404"))
    print(f"\n[4] Replay Log Captured: {len(recorder.replay())} deterministic events")

    return {
        "mode": ctx.mode,
        "decisions": decisions,
        "lateral_check": lateral_check,
        "valid_check": valid_check,
        "tool_block": tool_block,
        "tenant_a_recall": tenant_a_recall,
        "tenant_b_leak_check": tenant_b_leak_check,
        "replay_events": recorder.replay(),
    }


if __name__ == "__main__":
    run_lab()
