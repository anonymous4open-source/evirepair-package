from __future__ import annotations

from ..schema import ContextUnit, SelectionResult, Task


def compute_metrics(
    task: Task,
    contexts: list[ContextUnit],
    result: SelectionResult,
    top_k: int,
) -> dict[str, float | int | str]:
    selected = [c for c in result.selected_contexts if c.type != "issue"]
    selected_top = selected[:top_k]
    selected_files = {c.source_file for c in selected_top}
    gt_files = set(task.gt_files)
    selected_gt_functions = {
        f"{c.source_file}::{c.symbol}"
        for c in selected_top
        if c.symbol and (c.is_gt_function or f"{c.source_file}::{c.symbol}" in set(task.gt_functions))
    }
    gt_functions = set(task.gt_functions)

    useful_selected = [c for c in selected_top if c.is_gt_file or c.is_gt_function]
    useful_pool = [c for c in contexts if c.type != "issue" and (c.is_gt_file or c.is_gt_function)]
    misleading_selected = [c for c in selected_top if c.is_injected_misleading]

    selected_tokens = sum(c.token_count for c in selected_top)
    useful_tokens = sum(c.token_count for c in useful_selected)
    file_recall = safe_div(len(selected_files & gt_files), len(gt_files))
    function_recall = safe_div(len(selected_gt_functions & gt_functions), len(gt_functions))
    context_precision = safe_div(len(useful_selected), len(selected_top))
    context_recall = safe_div(len({c.context_id for c in useful_selected}), len({c.context_id for c in useful_pool}))
    evidence_density = safe_div(useful_tokens, selected_tokens)
    misleading_rate = safe_div(len(misleading_selected), len(selected_top))

    return {
        "task_id": task.task_id,
        "method": result.method,
        "file_recall_at_k": round(file_recall, 6),
        "function_recall_at_k": round(function_recall, 6),
        "context_precision": round(context_precision, 6),
        "context_recall": round(context_recall, 6),
        "evidence_density": round(evidence_density, 6),
        "misleading_selection_rate": round(misleading_rate, 6),
        "selected_contexts": len(selected_top),
        "selected_tokens": selected_tokens,
        "prompt_tokens": result.prompt_tokens,
        "gt_file_count": len(gt_files),
        "gt_function_count": len(gt_functions),
        "misleading_selected": len(misleading_selected),
    }


def safe_div(numerator: int | float, denominator: int | float) -> float:
    if denominator == 0:
        return 0.0
    return float(numerator) / float(denominator)

