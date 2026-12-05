import json
import math
import re
import time
from collections import Counter
from pathlib import Path
from typing import Any


_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


def _bigrams(tokens: list[str]) -> list[str]:
    return [f"{tokens[i]}_{tokens[i+1]}" for i in range(len(tokens) - 1)]


class PolicyIndex:
    """Sub-50ms in-memory hybrid BM25 + bigram TF-IDF cosine retriever over RBI circulars."""

    def __init__(self, corpus_path: Path | None = None):
        if corpus_path is None:
            corpus_path = Path(__file__).resolve().parent / "rbi_corpus.json"
        with open(corpus_path, "r", encoding="utf-8") as f:
            self.clauses: list[dict[str, Any]] = json.load(f)

        self._n = len(self.clauses)
        self._doc_tokens: list[list[str]] = []
        self._doc_tf: list[Counter[str]] = []
        self._doc_lengths: list[int] = []
        self._df: Counter[str] = Counter()

        # Bigram TF-IDF vectors for phrase precision
        self._bg_vecs: list[dict[str, float]] = []
        self._bg_df: Counter[str] = Counter()
        doc_bgs: list[Counter[str]] = []

        for clause in self.clauses:
            kw = " ".join(clause.get("keywords", []))
            # Weight title, circular_ref, and keywords strongly
            searchable = " ".join([
                clause["clause_id"],
                clause["title"] * 2,
                clause["circular_ref"],
                clause["category"],
                clause["summary_en"],
                clause["tat"],
                clause["penalty"],
                kw * 2,
            ])
            toks = _tokenize(searchable)
            tf = Counter(toks)
            self._doc_tokens.append(toks)
            self._doc_tf.append(tf)
            self._doc_lengths.append(len(toks))
            for t in tf:
                self._df[t] += 1

            bg = Counter(_bigrams(toks))
            doc_bgs.append(bg)
            for b in bg:
                self._bg_df[b] += 1

        self._avgdl = sum(self._doc_lengths) / max(self._n, 1)

        # Precompute normalized bigram TF-IDF vectors
        for bg in doc_bgs:
            vec: dict[str, float] = {}
            norm_sq = 0.0
            for term, cnt in bg.items():
                idf = math.log((self._n + 1) / (self._bg_df[term] + 1)) + 1.0
                w = (1.0 + math.log(cnt)) * idf
                vec[term] = w
                norm_sq += w * w
            norm = math.sqrt(norm_sq) or 1.0
            for term in vec:
                vec[term] /= norm
            self._bg_vecs.append(vec)

    def search(self, query_en: str, top_k: int = 3) -> dict[str, Any]:
        t0 = time.perf_counter()
        q_tokens = _tokenize(query_en)
        if not q_tokens:
            return {"query": query_en, "latency_ms": 0.0, "matches": []}

        k1 = 1.5
        b = 0.75
        q_bg = Counter(_bigrams(q_tokens))
        q_vec: dict[str, float] = {}
        q_norm_sq = 0.0
        for term, cnt in q_bg.items():
            idf = math.log((self._n + 1) / (self._bg_df.get(term, 0) + 1)) + 1.0
            w = (1.0 + math.log(cnt)) * idf
            q_vec[term] = w
            q_norm_sq += w * w
        q_norm = math.sqrt(q_norm_sq) or 1.0
        for term in q_vec:
            q_vec[term] /= q_norm

        scored: list[tuple[float, dict[str, Any]]] = []
        for idx, clause in enumerate(self.clauses):
            bm25 = 0.0
            dl = self._doc_lengths[idx]
            tf_doc = self._doc_tf[idx]
            for qt in set(q_tokens):
                f = tf_doc.get(qt, 0)
                if f == 0:
                    continue
                df = self._df.get(qt, 0)
                idf = math.log((self._n - df + 0.5) / (df + 0.5) + 1.0)
                num = f * (k1 + 1)
                den = f + k1 * (1 - b + b * dl / max(self._avgdl, 1.0))
                bm25 += idf * (num / den)

            # Cosine over bigrams
            bg_cos = 0.0
            if q_vec:
                d_vec = self._bg_vecs[idx]
                for term, qw in q_vec.items():
                    bg_cos += qw * d_vec.get(term, 0.0)

            score = bm25 + 4.0 * bg_cos
            if score > 0:
                scored.append((score, clause))

        scored.sort(key=lambda x: x[0], reverse=True)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        results = []
        for score, cl in scored[:top_k]:
            results.append({
                "clause_id": cl["clause_id"],
                "title": cl["title"],
                "circular_ref": cl["circular_ref"],
                "category": cl["category"],
                "tat": cl["tat"],
                "penalty": cl["penalty"],
                "summary_en": cl["summary_en"],
                "vernacular_cue": cl["vernacular_cue"],
                "escalation_rule": cl["escalation_rule"],
                "relevance_score": round(score, 3),
            })

        return {
            "query": query_en,
            "latency_ms": elapsed_ms,
            "matches": results,
        }


_INDEX_SINGLETON: PolicyIndex | None = None


def get_policy_index() -> PolicyIndex:
    global _INDEX_SINGLETON
    if _INDEX_SINGLETON is None:
        _INDEX_SINGLETON = PolicyIndex()
    return _INDEX_SINGLETON
