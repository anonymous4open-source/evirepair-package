from __future__ import annotations

from dataclasses import replace

from ..schema import ContextUnit, InjectionRecord, Task


def clone_as_injection(
    task: Task,
    context: ContextUnit,
    misleading_type: str,
    rank: int,
    structural_distance: int | None,
    similarity_score: float | None = None,
) -> tuple[ContextUnit, InjectionRecord]:
    injection_id = f"{misleading_type}:{rank}:{context.context_id}"
    metadata = dict(context.metadata)
    metadata.pop("support_kind", None)
    injected = replace(
        context,
        context_id=f"inject::{injection_id}",
        is_injected_misleading=True,
        misleading_type=misleading_type,
        similarity_score=context.similarity_score if similarity_score is None else similarity_score,
        structural_distance=structural_distance,
        risk_score=None,
        metadata={
            **metadata,
            "origin_context_id": context.context_id,
            "injection_source": "repository",
        },
    )
    gt_disjoint = not (context.is_gt_file or context.is_gt_function)
    record = InjectionRecord(
        task_id=task.task_id,
        injection_id=injection_id,
        misleading_type=misleading_type,
        source="repository",
        context_id=injected.context_id,
        text=injected.text,
        token_count=injected.token_count,
        similarity_score=injected.similarity_score,
        structural_distance=structural_distance,
        gt_disjoint=gt_disjoint,
        valid=gt_disjoint,
        rejection_reason=None if gt_disjoint else "overlaps ground-truth edit scope",
    )
    return injected, record
