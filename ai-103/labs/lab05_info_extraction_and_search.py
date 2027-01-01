"""AI-103 Domain 5 Lab: Information Extraction & Hybrid Search (10-15%).

Demonstrates:
  1. Real local Hybrid Search Engine combining BM25 keyword scoring + TF-IDF cosine
     dense vector similarity + Reciprocal Rank Fusion (RRF) + semantic reranking.
  2. RAG enrichment skillset pipeline (OCR -> chunking -> entity tagging -> indexing).
  3. Azure Content Understanding (`azure-ai-contentunderstanding` v1.1+ pattern):
     default model deployment mapping + invoice/document extraction to grounded Markdown.
"""

from __future__ import annotations

import math
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from common.mock_foundry import MockContentUnderstandingClient  # noqa: E402
from common.runtime import get_execution_mode, print_lab_header  # noqa: E402


@dataclass(frozen=True)
class SearchDocument:
    """Enriched chunk ready for Azure AI Search indexing."""

    doc_id: str
    title: str
    text: str
    source: str
    entities: list[str]


def enrich_and_chunk_document(
    doc_id: str,
    title: str,
    raw_text: str,
    source: str,
    chunk_size: int = 240,
    overlap: int = 40,
) -> list[SearchDocument]:
    """Simulate an AI Search enrichment skillset (OCR cleanup + chunking + entities)."""
    normalized = " ".join(raw_text.split())
    chunks: list[SearchDocument] = []
    start = 0
    idx = 0
    while start < len(normalized):
        end = min(len(normalized), start + chunk_size)
        snippet = normalized[start:end]
        entities = sorted(
            set(re.findall(r"\b(?:Azure|Foundry|Bicep|RBAC|PTU|RRF|MLflow|INV-\d+)\b", snippet))
        )
        chunks.append(
            SearchDocument(
                doc_id=f"{doc_id}-c{idx}",
                title=title,
                text=snippet,
                source=source,
                entities=entities,
            )
        )
        if end == len(normalized):
            break
        start = max(start + 1, end - overlap)
        idx += 1
    return chunks


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


class HybridSearchIndex:
    """Local BM25 + dense cosine + Reciprocal Rank Fusion (RRF) search index."""

    def __init__(self, docs: list[SearchDocument]) -> None:
        self.docs = docs
        self._tokenized = [_tokenize(f"{d.title} {d.text}") for d in docs]
        self._avgdl = sum(len(t) for t in self._tokenized) / max(1, len(self._tokenized))
        self._df: Counter[str] = Counter()
        for toks in self._tokenized:
            for tok in set(toks):
                self._df[tok] += 1
        self._vectorizer = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)
        self._matrix = self._vectorizer.fit_transform([f"{d.title} {d.text}" for d in docs])

    def _bm25_scores(self, query: str, k1: float = 1.5, b: float = 0.75) -> np.ndarray:
        q_toks = _tokenize(query)
        n_docs = len(self.docs)
        scores = np.zeros(n_docs, dtype=float)
        for i, d_toks in enumerate(self._tokenized):
            counts = Counter(d_toks)
            dl = len(d_toks)
            for term in q_toks:
                tf = counts.get(term, 0)
                if tf == 0:
                    continue
                df = self._df.get(term, 0)
                idf = math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5))
                denom = tf + k1 * (1.0 - b + b * (dl / max(1.0, self._avgdl)))
                scores[i] += idf * ((tf * (k1 + 1.0)) / denom)
        return scores

    def _vector_scores(self, query: str) -> np.ndarray:
        q_vec = self._vectorizer.transform([query])
        return (self._matrix @ q_vec.T).toarray().ravel()

    def search(
        self,
        query: str,
        *,
        mode: str = "hybrid_rrf",
        top_k: int = 3,
        rrf_k: int = 60,
    ) -> list[tuple[SearchDocument, float]]:
        bm25 = self._bm25_scores(query)
        dense = self._vector_scores(query)

        if mode == "bm25":
            order = np.argsort(-bm25)[:top_k]
            return [(self.docs[i], round(float(bm25[i]), 4)) for i in order]
        if mode == "dense":
            order = np.argsort(-dense)[:top_k]
            return [(self.docs[i], round(float(dense[i]), 4)) for i in order]
        if mode == "hybrid_rrf":
            bm25_ranks = np.argsort(np.argsort(-bm25)) + 1
            dense_ranks = np.argsort(np.argsort(-dense)) + 1
            rrf = (1.0 / (rrf_k + bm25_ranks)) + (1.0 / (rrf_k + dense_ranks))
            # Lightweight semantic boost when query terms align with document title
            q_set = set(_tokenize(query))
            for i, doc in enumerate(self.docs):
                title_overlap = len(q_set & set(_tokenize(doc.title)))
                rrf[i] += 0.002 * title_overlap
            order = np.argsort(-rrf)[:top_k]
            return [(self.docs[i], round(float(rrf[i]), 6)) for i in order]
        raise ValueError(f"Unsupported search mode: {mode}")


def run_lab() -> dict[str, Any]:
    ctx = get_execution_mode(
        required_env_vars=["AZURE_SEARCH_ENDPOINT", "CONTENTUNDERSTANDING_ENDPOINT"],
        required_modules=["azure.search.documents", "azure.ai.contentunderstanding"],
    )
    print_lab_header(
        "AI-103",
        "Domain 5 (10-15%)",
        "Content Understanding, Enrichment Skillsets & Hybrid RRF Search",
        ctx,
    )

    cu = MockContentUnderstandingClient(
        endpoint="https://example-foundry.services.ai.azure.com/"
    )
    defaults = cu.update_defaults(
        {
            "gpt-4.1": "gpt-4.1",
            "gpt-4.1-mini": "gpt-4.1-mini",
            "text-embedding-3-large": "text-embedding-3-large",
        }
    )
    print(f"\n[1] Content Understanding Default Model Mappings: {defaults}")

    invoice_text = (
        "Invoice INV-8841\n"
        "Vendor: Fabrikam Cloud Services Ltd\n"
        "Line 1: Reserved PTU Capacity - $2,400.00\n"
        "Total: $2,400.00\n"
    )
    extraction = cu.begin_analyze("prebuilt-invoice", invoice_text, mode="pro-mode")
    print(f"\n[2] Extracted Invoice Fields: {extraction.fields}")

    corpus = [
        ("d1", "PTU Capacity & Quotas", "Provisioned Throughput Units (PTU) guarantee predictable latency for high-volume Microsoft Foundry workloads.", "docs/ptu.md"),
        ("d2", "Foundry RBAC Security", "Assign Cognitive Services User role before calling Azure Content Understanding default deployment APIs. Prefer Managed Identity.", "docs/rbac.md"),
        ("d3", "Hybrid RRF Search Tuning", "Azure AI Search combines BM25 keyword relevance with dense vector embeddings using Reciprocal Rank Fusion (RRF) and semantic reranking.", "docs/search.md"),
        ("d4", "Invoice INV-8841 Summary", extraction.markdown, "invoices/INV-8841.pdf"),
    ]
    enriched_docs: list[SearchDocument] = []
    for doc_id, title, body, src in corpus:
        enriched_docs.extend(enrich_and_chunk_document(doc_id, title, body, src))

    index = HybridSearchIndex(enriched_docs)
    query = "Which RBAC role is needed for Content Understanding?"
    bm25_hits = index.search(query, mode="bm25", top_k=3)
    dense_hits = index.search(query, mode="dense", top_k=3)
    hybrid_hits = index.search(query, mode="hybrid_rrf", top_k=3)

    print(f"\n[3] Query: '{query}'")
    print(f"  - BM25 top-1      : {bm25_hits[0][0].title} ({bm25_hits[0][1]})")
    print(f"  - Dense top-1     : {dense_hits[0][0].title} ({dense_hits[0][1]})")
    print(f"  - Hybrid RRF top-1: {hybrid_hits[0][0].title} ({hybrid_hits[0][1]})")

    return {
        "mode": ctx.mode,
        "defaults": defaults,
        "extraction": extraction,
        "bm25_hits": bm25_hits,
        "dense_hits": dense_hits,
        "hybrid_hits": hybrid_hits,
    }


if __name__ == "__main__":
    run_lab()
