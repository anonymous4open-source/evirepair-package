from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from pathlib import Path


DIFF_FILE_RE = re.compile(r"^diff --git a/(.*?) b/(.*?)$")
HUNK_RE = re.compile(r"^@@ -(?P<old_start>\d+)(?:,(?P<old_len>\d+))? \+(?P<new_start>\d+)(?:,(?P<new_len>\d+))? @@")


@dataclass
class ChangedFile:
    path: str
    old_changed_lines: set[int]
    new_changed_lines: set[int]


def extract_modified_files(patch: str) -> list[str]:
    files: list[str] = []
    for line in patch.splitlines():
        match = DIFF_FILE_RE.match(line)
        if match:
            path = match.group(2)
            if path != "/dev/null":
                files.append(path)
    return sorted(set(files))


def parse_patch_changed_lines(patch: str) -> list[ChangedFile]:
    changed: dict[str, ChangedFile] = {}
    current: ChangedFile | None = None
    old_line = 0
    new_line = 0
    for raw in patch.splitlines():
        file_match = DIFF_FILE_RE.match(raw)
        if file_match:
            path = file_match.group(2)
            current = ChangedFile(path=path, old_changed_lines=set(), new_changed_lines=set())
            changed[path] = current
            continue
        if current is None:
            continue
        hunk_match = HUNK_RE.match(raw)
        if hunk_match:
            old_line = int(hunk_match.group("old_start"))
            new_line = int(hunk_match.group("new_start"))
            continue
        if raw.startswith("+++") or raw.startswith("---"):
            continue
        if raw.startswith("-"):
            current.old_changed_lines.add(old_line)
            old_line += 1
            continue
        if raw.startswith("+"):
            current.new_changed_lines.add(new_line)
            if old_line > 0:
                current.old_changed_lines.add(max(1, old_line - 1))
            new_line += 1
            continue
        if raw.startswith(" "):
            old_line += 1
            new_line += 1
    return list(changed.values())


def extract_modified_functions(repo_path: Path, patch: str) -> list[str]:
    functions: set[str] = set()
    for changed in parse_patch_changed_lines(patch):
        if not changed.path.endswith(".py"):
            continue
        file_path = repo_path / changed.path
        if not file_path.exists():
            continue
        ranges = python_function_ranges(file_path)
        for qualname, start, end in ranges:
            if any(start <= line <= end for line in changed.old_changed_lines):
                functions.add(f"{changed.path}::{qualname}")
    return sorted(functions)


def python_function_ranges(file_path: Path) -> list[tuple[str, int, int]]:
    try:
        text = file_path.read_text(encoding="utf-8")
        tree = ast.parse(text)
    except (OSError, SyntaxError, UnicodeDecodeError):
        return []

    ranges: list[tuple[str, int, int]] = []

    class Visitor(ast.NodeVisitor):
        def __init__(self) -> None:
            self.stack: list[str] = []

        def visit_ClassDef(self, node: ast.ClassDef) -> None:
            self.stack.append(node.name)
            self.generic_visit(node)
            self.stack.pop()

        def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
            self._record(node)
            self.stack.append(node.name)
            self.generic_visit(node)
            self.stack.pop()

        def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
            self._record(node)
            self.stack.append(node.name)
            self.generic_visit(node)
            self.stack.pop()

        def _record(self, node: ast.AST) -> None:
            name = getattr(node, "name", "<lambda>")
            qualname = ".".join(self.stack + [name])
            start = getattr(node, "lineno", 1)
            end = getattr(node, "end_lineno", start)
            ranges.append((qualname, start, end))

    Visitor().visit(tree)
    return ranges


def enrich_task_ground_truth(task) -> None:
    if task.gt_patch:
        if not task.gt_files:
            task.gt_files = extract_modified_files(task.gt_patch)
        if not task.gt_functions and task.repo_path.exists():
            task.gt_functions = extract_modified_functions(task.repo_path, task.gt_patch)

