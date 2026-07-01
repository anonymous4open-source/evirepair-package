from __future__ import annotations

from ..schema import ContextUnit, SelectionResult


class AllContextSelector:
    name = "all_context"

    def select(
        self,
        issue: str,
        contexts: list[ContextUnit],
        token_budget: int,
        top_k: int,
    ) -> SelectionResult:
        issue_contexts = [c for c in contexts if c.type == "issue"]
        candidates = sorted(
            [c for c in contexts if c.type != "issue"],
            key=lambda c: (-float(c.similarity_score or 0.0), c.token_count, c.context_id),
        )
        selected = list(issue_contexts)
        used = sum(c.token_count for c in selected)
        for context in candidates:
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
            metadata={"policy": "similarity_order_budget_fill"},
        )

