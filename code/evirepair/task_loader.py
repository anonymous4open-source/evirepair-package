from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

from .schema import Task


def load_tasks(path: str | Path) -> list[Task]:
    task_path = Path(path)
    tasks: list[Task] = []
    with task_path.open("r", encoding="utf-8") as fh:
        for line_no, line in enumerate(fh, start=1):
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            tasks.append(task_from_row(row, task_path.parent, line_no))
    return tasks


def task_from_row(row: dict, base_dir: Path, line_no: int = 0) -> Task:
    task_id = (
        row.get("task_id")
        or row.get("instance_id")
        or row.get("id")
        or f"task-{line_no}"
    )
    issue = (
        row.get("issue")
        or row.get("problem_statement")
        or row.get("description")
        or row.get("title")
        or ""
    )
    repo_path_raw = row.get("repo_path") or row.get("local_repo") or row.get("checkout_path")
    if not repo_path_raw:
        repo_path_raw = row.get("repo_path_hint", "")
    repo_path = Path(repo_path_raw)
    if repo_path_raw and not repo_path.is_absolute():
        repo_path = (base_dir / repo_path).resolve()

    gt_patch = row.get("gt_patch") or row.get("patch") or row.get("gold_patch") or ""
    runtime_setting = row.get("runtime_setting") or row.get("runtime") or "static_only"
    metadata = {
        key: value
        for key, value in row.items()
        if key
        not in {
            "task_id",
            "instance_id",
            "id",
            "issue",
            "problem_statement",
            "description",
            "title",
            "repo_path",
            "local_repo",
            "checkout_path",
            "repo_path_hint",
            "repo",
            "base_commit",
            "gt_patch",
            "patch",
            "gold_patch",
            "gt_files",
            "gt_functions",
            "runtime_setting",
            "runtime",
        }
    }
    return Task(
        task_id=str(task_id),
        repo_path=repo_path,
        issue=str(issue),
        repo=str(row.get("repo", "")),
        base_commit=str(row.get("base_commit", "")),
        gt_patch=str(gt_patch),
        gt_files=normalize_paths(row.get("gt_files", [])),
        gt_functions=[str(item) for item in row.get("gt_functions", [])],
        runtime_setting=str(runtime_setting),
        metadata=metadata,
    )


def normalize_paths(paths: Iterable[str]) -> list[str]:
    return [str(Path(path).as_posix()).lstrip("./") for path in paths]

