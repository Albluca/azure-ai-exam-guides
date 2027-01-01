"""AI-103 Domain 4 Lab: Text Analysis & Speech Solutions (10-15%).

Demonstrates:
  1. Structured JSON extraction using Pydantic v2 schemas (`ComplianceReport`).
  2. Sentiment, tone, PII redaction, and safety screening.
  3. Translation routing: Azure Translator (deterministic/glossary/high-volume) vs
     LLM-powered translation (idiomatic/brand-tone adaptation).
  4. Agentic Speech workflow: STT (custom speech phrase list) -> Agent reasoning -> TTS.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from common.mock_foundry import MockAIProjectClient, MockSafetyFilter  # noqa: E402
from common.runtime import get_execution_mode, print_lab_header  # noqa: E402


class ComplianceReport(BaseModel):
    """Structured JSON schema enforcing reliable downstream parsing."""

    summary: str = Field(..., min_length=10, max_length=280)
    sentiment: Literal["positive", "neutral", "negative", "mixed"]
    topics: list[str]
    entities: list[str]
    pii_redacted: bool
    risk_flag: bool


def extract_compliance_report(text: str) -> ComplianceReport:
    """Extract entities, topics, sentiment, and PII-safe summary into strict JSON."""
    safety = MockSafetyFilter()
    finding = safety.inspect(text)
    cleaned = finding.redacted_text

    pos_words = sum(1 for w in ("resolved", "compliant", "approved", "fast", "great") if w in cleaned.lower())
    neg_words = sum(1 for w in ("delay", "breach", "failed", "outage", "complaint") if w in cleaned.lower())
    if pos_words > 0 and neg_words > 0:
        sentiment: Literal["positive", "neutral", "negative", "mixed"] = "mixed"
    elif neg_words > pos_words:
        sentiment = "negative"
    elif pos_words > neg_words:
        sentiment = "positive"
    else:
        sentiment = "neutral"

    entities = sorted(set(re.findall(r"\b(?:Azure|Contoso|Foundry|GDPR|HIPAA|EU|UK)\b", cleaned)))
    topics = [
        t
        for t, kw in (
            ("data_residency", ("gdpr", "eu", "uk", "residency")),
            ("security", ("breach", "rbac", "pii", "encrypted")),
            ("operations", ("outage", "delay", "sla", "resolved")),
        )
        if any(k in cleaned.lower() for k in kw)
    ]

    summary = cleaned[:160].strip()
    if len(summary) < 10:
        summary = f"Analyzed text: {summary}"

    return ComplianceReport(
        summary=summary,
        sentiment=sentiment,
        topics=topics or ["general"],
        entities=entities,
        pii_redacted=bool(finding.pii_detected),
        risk_flag=finding.blocked or ("breach" in cleaned.lower()),
    )


def route_translation(
    *,
    chars_per_minute: int,
    requires_custom_glossary: bool,
    requires_creative_tone: bool,
) -> dict[str, str]:
    """Choose between Azure Translator in Foundry Tools and LLM-based translation."""
    if requires_creative_tone and chars_per_minute < 50_000:
        return {
            "service": "LLM-Powered Translation Flow (Microsoft Foundry)",
            "reason": "Nuanced marketing/editorial tone benefits from prompt-steered LLM adaptation.",
        }
    if requires_custom_glossary or chars_per_minute >= 50_000:
        return {
            "service": "Azure Translator in Foundry Tools (Custom Translator)",
            "reason": "High throughput, deterministic pricing, and custom terminology glossaries.",
        }
    return {
        "service": "Azure Translator in Foundry Tools (Standard)",
        "reason": "Low-latency, cost-effective baseline translation across 100+ languages.",
    }


def simulate_speech_agent_turn(
    audio_transcript_raw: str,
    custom_phrase_list: list[str],
    target_language: str = "es-ES",
) -> dict[str, Any]:
    """Simulate STT (with domain phrase boosting) -> Agent -> TTS + Speech Translation."""
    # Custom speech vocabulary boost fixes common domain misrecognitions.
    corrected = audio_transcript_raw
    for phrase in custom_phrase_list:
        pattern = re.compile(re.escape(phrase.replace(" ", "")), re.IGNORECASE)
        corrected = pattern.sub(phrase, corrected)
        corrected = re.sub(r"\bazure\s+boundary\b", "Microsoft Foundry", corrected, flags=re.IGNORECASE)

    project = MockAIProjectClient(
        endpoint="https://example-foundry.services.ai.azure.com/api/projects/speech-demo"
    )
    client = project.get_openai_client()
    reply = client.responses.create(model="gpt-5-mini", input=corrected)

    return {
        "stt_raw": audio_transcript_raw,
        "stt_boosted": corrected,
        "agent_response_text": reply.output_text,
        "tts_config": {
            "voice": "en-US-AvaMultilingualNeural",
            "format": "audio-24khz-48kbitrate-mono-mp3",
        },
        "translated_target_locale": target_language,
    }


def run_lab() -> dict[str, Any]:
    ctx = get_execution_mode(
        required_env_vars=["AZURE_TRANSLATOR_ENDPOINT", "AZURE_SPEECH_REGION"],
        required_modules=["azure.identity"],
    )
    print_lab_header(
        "AI-103",
        "Domain 4 (10-15%)",
        "Structured Text Extraction, Translation Routing & Speech Agents",
        ctx,
    )

    sample_note = (
        "Contoso reported a brief outage under GDPR review in EU; contact ops@contoso.com. "
        "Issue was resolved quickly using Azure RBAC and encrypted logs."
    )
    report = extract_compliance_report(sample_note)
    print("\n[1] Structured JSON Output (Pydantic ComplianceReport):")
    print(report.model_dump_json(indent=2))

    route_bulk = route_translation(
        chars_per_minute=200_000,
        requires_custom_glossary=True,
        requires_creative_tone=False,
    )
    route_brand = route_translation(
        chars_per_minute=5_000,
        requires_custom_glossary=False,
        requires_creative_tone=True,
    )
    print("\n[2] Translation Routing:")
    print(f"  - Bulk technical docs -> {route_bulk['service']}")
    print(f"  - Brand campaign copy -> {route_brand['service']}")

    speech_turn = simulate_speech_agent_turn(
        audio_transcript_raw="Check the quota inside azure boundary for our FoundryAgents pipeline.",
        custom_phrase_list=["Foundry Agents", "Microsoft Foundry"],
        target_language="es-ES",
    )
    print("\n[3] Voice Agent Pipeline (STT -> Agent -> TTS):")
    print(f"  - STT Boosted : {speech_turn['stt_boosted']}")
    print(f"  - TTS Voice   : {speech_turn['tts_config']['voice']}")

    return {
        "mode": ctx.mode,
        "report": report,
        "route_bulk": route_bulk,
        "route_brand": route_brand,
        "speech_turn": speech_turn,
    }


if __name__ == "__main__":
    run_lab()
