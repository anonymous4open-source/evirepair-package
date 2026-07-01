from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping


RuntimeSetting = str


@dataclass
class Task:
    task_id: str
    repo_path: Path
    issue: str
    repo: str = ""
    base_commit: str = ""
    gt_patch: str = ""
    gt_files: list[str] = field(default_factory=list)
    gt_functions: list[str] = field(default_factory=list)
    runtime_setting: RuntimeSetting = "static_only"
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_json(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "repo": self.repo,
            "repo_path": str(self.repo_path),
            "issue": self.issue,
            "base_commit": self.base_commit,
            "gt_patch": self.gt_patch,
            "gt_files": self.gt_files,
            "gt_functions": self.gt_functions,
            "runtime_setting": self.runtime_setting,
            "metadata": public_metadata(self.metadata),
        }


@dataclass
class ContextUnit:
    task_id: str
    context_id: str
    type: str
    source_file: str
    start_line: int
    end_line: int
    text: str
    token_count: int
    symbol: str | None = None
    is_gt_file: bool = False
    is_gt_function: bool = False
    is_injected_misleading: bool = False
    misleading_type: str | None = None
    similarity_score: float | None = None
    structural_distance: int | None = None
    risk_score: float | None = None
    evidence_role: str = "supporting"
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_json(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "context_id": self.context_id,
            "type": self.type,
            "source_file": self.source_file,
            "start_line": self.start_line,
            "end_line": self.end_line,
            "text": self.text,
            "token_count": self.token_count,
            "symbol": self.symbol,
            "is_gt_file": self.is_gt_file,
            "is_gt_function": self.is_gt_function,
            "is_injected_misleading": self.is_injected_misleading,
            "misleading_type": self.misleading_type,
            "similarity_score": self.similarity_score,
            "structural_distance": self.structural_distance,
            "risk_score": self.risk_score,
            "evidence_role": self.evidence_role,
            "metadata": public_metadata(self.metadata),
        }

    @classmethod
    def from_json(cls, row: dict[str, Any]) -> "ContextUnit":
        return cls(**row)


@dataclass
class InjectionRecord:
    task_id: str
    injection_id: str
    misleading_type: str
    source: str
    context_id: str
    text: str
    token_count: int
    similarity_score: float | None
    structural_distance: int | None
    gt_disjoint: bool
    valid: bool
    rejection_reason: str | None = None

    def to_json(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "injection_id": self.injection_id,
            "misleading_type": self.misleading_type,
            "source": self.source,
            "context_id": self.context_id,
            "text": self.text,
            "token_count": self.token_count,
            "similarity_score": self.similarity_score,
            "structural_distance": self.structural_distance,
            "gt_disjoint": self.gt_disjoint,
            "valid": self.valid,
            "rejection_reason": self.rejection_reason,
        }


@dataclass
class SelectionResult:
    method: str
    selected_contexts: list[ContextUnit]
    prompt_tokens: int
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_json(self) -> dict[str, Any]:
        return {
            "method": self.method,
            "selected_context_ids": [c.context_id for c in self.selected_contexts],
            "selected_contexts": [c.to_json() for c in self.selected_contexts],
            "prompt_tokens": self.prompt_tokens,
            "metadata": public_metadata(self.metadata),
        }


def public_metadata(metadata: dict[str, Any]) -> dict[str, Any]:
    return {
        str(key): public_value(value)
        for key, value in metadata.items()
        if not str(key).startswith("_")
    }


def public_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {
            str(key): public_value(item)
            for key, item in value.items()
            if not str(key).startswith("_")
        }
    if isinstance(value, set):
        return sorted(public_value(item) for item in value)
    if isinstance(value, (list, tuple)):
        return [public_value(item) for item in value]
    return value
