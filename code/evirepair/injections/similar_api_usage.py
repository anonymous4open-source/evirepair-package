from __future__ import annotations

import re

from ..schema import ContextUnit, InjectionRecord, Task
from ..text import term_set
from .common import clone_as_injection


CALL_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?)\s*\(")
ATTR_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*)")


def extract_patch_api_terms(patch: str) -> set[str]:
    terms: set[str] = set()
    for match in CALL_RE.finditer(patch):
        name = match.group(1)
        terms.add(name)
        terms.add(name.split(".")[-1])
    for match in ATTR_RE.finditer(patch):
        name = match.group(1)
        terms.add(name)
        terms.add(name.split(".")[-1])
    return {term for term in terms if len(term) > 2}


def inject_similar_api_usage(
    task: Task,
    contexts: list[ContextUnit],
    count: int = 1,
) -> tuple[list[ContextUnit], list[InjectionRecord]]:
    api_terms = extract_patch_api_terms(task.gt_patch)
    if not api_terms:
        return [], []
    candidates: list[tuple[int, ContextUnit]] = []
    for context in contexts:
        if context.type == "issue" or context.is_gt_file or context.is_gt_function:
            continue
        context_terms = set(context.metadata.get("symbols", [])) | set(context.metadata.get("calls", []))
        overlap = api_terms & context_terms
        if overlap:
            candidates.append((len(overlap), context))
    ranked = sorted(
        candidates,
        key=lambda item: (item[0], float(item[1].similarity_score or 0.0)),
        reverse=True,
    )
    injected: list[ContextUnit] = []
    records: list[InjectionRecord] = []
    for rank, (_, context) in enumerate(ranked[:count], start=1):
        unit, record = clone_as_injection(
            task,
            context,
            "similar_api_usage",
            rank,
            structural_distance=4,
        )
        injected.append(unit)
        records.append(record)
    return injected, records
