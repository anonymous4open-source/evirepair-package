from __future__ import annotations

import math
from collections import Counter

from ..schema import ContextUnit, SelectionResult
from ..text import tokenize


class BM25Selector:
    name = "bm25"

    def __init__(self, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b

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
        selected = list(issue_contexts)
        used = sum(c.token_count for c in selected)
        for context in ranked:
            if len([c for c in selected if c.type != "issue"]) >= top_k:
                break
            if used + context.token_count > token_budget:
                continue
            selected.append(context)
            used += context.token_count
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
        doc_tokens = {c.context_id: context_tokens(c) for c in contexts}
        doc_len = {cid: len(tokens) for cid, tokens in doc_tokens.items()}
        avg_len = sum(doc_len.values()) / max(1, len(doc_len))
        df: Counter[str] = Counter()
        for tokens in doc_tokens.values():
            df.update(set(tokens))
        n_docs = len(contexts)
        query_terms = Counter(query)
        scores: dict[str, float] = {}
        for context in contexts:
            tf = context_counter(context)
            score = 0.0
            for term, qtf in query_terms.items():
                if term not in tf:
                    continue
                idf = math.log(1 + (n_docs - df[term] + 0.5) / (df[term] + 0.5))
                freq = tf[term]
                denom = freq + self.k1 * (1 - self.b + self.b * doc_len[context.context_id] / avg_len)
                score += qtf * idf * (freq * (self.k1 + 1)) / denom
            scores[context.context_id] = score
        return scores


def context_tokens(context: ContextUnit) -> list[str]:
    cached = context.metadata.get("_tokens")
    if isinstance(cached, list):
        return cached
    return tokenize(context.text)


def context_counter(context: ContextUnit) -> Counter[str]:
    cached = context.metadata.get("_token_counter")
    if isinstance(cached, Counter):
        return cached
    return Counter(context_tokens(context))
