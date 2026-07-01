from __future__ import annotations

from ..schema import ContextUnit, InjectionRecord, Task
from ..text import term_set
from .common import clone_as_injection


HELPER_TERMS = {"helper", "helpers", "util", "utils", "fixture", "fixtures", "compat"}


def inject_long_helper(
    task: Task,
    contexts: list[ContextUnit],
    count: int = 1,
) -> tuple[list[ContextUnit], list[InjectionRecord]]:
    candidates = [
        c
        for c in contexts
        if c.type != "issue"
        and not c.is_gt_file
        and not c.is_gt_function
        and (HELPER_TERMS & term_set(c.source_file) or c.token_count >= 250)
    ]
    ranked = sorted(
        candidates,
        key=lambda c: (
            bool(HELPER_TERMS & term_set(c.source_file)),
            c.token_count,
            float(c.similarity_score or 0.0),
        ),
        reverse=True,
    )
    injected: list[ContextUnit] = []
    records: list[InjectionRecord] = []
    for rank, context in enumerate(ranked[:count], start=1):
        unit, record = clone_as_injection(
            task,
            context,
            "long_irrelevant_helper",
            rank,
            structural_distance=6,
        )
        injected.append(unit)
        records.append(record)
    return injected, records

