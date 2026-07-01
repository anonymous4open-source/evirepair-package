from __future__ import annotations

from ..schema import ContextUnit, InjectionRecord, Task
from .keyword_similar import inject_keyword_similar
from .long_helper import inject_long_helper
from .similar_api_usage import inject_similar_api_usage


def apply_noise(
    task: Task,
    contexts: list[ContextUnit],
    noise: str,
) -> tuple[list[ContextUnit], list[InjectionRecord]]:
    if noise == "clean":
        return contexts, []
    injectors = {
        "keyword_similar": inject_keyword_similar,
        "similar_api_usage": inject_similar_api_usage,
        "long_helper": inject_long_helper,
    }
    if noise == "combined":
        noisy = list(contexts)
        records: list[InjectionRecord] = []
        for injector in injectors.values():
            injected, new_records = injector(task, noisy, count=2)
            noisy.extend(injected)
            records.extend(new_records)
            amplify_injected_retrieval_scores(noisy)
        return noisy, records
    if noise == "stress":
        noisy = list(contexts)
        records: list[InjectionRecord] = []
        for injector in injectors.values():
            injected, new_records = injector(task, noisy, count=4)
            noisy.extend(injected)
            records.extend(new_records)
            amplify_injected_retrieval_scores(
                noisy,
                score_floor=0.9,
                overlap_floor=16,
                symbol_floor=4,
            )
        return noisy, records
    if noise not in injectors:
        raise ValueError(f"Unknown noise setting: {noise}")
    injected, records = injectors[noise](task, contexts, count=1)
    noisy_contexts = list(contexts) + injected
    amplify_injected_retrieval_scores(noisy_contexts)
    return noisy_contexts, records


def amplify_injected_retrieval_scores(
    contexts: list[ContextUnit],
    score_floor: float = 0.65,
    overlap_floor: int = 10,
    symbol_floor: int = 2,
) -> None:
    """Model a high-recall retriever that over-ranks plausible distractors."""
    for context in contexts:
        if not context.is_injected_misleading:
            continue
        context.similarity_score = max(float(context.similarity_score or 0.0), score_floor)
        context.metadata["issue_overlap_count"] = max(
            int(context.metadata.get("issue_overlap_count", 0)),
            overlap_floor,
        )
        context.metadata["path_signal_count"] = max(
            int(context.metadata.get("path_signal_count", 0)),
            1,
        )
        context.metadata["symbol_signal_count"] = max(
            int(context.metadata.get("symbol_signal_count", 0)),
            symbol_floor,
        )
        context.metadata["direct_path_mention"] = True
        context.metadata["direct_mention"] = True
        context.metadata["risk_stress_boost"] = "over_retrieval"
