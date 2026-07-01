from __future__ import annotations

import math
from collections import Counter

from ..schema import ContextUnit, SelectionResult
from ..text import jaccard, path_terms, term_set, tokenize
from .bm25 import BM25Selector


class TFIDFSelector:
    name = "tfidf"

    def select(
        self,
        issue: str,
        contexts: list[ContextUnit],
        token_budget: int,
        top_k: int,
    ) -> SelectionResult:
        issue_contexts = [c for c in contexts if c.type == "issue"]
        candidates = [c for c in contexts if c.type != "issue"]
        scores = self._score(issue, candidates)
        ranked = sorted(candidates, key=lambda c: scores.get(c.context_id, 0.0), reverse=True)
        selected, used = _budgeted_select(issue_contexts, ranked, token_budget, top_k)
        return SelectionResult(
            method=self.name,
            selected_contexts=selected,
            prompt_tokens=used,
            metadata={"scores": scores},
        )

    def _score(self, issue: str, contexts: list[ContextUnit]) -> dict[str, float]:
        query = tokenize(issue)
        if not contexts or not query:
            return {}
        doc_tokens = {c.context_id: _context_tokens(c) for c in contexts}
        df: Counter[str] = Counter()
        for tokens in doc_tokens.values():
            df.update(set(tokens))
        n_docs = len(contexts)
        query_tf = Counter(query)
        query_vec = _tfidf_vector(query_tf, df, n_docs)
        scores: dict[str, float] = {}
        for context in contexts:
            doc_vec = _tfidf_vector(Counter(doc_tokens[context.context_id]), df, n_docs)
            scores[context.context_id] = _cosine(query_vec, doc_vec)
        return scores


class IssueCoverageSelector:
    name = "issue_coverage"

    def select(
        self,
        issue: str,
        contexts: list[ContextUnit],
        token_budget: int,
        top_k: int,
    ) -> SelectionResult:
        issue_contexts = [c for c in contexts if c.type == "issue"]
        candidates = [c for c in contexts if c.type != "issue"]
        selected = list(issue_contexts)
        used = sum(c.token_count for c in selected)
        uncovered = _high_signal_terms(issue)
        scores: dict[str, float] = {}

        while len([c for c in selected if c.type != "issue"]) < top_k:
            feasible = [
                c
                for c in candidates
                if c.context_id not in {item.context_id for item in selected}
                and used + c.token_count <= token_budget
            ]
            if not feasible:
                break
            ranked = sorted(
                feasible,
                key=lambda c: self._score(c, uncovered),
                reverse=True,
            )
            best = ranked[0]
            best_score = self._score(best, uncovered)
            if best_score <= 0.0:
                break
            selected.append(best)
            used += best.token_count
            scores[best.context_id] = best_score
            uncovered -= _context_terms(best)

        return SelectionResult(
            method=self.name,
            selected_contexts=selected,
            prompt_tokens=used,
            metadata={"scores": scores, "uncovered_terms": sorted(uncovered)},
        )

    def _score(self, context: ContextUnit, uncovered: set[str]) -> float:
        context_terms = _context_terms(context)
        new_terms = uncovered & context_terms
        direct_bonus = 0.0
        if context.metadata.get("stack_frame_hit"):
            direct_bonus += 2.0
        if context.metadata.get("direct_symbol_mention"):
            direct_bonus += 1.5
        if context.metadata.get("direct_file_mention"):
            direct_bonus += 1.0
        path_signal = int(context.metadata.get("path_signal_count", 0))
        symbol_signal = int(context.metadata.get("symbol_signal_count", 0))
        compactness = 1.0 / (1.0 + context.token_count / 350.0)
        production_bonus = 0.3 if context.type in {"function", "file", "config"} else 0.0
        return (
            1.2 * len(new_terms)
            + direct_bonus
            + 0.7 * symbol_signal
            + 0.4 * path_signal
            + production_bonus
            + 0.2 * compactness
        )


class BM25StructuralSelector:
    name = "bm25_structural"

    def __init__(self) -> None:
        self._bm25 = BM25Selector()

    def select(
        self,
        issue: str,
        contexts: list[ContextUnit],
        token_budget: int,
        top_k: int,
    ) -> SelectionResult:
        issue_contexts = [c for c in contexts if c.type == "issue"]
        candidates = [c for c in contexts if c.type != "issue"]
        bm25_scores = self._bm25._score(issue, candidates)
        max_bm25 = max(bm25_scores.values(), default=1.0) or 1.0
        issue_terms = _high_signal_terms(issue)
        scores = {
            context.context_id: self._score(context, issue_terms, bm25_scores, max_bm25)
            for context in candidates
        }
        ranked = sorted(candidates, key=lambda c: scores.get(c.context_id, 0.0), reverse=True)
        selected, used = _budgeted_select(issue_contexts, ranked, token_budget, top_k)
        return SelectionResult(
            method=self.name,
            selected_contexts=selected,
            prompt_tokens=used,
            metadata={"scores": scores, "bm25_scores": bm25_scores},
        )

    def _score(
        self,
        context: ContextUnit,
        issue_terms: set[str],
        bm25_scores: dict[str, float],
        max_bm25: float,
    ) -> float:
        bm25 = bm25_scores.get(context.context_id, 0.0) / max_bm25
        overlap = len(issue_terms & _context_terms(context))
        path_overlap = jaccard(issue_terms, path_terms(context.source_file))
        path_signal = int(context.metadata.get("path_signal_count", 0))
        symbol_signal = int(context.metadata.get("symbol_signal_count", 0))
        structural = 0.0
        if context.structural_distance is not None:
            structural = 1.0 / (1.0 + float(context.structural_distance))
        direct_bonus = 0.0
        if context.metadata.get("stack_frame_hit"):
            direct_bonus += 2.0
        if context.metadata.get("direct_symbol_mention"):
            direct_bonus += 1.4
        if context.metadata.get("direct_file_mention"):
            direct_bonus += 0.9
        production_bonus = 0.4 if context.type in {"function", "file"} else 0.0
        compactness = 1.0 / (1.0 + context.token_count / 500.0)
        return (
            2.0 * bm25
            + 0.16 * overlap
            + 1.1 * path_overlap
            + 0.7 * symbol_signal
            + 0.45 * path_signal
            + 0.5 * structural
            + direct_bonus
            + production_bonus
            + 0.15 * compactness
        )


def _budgeted_select(
    issue_contexts: list[ContextUnit],
    ranked: list[ContextUnit],
    token_budget: int,
    top_k: int,
) -> tuple[list[ContextUnit], int]:
    selected = list(issue_contexts)
    used = sum(c.token_count for c in selected)
    for context in ranked:
        if len([c for c in selected if c.type != "issue"]) >= top_k:
            break
        if used + context.token_count > token_budget:
            continue
        selected.append(context)
        used += context.token_count
    return selected, used


def _tfidf_vector(tf: Counter[str], df: Counter[str], n_docs: int) -> dict[str, float]:
    vec: dict[str, float] = {}
    for term, freq in tf.items():
        idf = math.log(1.0 + (n_docs + 1.0) / (df.get(term, 0) + 1.0))
        vec[term] = (1.0 + math.log(freq)) * idf
    return vec


def _cosine(left: dict[str, float], right: dict[str, float]) -> float:
    if not left or not right:
        return 0.0
    dot = sum(value * right.get(term, 0.0) for term, value in left.items())
    norm_left = math.sqrt(sum(value * value for value in left.values()))
    norm_right = math.sqrt(sum(value * value for value in right.values()))
    if norm_left == 0.0 or norm_right == 0.0:
        return 0.0
    return dot / (norm_left * norm_right)


def _high_signal_terms(text: str) -> set[str]:
    return {term for term in term_set(text) if len(term) >= 3}


def _context_terms(context: ContextUnit) -> set[str]:
    terms = set(context.metadata.get("symbols", []))
    terms.update(path_terms(context.source_file))
    if context.symbol:
        terms.update(term_set(context.symbol))
    defined_name = context.metadata.get("defined_name")
    if defined_name:
        terms.update(term_set(str(defined_name)))
    return terms


def _context_tokens(context: ContextUnit) -> list[str]:
    cached = context.metadata.get("_tokens")
    if isinstance(cached, list):
        return cached
    return tokenize(context.text)
