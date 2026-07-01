from __future__ import annotations

from ..schema import ContextUnit, SelectionResult


class OracleSelector:
    name = "oracle"

    def select(
        self,
        issue: str,
        contexts: list[ContextUnit],
        token_budget: int,
        top_k: int,
    ) -> SelectionResult:
        selected = [c for c in contexts if c.type == "issue"]
        candidates = [
            c for c in contexts if c.type != "issue" and (c.is_gt_function or c.is_gt_file)
        ]
        candidates.sort(key=lambda c: (not c.is_gt_function, c.token_count, c.context_id))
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
            metadata={"analysis_only": True},
        )

