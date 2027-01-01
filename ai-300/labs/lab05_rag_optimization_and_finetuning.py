"""AI-300 Domain 5 Lab: Optimize GenAI Systems & Model Performance (10-15%).

Demonstrates:
  1. RAG Optimization Grid benchmarking chunk sizes and retrieval strategies
     (`bm25`, `dense`, `hybrid_rrf`) using Recall@k, MRR, and NDCG@k.
  2. Synthetic fine-tuning dataset builder & validator supporting both:
       - SFT chat JSONL (`{"messages": [system, user, assistant]}`)
       - DPO preference pairs (`{"input", "preferred_output", "non_preferred_output"}`)
     with quality filtering and deduplication.
  3. Optimization decision rubric (Prompt Engineering vs RAG vs Fine-Tuning vs LoRA/DPO).
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from common.runtime import get_execution_mode, print_lab_header  # noqa: E402


def _import_search_components() -> tuple[Any, Any]:
    """Import HybridSearchIndex and enrich_and_chunk_document without package name hyphens."""
    import importlib.util

    lab5_path = REPO_ROOT / "ai-103" / "labs" / "lab05_info_extraction_and_search.py"
    spec = importlib.util.spec_from_file_location("ai103_lab05", lab5_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["ai103_lab05"] = mod
    spec.loader.exec_module(mod)
    return mod.HybridSearchIndex, mod.enrich_and_chunk_document


def _compute_ir_metrics(ranked_sources: list[str], relevant_source: str, k: int = 2) -> tuple[float, float, float]:
    """Return (Recall@k, MRR, NDCG@k) for a single query."""
    top = ranked_sources[:k]
    recall = 1.0 if relevant_source in top else 0.0
    mrr = 0.0
    ndcg = 0.0
    for rank_idx, src in enumerate(top, start=1):
        if src == relevant_source:
            mrr = 1.0 / rank_idx
            ndcg = 1.0 / math.log2(rank_idx + 1)
            break
    return recall, mrr, ndcg


def run_rag_optimization_grid(
    corpus: list[tuple[str, str, str, str]],
    eval_queries: list[tuple[str, str]],
) -> list[dict[str, Any]]:
    """Benchmark chunk sizes x retrieval strategies on Recall@2, MRR, and NDCG@2."""
    HybridSearchIndex, enrich_and_chunk = _import_search_components()
    results: list[dict[str, Any]] = []

    for chunk_size in (120, 260):
        chunks = []
        for doc_id, title, body, src in corpus:
            chunks.extend(
                enrich_and_chunk(doc_id, title, body, src, chunk_size=chunk_size, overlap=25)
            )
        index = HybridSearchIndex(chunks)

        for mode in ("bm25", "dense", "hybrid_rrf"):
            recalls: list[float] = []
            mrrs: list[float] = []
            ndcgs: list[float] = []
            for query, expected_src in eval_queries:
                hits = index.search(query, mode=mode, top_k=3)
                sources = [doc.source for doc, _ in hits]
                r, m, n = _compute_ir_metrics(sources, expected_src, k=2)
                recalls.append(r)
                mrrs.append(m)
                ndcgs.append(n)

            results.append(
                {
                    "chunk_size": chunk_size,
                    "strategy": mode,
                    "num_chunks": len(chunks),
                    "recall_at_2": round(sum(recalls) / len(recalls), 4),
                    "mrr": round(sum(mrrs) / len(mrrs), 4),
                    "ndcg_at_2": round(sum(ndcgs) / len(ndcgs), 4),
                }
            )

    results.sort(key=lambda r: (r["ndcg_at_2"], r["mrr"]), reverse=True)
    return results


def build_and_validate_finetuning_datasets(
    raw_examples: list[dict[str, str]],
) -> dict[str, Any]:
    """Build deduplicated, quality-filtered SFT chat and DPO preference JSONL records."""
    seen_prompts: set[str] = set()
    sft_records: list[dict[str, Any]] = []
    dpo_records: list[dict[str, Any]] = []
    dropped = 0

    for ex in raw_examples:
        prompt = ex["prompt"].strip()
        good = ex["preferred"].strip()
        bad = ex["rejected"].strip()

        # Filter duplicates or trivially short answers
        if not prompt or prompt.lower() in seen_prompts or len(good) < 20:
            dropped += 1
            continue
        seen_prompts.add(prompt.lower())

        sft_records.append(
            {
                "messages": [
                    {"role": "system", "content": "You are a concise Azure AIOps specialist."},
                    {"role": "user", "content": prompt},
                    {"role": "assistant", "content": good},
                ]
            }
        )
        if bad and bad != good:
            dpo_records.append(
                {
                    "input": {"messages": [{"role": "user", "content": prompt}]},
                    "preferred_output": [{"role": "assistant", "content": good}],
                    "non_preferred_output": [{"role": "assistant", "content": bad}],
                }
            )

    # Validate JSONL round-trip serializability
    for rec in sft_records + dpo_records:
        json.loads(json.dumps(rec))

    return {
        "sft_count": len(sft_records),
        "dpo_count": len(dpo_records),
        "dropped_count": dropped,
        "sft_records": sft_records,
        "dpo_records": dpo_records,
    }


def recommend_optimization_strategy(
    *,
    needs_frequently_changing_facts: bool,
    needs_strict_output_format_or_style: bool,
    needs_preference_alignment: bool,
) -> str:
    """Decision rubric for Prompting vs RAG vs SFT/LoRA vs DPO."""
    if needs_frequently_changing_facts:
        return "RAG (Azure AI Search Hybrid + Reranking)"
    if needs_preference_alignment:
        return "DPO (Direct Preference Optimization) after SFT"
    if needs_strict_output_format_or_style:
        return "SFT / LoRA Fine-Tuning on curated JSONL examples"
    return "Prompt Engineering + Few-Shot Examples (start simple first)"


def run_lab() -> dict[str, Any]:
    ctx = get_execution_mode(
        required_env_vars=["FOUNDRY_PROJECT_ENDPOINT", "AZURE_SEARCH_ENDPOINT"],
        required_modules=["azure.ai.projects", "azure.search.documents"],
    )
    print_lab_header(
        "AI-300",
        "Domain 5 (10-15%)",
        "RAG Optimization Grid & SFT/DPO Fine-Tuning Pipeline",
        ctx,
    )

    corpus = [
        ("c1", "Data Drift PSI", "Population Stability Index (PSI) compares production feature bins against training baselines. Values >= 0.2 indicate significant drift requiring retraining.", "docs/drift.md"),
        ("c2", "PTU Capacity", "Provisioned Throughput Units (PTUs) reserve dedicated model capacity in Microsoft Foundry to meet strict p99 latency SLAs under steady load.", "docs/ptu.md"),
        ("c3", "DPO Preference Tuning", "Direct Preference Optimization (DPO) aligns model responses using paired preferred and rejected completions without training a separate reward model.", "docs/dpo.md"),
        ("c4", "Bandit Early Termination", "Bandit policy terminates underperforming hyperparameter sweep runs early when their primary metric lags the best run beyond the slack factor.", "docs/sweep.md"),
    ]
    eval_queries = [
        ("What PSI threshold triggers model retraining?", "docs/drift.md"),
        ("How do PTUs help with latency SLAs?", "docs/ptu.md"),
        ("How does DPO align LLMs without a reward model?", "docs/dpo.md"),
        ("When does Bandit stop sweep jobs early?", "docs/sweep.md"),
    ]

    grid = run_rag_optimization_grid(corpus, eval_queries)
    print("\n[1] RAG Tuning Grid (sorted by NDCG@2, MRR):")
    for row in grid:
        print(
            f"  - chunk={row['chunk_size']:3d} | {row['strategy']:10s} | "
            f"R@2={row['recall_at_2']:.2f} | MRR={row['mrr']:.2f} | NDCG@2={row['ndcg_at_2']:.2f}"
        )

    raw_synthetic = [
        {
            "prompt": "When should I pick RAG over fine-tuning?",
            "preferred": "Pick RAG when facts change frequently or answers must include verifiable source citations.",
            "rejected": "Always fine-tune every day with new PDFs.",
        },
        {
            "prompt": "When should I pick RAG over fine-tuning?",  # duplicate -> dropped
            "preferred": "Duplicate example that should be removed during curation.",
            "rejected": "Bad duplicate.",
        },
        {
            "prompt": "What is too short?",
            "preferred": "Too short",  # <20 chars -> dropped
            "rejected": "Also short",
        },
        {
            "prompt": "Explain PSI drift thresholds.",
            "preferred": "PSI < 0.1 means stable, 0.1-0.2 signals moderate shift, and PSI >= 0.2 triggers retraining alerts.",
            "rejected": "PSI is only used for GPU utilization.",
        },
    ]
    ft_data = build_and_validate_finetuning_datasets(raw_synthetic)
    print(
        f"\n[2] Fine-Tuning Dataset Curation: "
        f"SFT={ft_data['sft_count']}, DPO={ft_data['dpo_count']}, Dropped={ft_data['dropped_count']}"
    )

    strategy = recommend_optimization_strategy(
        needs_frequently_changing_facts=False,
        needs_strict_output_format_or_style=True,
        needs_preference_alignment=True,
    )
    print(f"\n[3] Strategy Rubric Example: {strategy}")

    return {
        "mode": ctx.mode,
        "rag_grid": grid,
        "finetuning_data": ft_data,
        "strategy": strategy,
    }


if __name__ == "__main__":
    run_lab()
