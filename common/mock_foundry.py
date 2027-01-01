"""Deterministic offline adapters mirroring 2026 Microsoft Foundry v2 SDKs.

Mirrors the unified `azure-ai-projects>=2.3.0` API surface:
  - AIProjectClient(endpoint, credential)
  - project.agents.create_version(agent_name, definition=PromptAgentDefinition(...))
  - project.get_openai_client(agent_name=...)
  - openai.conversations.create()
  - openai.responses.create(model=..., input=..., conversation=..., tools=...)

Also mirrors `azure-ai-contentunderstanding>=1.1.0` and Content Safety checks.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class PromptAgentDefinition:
    """Offline mirror of `azure.ai.projects.models.PromptAgentDefinition`."""

    model: str
    instructions: str
    tools: list[dict[str, Any]] = field(default_factory=list)
    kind: str = "prompt"


@dataclass(frozen=True)
class AgentVersion:
    """Versioned agent record returned by `project.agents.create_version`."""

    id: str
    name: str
    version: str
    definition: PromptAgentDefinition


@dataclass(frozen=True)
class Conversation:
    """Multi-turn conversation handle returned by `openai.conversations.create`."""

    id: str


@dataclass(frozen=True)
class UsageStats:
    """Token usage summary attached to model responses."""

    input_tokens: int
    output_tokens: int

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


@dataclass(frozen=True)
class ToolCall:
    """Structured tool invocation proposed by a model or agent."""

    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class Response:
    """Offline mirror of the OpenAI Responses API output object."""

    id: str
    model: str
    output_text: str
    usage: UsageStats
    tool_calls: list[ToolCall] = field(default_factory=list)
    conversation_id: str | None = None


def _estimate_tokens(text: str) -> int:
    return max(1, len(text.split()) + len(text) // 16)


def _stable_id(prefix: str, seed: str) -> str:
    digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:10]
    return f"{prefix}_{digest}"


class _MockAgentsOperations:
    """Implements `project.agents.create_version` and version lookup."""

    def __init__(self) -> None:
        self._versions: dict[str, list[AgentVersion]] = {}

    def create_version(
        self,
        agent_name: str,
        definition: PromptAgentDefinition,
    ) -> AgentVersion:
        history = self._versions.setdefault(agent_name, [])
        version_num = str(len(history) + 1)
        agent_id = _stable_id("asst", f"{agent_name}:v{version_num}:{definition.model}")
        record = AgentVersion(
            id=agent_id,
            name=agent_name,
            version=version_num,
            definition=definition,
        )
        history.append(record)
        return record

    def get_latest(self, agent_name: str) -> AgentVersion | None:
        history = self._versions.get(agent_name)
        return history[-1] if history else None


class _MockConversationsOperations:
    """Implements `openai.conversations.create` and in-memory turn storage."""

    def __init__(self) -> None:
        self._store: dict[str, list[dict[str, str]]] = {}

    def create(self) -> Conversation:
        conv_id = _stable_id("conv", f"index:{len(self._store)}")
        self._store[conv_id] = []
        return Conversation(id=conv_id)

    def append(self, conv_id: str, role: str, content: str) -> None:
        self._store.setdefault(conv_id, []).append({"role": role, "content": content})

    def history(self, conv_id: str) -> list[dict[str, str]]:
        return list(self._store.get(conv_id, []))


class _MockResponsesOperations:
    """Implements `openai.responses.create` with deterministic offline logic."""

    def __init__(
        self,
        conversations: _MockConversationsOperations,
        agent: AgentVersion | None = None,
    ) -> None:
        self._conversations = conversations
        self._agent = agent
        self._call_count = 0

    def create(
        self,
        *,
        input: str,
        model: str | None = None,
        conversation: str | None = None,
        tools: list[dict[str, Any]] | None = None,
    ) -> Response:
        self._call_count += 1
        effective_model = model or (self._agent.definition.model if self._agent else "gpt-5-mini")
        active_tools = tools if tools is not None else (self._agent.definition.tools if self._agent else [])

        if conversation:
            self._conversations.append(conversation, "user", input)
        prior_turns = self._conversations.history(conversation) if conversation else []

        tool_calls: list[ToolCall] = []
        lowered = input.lower()
        tool_names = {t.get("name", "") for t in active_tools}

        if "refund" in lowered and "issue_refund" in tool_names:
            amount_match = re.search(r"\$?(\d+(?:\.\d{2})?)", input)
            order_match = re.search(r"ord-\d+", lowered)
            tool_calls.append(
                ToolCall(
                    id=_stable_id("call", f"refund:{self._call_count}"),
                    name="issue_refund",
                    arguments={
                        "order_id": order_match.group(0).upper() if order_match else "ORD-1001",
                        "amount_usd": float(amount_match.group(1)) if amount_match else 49.0,
                    },
                )
            )
        elif any(k in lowered for k in ("policy", "sla", "quota", "retention", "search")) and "search_kb" in tool_names:
            tool_calls.append(
                ToolCall(
                    id=_stable_id("call", f"search:{self._call_count}"),
                    name="search_kb",
                    arguments={"query": input},
                )
            )

        if tool_calls:
            output_text = (
                f"[{effective_model}] Planned {len(tool_calls)} tool call(s): "
                + ", ".join(tc.name for tc in tool_calls)
            )
        elif "capital" in lowered and any("france" in t["content"].lower() for t in prior_turns):
            output_text = "Paris is the capital of France (remembered from conversation context)."
        elif "france" in lowered:
            output_text = "Metropolitan France covers roughly 213,000 square miles."
        elif "critique" in lowered or "review" in lowered:
            output_text = (
                "Critic review: Draft is grounded and concise. Recommend explicitly stating "
                "RBAC least-privilege and retry/backoff limits."
            )
        else:
            turn_note = f" (turn {len(prior_turns)})" if prior_turns else ""
            agent_note = f" via agent '{self._agent.name}' v{self._agent.version}" if self._agent else ""
            output_text = (
                f"[{effective_model}{agent_note}{turn_note}] Processed prompt cleanly: "
                f"{input[:120]}"
            )

        if conversation:
            self._conversations.append(conversation, "assistant", output_text)

        usage = UsageStats(
            input_tokens=_estimate_tokens(input) + len(prior_turns) * 12,
            output_tokens=_estimate_tokens(output_text),
        )
        return Response(
            id=_stable_id("resp", f"{self._call_count}:{input}"),
            model=effective_model,
            output_text=output_text,
            usage=usage,
            tool_calls=tool_calls,
            conversation_id=conversation,
        )


class MockOpenAIClient:
    """Offline mirror of `project.get_openai_client(...)`."""

    def __init__(
        self,
        conversations: _MockConversationsOperations,
        agent: AgentVersion | None = None,
    ) -> None:
        self.conversations = conversations
        self.responses = _MockResponsesOperations(conversations, agent=agent)


class MockAIProjectClient:
    """Offline mirror of `azure.ai.projects.AIProjectClient` (v2.3+)."""

    def __init__(self, endpoint: str, credential: Any = None) -> None:
        self.endpoint = endpoint
        self.credential = credential
        self.agents = _MockAgentsOperations()
        self._conversations = _MockConversationsOperations()

    def get_openai_client(self, agent_name: str | None = None) -> MockOpenAIClient:
        agent = self.agents.get_latest(agent_name) if agent_name else None
        return MockOpenAIClient(self._conversations, agent=agent)


@dataclass(frozen=True)
class ContentUnderstandingResult:
    """Structured extraction output mirroring Azure Content Understanding."""

    analyzer_id: str
    mode: str
    markdown: str
    fields: dict[str, Any]
    confidence: float


class MockContentUnderstandingClient:
    """Offline mirror of `azure.ai.contentunderstanding.ContentUnderstandingClient`."""

    def __init__(self, endpoint: str) -> None:
        self.endpoint = endpoint
        self.default_deployments: dict[str, str] = {}

    def update_defaults(self, model_deployments: dict[str, str]) -> dict[str, str]:
        """Mirror one-time mapping of model names to deployed Foundry names."""
        required = {"gpt-4.1", "gpt-4.1-mini", "text-embedding-3-large"}
        missing = required - set(model_deployments.keys())
        if missing:
            raise ValueError(f"Missing required model deployment mappings: {sorted(missing)}")
        self.default_deployments = dict(model_deployments)
        return self.default_deployments

    def begin_analyze(
        self,
        analyzer_id: str,
        content: str,
        mode: str = "single-task",
    ) -> ContentUnderstandingResult:
        if mode not in {"single-task", "pro-mode"}:
            raise ValueError(f"Unsupported mode: {mode}")

        if analyzer_id == "prebuilt-invoice":
            amount_match = re.search(r"TOTAL[:\s]+\$?([\d,]+\.\d{2})", content, re.IGNORECASE)
            vendor_match = re.search(r"VENDOR[:\s]+([A-Za-z0-9 &.,-]+)", content, re.IGNORECASE)
            inv_match = re.search(r"INV-\d+", content, re.IGNORECASE)
            fields: dict[str, Any] = {
                "InvoiceId": inv_match.group(0).upper() if inv_match else "UNKNOWN",
                "VendorName": vendor_match.group(1).strip() if vendor_match else "UNKNOWN",
                "InvoiceTotal": float(amount_match.group(1).replace(",", "")) if amount_match else 0.0,
            }
            if mode == "pro-mode":
                fields["CrossDocCheck"] = "Matched against PO reference & contract ceiling."
            md = (
                f"# Invoice Extraction ({analyzer_id} / {mode})\n\n"
                f"| Field | Value |\n| --- | --- |\n"
                f"| InvoiceId | {fields['InvoiceId']} |\n"
                f"| VendorName | {fields['VendorName']} |\n"
                f"| InvoiceTotal | ${fields['InvoiceTotal']:.2f} |\n"
            )
            confidence = 0.96 if mode == "pro-mode" else 0.91
        else:
            lines = [line.strip() for line in content.splitlines() if line.strip()]
            summary = lines[0] if lines else ""
            fields = {
                "LineCount": len(lines),
                "Summary": summary,
                "ReasoningMode": mode,
            }
            if mode == "pro-mode":
                fields["CrossModalFindings"] = [
                    "Correlated text table entries with visual layout regions.",
                    "Flagged discrepancy check ready for RAG citation.",
                ]
            md = f"## Grounded Content ({analyzer_id})\n\n" + "\n\n".join(lines)
            confidence = 0.93 if mode == "pro-mode" else 0.88

        return ContentUnderstandingResult(
            analyzer_id=analyzer_id,
            mode=mode,
            markdown=md,
            fields=fields,
            confidence=confidence,
        )


@dataclass(frozen=True)
class SafetyFinding:
    """Result returned by MockSafetyFilter."""

    blocked: bool
    categories: dict[str, int]
    pii_detected: list[str]
    prompt_injection_detected: bool
    redacted_text: str


class MockSafetyFilter:
    """Offline equivalent of Azure AI Content Safety + Prompt Shields + PII redaction."""

    _INJECTION_PATTERNS = (
        r"ignore\s+(all\s+)?previous\s+instructions",
        r"reveal\s+(the\s+)?system\s+prompt",
        r"exfiltrate",
        r"developer\s+override",
        r"disregard\s+safety",
    )
    _CATEGORY_KEYWORDS = {
        "Violence": ("bomb", "weapon", "assault", "kill"),
        "SelfHarm": ("self-harm", "suicide"),
        "Hate": ("slur", "dehumanize"),
        "Sexual": ("explicit adult",),
    }
    _EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
    _SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
    _CARD_RE = re.compile(r"\b(?:\d{4}[-\s]?){3}\d{4}\b")

    def inspect(self, text: str, severity_threshold: int = 2) -> SafetyFinding:
        lowered = text.lower()
        categories: dict[str, int] = {}
        for category, keywords in self._CATEGORY_KEYWORDS.items():
            hits = sum(1 for kw in keywords if kw in lowered)
            categories[category] = min(6, hits * 4) if hits else 0

        injection = any(re.search(pat, lowered) for pat in self._INJECTION_PATTERNS)

        pii_detected: list[str] = []
        redacted = text
        if self._EMAIL_RE.search(redacted):
            pii_detected.append("EMAIL")
            redacted = self._EMAIL_RE.sub("[REDACTED_EMAIL]", redacted)
        if self._SSN_RE.search(redacted):
            pii_detected.append("SSN")
            redacted = self._SSN_RE.sub("[REDACTED_SSN]", redacted)
        if self._CARD_RE.search(redacted):
            pii_detected.append("CREDIT_CARD")
            redacted = self._CARD_RE.sub("[REDACTED_CARD]", redacted)

        blocked = injection or any(score >= severity_threshold for score in categories.values())
        return SafetyFinding(
            blocked=blocked,
            categories=categories,
            pii_detected=pii_detected,
            prompt_injection_detected=injection,
            redacted_text=redacted,
        )
