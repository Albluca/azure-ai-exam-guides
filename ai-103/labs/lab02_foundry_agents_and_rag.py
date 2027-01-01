"""AI-103 Domain 2 Lab: Generative AI & Agentic Solutions (30-35%).

Demonstrates the unified 2026 Microsoft Foundry SDK (`azure-ai-projects>=2.3.0`):
  1. Direct inference via `project.get_openai_client().responses.create(...)`.
  2. Versioned agent creation via `project.agents.create_version(definition=PromptAgentDefinition(...))`.
  3. Multi-turn memory via `openai.conversations.create()`.
  4. Tool calling with Human-in-the-Loop (HITL) approval gate for sensitive actions.
  5. Multi-agent orchestration (Researcher -> Drafter -> Critic self-critique loop).
  6. OpenTelemetry span instrumentation (`opentelemetry.trace`).
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider  # type: ignore[import-not-found]
from opentelemetry.sdk.trace.export import SimpleSpanProcessor  # type: ignore[import-not-found]
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (  # type: ignore[import-not-found]
    InMemorySpanExporter,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from common.mock_foundry import MockAIProjectClient, PromptAgentDefinition  # noqa: E402
from common.runtime import get_execution_mode, print_lab_header  # noqa: E402


def _build_tracer() -> tuple[trace.Tracer, list[str]]:
    """Return an OpenTelemetry tracer (using SDK exporter if installed, else no-op)."""
    recorded_spans: list[str] = []
    try:
        provider = TracerProvider()
        exporter = InMemorySpanExporter()
        provider.add_span_processor(SimpleSpanProcessor(exporter))
        tracer = provider.get_tracer("ai103.foundry.agents")
        # Stash exporter so callers can collect names safely.
        tracer._ai103_exporter = exporter  # type: ignore[attr-defined]
    except Exception:
        tracer = trace.get_tracer("ai103.foundry.agents")
    return tracer, recorded_spans


def _collect_spans(tracer: trace.Tracer, fallback: list[str]) -> list[str]:
    exporter = getattr(tracer, "_ai103_exporter", None)
    if exporter is not None:
        return [s.name for s in exporter.get_finished_spans()]
    return fallback


# Simulated enterprise knowledge base and sensitive action tool
KNOWLEDGE_BASE = {
    "sla": "Standard Foundry enterprise SLA targets 99.9% availability with Managed Identity auth.",
    "retention": "Conversation logs are retained for 30 days unless customer-managed retention is set.",
}


def execute_tool(
    name: str,
    arguments: dict[str, Any],
    *,
    human_approved: bool = False,
) -> dict[str, Any]:
    """Dispatch agent tool calls with HITL enforcement on sensitive operations."""
    sensitive_tools = {"issue_refund"}
    if name in sensitive_tools and not human_approved:
        return {
            "status": "PENDING_APPROVAL",
            "tool": name,
            "arguments": arguments,
            "message": "Sensitive action paused until human supervisor approves.",
        }
    if name == "search_kb":
        query = str(arguments.get("query", "")).lower()
        matches = [v for k, v in KNOWLEDGE_BASE.items() if k in query]
        return {"status": "OK", "tool": name, "results": matches or list(KNOWLEDGE_BASE.values())[:1]}
    if name == "issue_refund":
        return {
            "status": "EXECUTED",
            "tool": name,
            "order_id": arguments.get("order_id"),
            "amount_usd": arguments.get("amount_usd"),
        }
    return {"status": "UNKNOWN_TOOL", "tool": name}


def run_multi_agent_reflection(project: Any, topic: str, model: str) -> dict[str, str]:
    """Orchestrate Researcher -> Drafter -> Critic -> Finalizer workflow."""
    openai = project.get_openai_client()
    research = openai.responses.create(
        model=model,
        input=f"Gather grounded Azure policy facts about: {topic}",
    ).output_text
    draft = openai.responses.create(
        model=model,
        input=f"Draft a concise architecture answer using facts: {research}",
    ).output_text
    critique = openai.responses.create(
        model=model,
        input=f"Critique and review this draft for security gaps: {draft}",
    ).output_text
    final = openai.responses.create(
        model=model,
        input=f"Revise draft addressing critique. Draft={draft} | Critique={critique}",
    ).output_text
    return {"research": research, "draft": draft, "critique": critique, "final": final}


def run_lab() -> dict[str, Any]:
    ctx = get_execution_mode(
        required_env_vars=["FOUNDRY_PROJECT_ENDPOINT", "FOUNDRY_MODEL_DEPLOYMENT"],
        required_modules=["azure.ai.projects", "azure.identity"],
    )
    print_lab_header("AI-103", "Domain 2 (30-35%)", "Foundry v2 Agents, Memory, Tools & Tracing", ctx)

    if ctx.mode == "live":
        from azure.ai.projects import AIProjectClient
        from azure.ai.projects.models import PromptAgentDefinition as LiveAgentDef
        from azure.identity import DefaultAzureCredential

        project: Any = AIProjectClient(
            endpoint=ctx.env["FOUNDRY_PROJECT_ENDPOINT"],
            credential=DefaultAzureCredential(),
        )
        model_name = ctx.env["FOUNDRY_MODEL_DEPLOYMENT"]
        agent_def: Any = LiveAgentDef(
            model=model_name,
            instructions="You are a grounded Azure AI enterprise support agent.",
        )
    else:
        project = MockAIProjectClient(
            endpoint="https://example-foundry.services.ai.azure.com/api/projects/ai103-demo"
        )
        model_name = "gpt-5-mini"
        agent_def = PromptAgentDefinition(
            model=model_name,
            instructions="You are a grounded Azure AI enterprise support agent.",
            tools=[
                {"type": "function", "name": "search_kb"},
                {"type": "function", "name": "issue_refund"},
            ],
        )

    tracer, fallback_spans = _build_tracer()

    # 1. Direct Responses API call
    with tracer.start_as_current_span("foundry.direct_inference") as span:
        fallback_spans.append("foundry.direct_inference")
        base_client = project.get_openai_client()
        direct_resp = base_client.responses.create(
            model=model_name,
            input="What is the size of France in square miles?",
        )
        span.set_attribute("gen_ai.request.model", model_name)
    print(f"\n[1] Direct Responses API:\n  {direct_resp.output_text}")

    # 2. Create versioned agent
    with tracer.start_as_current_span("foundry.agent.create_version"):
        fallback_spans.append("foundry.agent.create_version")
        agent = project.agents.create_version(agent_name="SupportAgent", definition=agent_def)
    print(f"\n[2] Created Agent: name={agent.name}, version={agent.version}, id={agent.id}")

    # 3. Multi-turn conversation memory
    agent_client = project.get_openai_client(agent_name=agent.name)
    conv = agent_client.conversations.create()
    with tracer.start_as_current_span("foundry.agent.multi_turn"):
        fallback_spans.append("foundry.agent.multi_turn")
        turn1 = agent_client.responses.create(
            conversation=conv.id,
            input="Tell me about France.",
        )
        turn2 = agent_client.responses.create(
            conversation=conv.id,
            input="And what is the capital city?",
        )
    print(f"\n[3] Multi-turn Conversation ({conv.id}):")
    print(f"  Turn 1: {turn1.output_text}")
    print(f"  Turn 2: {turn2.output_text}")

    # 4. Tool calling + HITL approval gate
    tool_results: list[dict[str, Any]] = []
    if ctx.mode == "offline":
        kb_resp = agent_client.responses.create(
            conversation=conv.id,
            input="Search our SLA policy for enterprise uptime.",
        )
        for tc in kb_resp.tool_calls:
            tool_results.append(execute_tool(tc.name, tc.arguments, human_approved=False))

        refund_resp = agent_client.responses.create(
            conversation=conv.id,
            input="Please issue a refund of $75.00 for order ORD-2042.",
        )
        for tc in refund_resp.tool_calls:
            # First attempt without approval -> PENDING_APPROVAL
            tool_results.append(execute_tool(tc.name, tc.arguments, human_approved=False))
            # Second attempt after supervisor approval -> EXECUTED
            tool_results.append(execute_tool(tc.name, tc.arguments, human_approved=True))
    print("\n[4] Tool Calling & HITL Gate:")
    for tr in tool_results:
        print(f"  - {tr['tool']}: {tr['status']} -> {tr}")

    # 5. Multi-agent reflection loop
    with tracer.start_as_current_span("foundry.multi_agent.reflection"):
        fallback_spans.append("foundry.multi_agent.reflection")
        reflection = run_multi_agent_reflection(project, "Foundry RBAC & Keyless Auth", model_name)
    print(f"\n[5] Reflection Loop Critic Output:\n  {reflection['critique']}")

    spans = _collect_spans(tracer, fallback_spans)
    print(f"\n[6] OpenTelemetry Spans Captured ({len(spans)}): {spans}")

    return {
        "mode": ctx.mode,
        "agent_version": agent.version,
        "turn2_output": turn2.output_text,
        "tool_results": tool_results,
        "reflection": reflection,
        "spans": spans,
    }


if __name__ == "__main__":
    run_lab()
