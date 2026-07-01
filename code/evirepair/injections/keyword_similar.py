from __future__ import annotations

from ..schema import ContextUnit, InjectionRecord, Task
from .common import clone_as_injection


def inject_keyword_similar(
    task: Task,
    contexts: list[ContextUnit],
    count: int = 1,
) -> tuple[list[ContextUnit], list[InjectionRecord]]:
    candidates = [
        c
        for c in contexts
        if c.type not in {"issue"}
        and not c.is_gt_file
        and not c.is_gt_function
        and (c.similarity_score or 0.0) > 0.0
    ]
    ranked = sorted(
        candidates,
        key=lambda c: (
            float(c.similarity_score or 0.0),
            int(c.metadata.get("issue_overlap_count", 0)),
            -c.token_count,
        ),
        reverse=True,
    )
    injected: list[ContextUnit] = []
    records: list[InjectionRecord] = []
    for rank, context in enumerate(ranked[:count], start=1):
        unit, record = clone_as_injection(
            task,
            context,
            "keyword_similar_unsupported",
            rank,
            structural_distance=5,
        )
        injected.append(unit)
        records.append(record)
    return injected, records

