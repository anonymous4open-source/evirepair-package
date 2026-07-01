from __future__ import annotations

import ast
import hashlib
import json
import os
import re
from collections import Counter
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Iterable

from .schema import ContextUnit, Task
from .text import approx_token_count, compact_text, path_terms, tokenize


CODE_SUFFIXES = {".py"}
DOC_SUFFIXES = {".md", ".rst", ".txt"}
CONFIG_SUFFIXES = {".toml", ".yaml", ".yml", ".json", ".ini", ".cfg"}
EXCLUDED_DIRS = {
    ".git",
    ".hg",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".tox",
    ".venv",
    "__pycache__",
    "build",
    "dist",
    "node_modules",
}
MAX_FILE_CONTEXT_CACHE_ENTRIES = 50_000
FULL_SCAN_FILE_LIMIT = int(os.environ.get("EVIREPAIR_FULL_SCAN_FILE_LIMIT", "900"))
MAX_INDEX_FILES = int(os.environ.get("EVIREPAIR_MAX_INDEX_FILES", "450"))
_FILE_CONTEXT_CACHE: dict[tuple[str, str], list[ContextUnit]] = {}

FILE_HINT_RE = re.compile(r"[\w./\\-]+\.(?:py|rst|md|txt|toml|yaml|yml|json|ini|cfg)")
TEST_NODE_RE = re.compile(r"(?P<path>[\w./\\-]+\.py)(?:::|$)")
STOP_SIGNAL_TERMS = {
    "and",
    "are",
    "arg",
    "args",
    "bug",
    "call",
    "can",
    "class",
    "code",
    "does",
    "error",
    "file",
    "for",
    "from",
    "get",
    "has",
    "have",
    "import",
    "issue",
    "line",
    "module",
    "not",
    "one",
    "only",
    "path",
    "py",
    "python",
    "return",
    "self",
    "should",
    "test",
    "the",
    "this",
    "value",
    "when",
    "with",
}


@dataclass
class RepoIndex:
    task: Task
    contexts: list[ContextUnit] = field(default_factory=list)
    functions_by_name: dict[str, list[ContextUnit]] = field(default_factory=dict)
    contexts_by_id: dict[str, ContextUnit] = field(default_factory=dict)

    def add(self, context: ContextUnit) -> None:
        self.contexts.append(context)
        self.contexts_by_id[context.context_id] = context
        if context.symbol:
            self.functions_by_name.setdefault(context.symbol.split(".")[-1], []).append(context)
            self.functions_by_name.setdefault(context.symbol, []).append(context)


def build_repo_index(task: Task, max_file_bytes: int = 300_000) -> RepoIndex:
    if not task.repo_path.exists():
        raise FileNotFoundError(f"Repository path does not exist: {task.repo_path}")
    index = RepoIndex(task=task)
    for file_path in iter_source_files(task.repo_path, task):
        try:
            if file_path.stat().st_size > max_file_bytes:
                continue
            text = file_path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        rel_path = file_path.relative_to(task.repo_path).as_posix()
        suffix = file_path.suffix.lower()
        contexts = cached_contexts_for_file(task, rel_path, text, suffix)
        for context in contexts:
            mark_ground_truth(context, task)
            index.add(context)
    return index


def cached_contexts_for_file(
    task: Task,
    rel_path: str,
    text: str,
    suffix: str,
) -> list[ContextUnit]:
    digest = hashlib.sha1(text.encode("utf-8", errors="ignore")).hexdigest()
    cache_key = (rel_path, digest)
    cached = _FILE_CONTEXT_CACHE.get(cache_key)
    if cached is None:
        if suffix in CODE_SUFFIXES:
            contexts = python_contexts(task, rel_path, text)
        elif suffix in DOC_SUFFIXES:
            contexts = chunk_text_file(task, rel_path, text, "doc")
        elif suffix in CONFIG_SUFFIXES:
            contexts = chunk_text_file(task, rel_path, text, "config", max_lines=80)
        else:
            contexts = []
        cached = [cache_context(context) for context in contexts]
        if len(_FILE_CONTEXT_CACHE) < MAX_FILE_CONTEXT_CACHE_ENTRIES:
            _FILE_CONTEXT_CACHE[cache_key] = cached
    return [context_for_task(context, task) for context in cached]


def cache_context(context: ContextUnit) -> ContextUnit:
    return replace(
        context,
        task_id="",
        is_gt_file=False,
        is_gt_function=False,
        metadata=dict(context.metadata),
    )


def context_for_task(context: ContextUnit, task: Task) -> ContextUnit:
    return replace(
        context,
        task_id=task.task_id,
        is_gt_file=False,
        is_gt_function=False,
        risk_score=None,
        metadata=dict(context.metadata),
    )


def iter_source_files(repo_path: Path, task: Task | None = None) -> Iterable[Path]:
    files: list[Path] = []
    for path in repo_path.rglob("*"):
        if path.is_dir():
            continue
        if any(part in EXCLUDED_DIRS for part in path.parts):
            continue
        if path.suffix.lower() in CODE_SUFFIXES | DOC_SUFFIXES | CONFIG_SUFFIXES:
            files.append(path)
    if task is None or len(files) <= FULL_SCAN_FILE_LIMIT or os.environ.get("EVIREPAIR_FULL_REPO_INDEX") == "1":
        yield from files
        return
    yield from rank_candidate_files(task, repo_path, files)


def rank_candidate_files(task: Task, repo_path: Path, files: list[Path]) -> list[Path]:
    signal_text = build_candidate_signal_text(task)
    signal_terms = meaningful_signal_terms(signal_text)
    path_hints = extract_path_hints(signal_text)
    scored: list[tuple[int, str, Path]] = []
    for path in files:
        rel_path = path.relative_to(repo_path).as_posix().lower()
        score = score_candidate_path(rel_path, path_hints, signal_terms)
        if score > 0:
            scored.append((-score, rel_path, path))
    scored.sort()
    selected = [path for _score, _rel, path in scored[:MAX_INDEX_FILES]]
    if selected:
        return selected
    return sorted(files, key=lambda item: item.relative_to(repo_path).as_posix())[:MAX_INDEX_FILES]


def build_candidate_signal_text(task: Task) -> str:
    signals = [task.issue]
    for key in ("FAIL_TO_PASS", "PASS_TO_PASS", "hints_text"):
        value = metadata_value(task.metadata, key)
        if key in {"FAIL_TO_PASS", "PASS_TO_PASS"}:
            signals.extend(parse_string_list(value)[:40])
        elif value:
            signals.append(str(value)[:4000])
    return "\n".join(signal for signal in signals if signal)


def score_candidate_path(rel_path: str, path_hints: set[str], signal_terms: set[str]) -> int:
    path = Path(rel_path)
    terms = path_terms(rel_path)
    score = 0
    for hint in path_hints:
        if rel_path == hint or rel_path.endswith("/" + hint) or rel_path.endswith(hint):
            score += 250
        elif hint in rel_path:
            score += 120
        else:
            hint_terms = path_terms(hint)
            shared = terms & hint_terms
            if len(shared) >= 2:
                score += 45 * len(shared)
    shared_terms = terms & signal_terms
    score += 8 * len(shared_terms)
    stem = path.stem.lower()
    if stem and stem not in STOP_SIGNAL_TERMS and stem in signal_terms:
        score += 35
    if is_test_path(rel_path) and {"test", "tests"} & signal_terms:
        score += 12
    if path.suffix.lower() in DOC_SUFFIXES and {"doc", "docs", "documentation", "rst", "sphinx"} & signal_terms:
        score += 10
    return score


def meaningful_signal_terms(text: str) -> set[str]:
    return {
        term
        for term in tokenize(text)
        if len(term) >= 3 and term not in STOP_SIGNAL_TERMS
    }


def extract_path_hints(text: str) -> set[str]:
    hints: set[str] = set()
    for regex in (FILE_HINT_RE, TEST_NODE_RE):
        for match in regex.finditer(text):
            value = match.groupdict().get("path") or match.group(0)
            cleaned = normalize_hint_path(value)
            if cleaned:
                hints.add(cleaned)
    return hints


def normalize_hint_path(value: str) -> str:
    cleaned = value.strip().strip("'\"`.,:;()[]{}").replace("\\", "/").lower()
    cleaned = cleaned.lstrip("./")
    parts = [part for part in cleaned.split("/") if part and part not in {"site-packages", "src"}]
    if not parts:
        return ""
    return "/".join(parts[-8:])


def metadata_value(metadata: dict[str, Any], key: str) -> Any:
    if key in metadata:
        return metadata[key]
    nested = metadata.get("metadata")
    if isinstance(nested, dict):
        return nested.get(key)
    return None


def parse_string_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item) for item in value]
    if not isinstance(value, str):
        return []
    text = value.strip()
    if not text:
        return []
    for parser in (json.loads, ast.literal_eval):
        try:
            parsed = parser(text)
        except (ValueError, SyntaxError, TypeError, json.JSONDecodeError):
            continue
        if isinstance(parsed, list):
            return [str(item) for item in parsed]
    return [text]


def python_contexts(task: Task, rel_path: str, text: str) -> list[ContextUnit]:
    lines = text.splitlines()
    try:
        tree = ast.parse(text)
    except (SyntaxError, RecursionError):
        return [file_context(task, rel_path, text, "file")]

    contexts: list[ContextUnit] = []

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
            snippet = "\n".join(lines[start - 1 : end])
            calls = sorted(extract_calls(node))
            tokens = tokenize(snippet)
            path_term_values = path_terms(rel_path)
            symbol_terms = set(tokenize(qualname))
            symbol_set = set(tokens) | path_term_values | symbol_terms
            symbols = sorted(symbol_set)
            context_id = stable_context_id(rel_path, start, end, qualname)
            role = "behavior_constraint" if is_test_path(rel_path) else "edit_support"
            contexts.append(
                ContextUnit(
                    task_id=task.task_id,
                    context_id=context_id,
                    type="test" if is_test_path(rel_path) else "function",
                    source_file=rel_path,
                    start_line=start,
                    end_line=end,
                    text=snippet,
                    token_count=approx_token_count(snippet),
                    symbol=qualname,
                    evidence_role=role,
                    metadata={
                        "defined_name": name,
                        "qualname": qualname,
                        "calls": calls,
                        "symbols": symbols,
                        "_tokens": tokens,
                        "_token_counter": Counter(tokens),
                        "_symbol_set": symbol_set,
                        "_path_terms": path_term_values,
                        "_raw_path_parts": raw_path_parts(rel_path),
                        "_symbol_terms": symbol_terms,
                        "_direct_raw_candidates": direct_raw_candidates(rel_path),
                        "_direct_symbol_candidates": direct_symbol_candidates(qualname, name),
                    },
                )
            )

    try:
        Visitor().visit(tree)
    except RecursionError:
        return [file_context(task, rel_path, text, "test" if is_test_path(rel_path) else "file")]
    if contexts:
        return contexts
    return [file_context(task, rel_path, text, "test" if is_test_path(rel_path) else "file")]


def extract_calls(node: ast.AST) -> set[str]:
    calls: set[str] = set()
    for child in ast.walk(node):
        if not isinstance(child, ast.Call):
            continue
        name = call_name(child.func)
        if name:
            calls.add(name)
            calls.add(name.split(".")[-1])
    return calls


def call_name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parent = call_name(node.value)
        if parent:
            return f"{parent}.{node.attr}"
        return node.attr
    return None


def chunk_text_file(
    task: Task,
    rel_path: str,
    text: str,
    context_type: str,
    max_lines: int = 100,
) -> list[ContextUnit]:
    lines = text.splitlines()
    if not lines:
        return []
    contexts: list[ContextUnit] = []
    for start in range(0, len(lines), max_lines):
        chunk = "\n".join(lines[start : start + max_lines])
        end = min(len(lines), start + max_lines)
        context_id = stable_context_id(rel_path, start + 1, end, context_type)
        tokens = tokenize(chunk)
        path_term_values = path_terms(rel_path)
        symbol_set = set(tokens) | path_term_values
        contexts.append(
            ContextUnit(
                task_id=task.task_id,
                context_id=context_id,
                type=context_type,
                source_file=rel_path,
                start_line=start + 1,
                end_line=end,
                text=compact_text(chunk),
                token_count=approx_token_count(chunk),
                evidence_role="behavior_constraint" if context_type == "doc" else "supporting",
                metadata={
                    "symbols": sorted(symbol_set),
                    "_tokens": tokens,
                    "_token_counter": Counter(tokens),
                    "_symbol_set": symbol_set,
                    "_path_terms": path_term_values,
                    "_raw_path_parts": raw_path_parts(rel_path),
                    "_symbol_terms": set(),
                    "_direct_raw_candidates": direct_raw_candidates(rel_path),
                    "_direct_symbol_candidates": set(),
                },
            )
        )
    return contexts


def file_context(task: Task, rel_path: str, text: str, context_type: str) -> ContextUnit:
    lines = text.splitlines()
    context_id = stable_context_id(rel_path, 1, max(1, len(lines)), context_type)
    tokens = tokenize(text)
    path_term_values = path_terms(rel_path)
    symbol_set = set(tokens) | path_term_values
    return ContextUnit(
        task_id=task.task_id,
        context_id=context_id,
        type=context_type,
        source_file=rel_path,
        start_line=1,
        end_line=max(1, len(lines)),
        text=compact_text(text),
        token_count=approx_token_count(text),
        evidence_role="behavior_constraint" if context_type == "test" else "supporting",
        metadata={
            "symbols": sorted(symbol_set),
            "_tokens": tokens,
            "_token_counter": Counter(tokens),
            "_symbol_set": symbol_set,
            "_path_terms": path_term_values,
            "_raw_path_parts": raw_path_parts(rel_path),
            "_symbol_terms": set(),
            "_direct_raw_candidates": direct_raw_candidates(rel_path),
            "_direct_symbol_candidates": set(),
        },
    )


def mark_ground_truth(context: ContextUnit, task: Task) -> None:
    context.is_gt_file = context.source_file in set(task.gt_files)
    if context.symbol:
        key = f"{context.source_file}::{context.symbol}"
        context.is_gt_function = key in set(task.gt_functions)
    if context.is_gt_function:
        context.evidence_role = "edit_support"


def is_test_path(path: str) -> bool:
    lowered = path.lower()
    return "/test" in lowered or lowered.startswith("test") or "_test.py" in lowered


def raw_path_parts(path: str) -> list[str]:
    return [part.lower() for part in Path(path).parts]


def direct_raw_candidates(rel_path: str) -> set[str]:
    path = Path(rel_path)
    candidates = {rel_path.lower(), path.name.lower()}
    if rel_path.endswith(".py"):
        module_name = rel_path[:-3].replace("/", ".").replace("\\", ".").lower()
        if module_name.endswith(".__init__"):
            module_name = module_name[: -len(".__init__")]
        candidates.add(module_name)
    if path.stem.lower() != "__init__":
        candidates.add(path.stem.lower())
    return candidates


def direct_symbol_candidates(qualname: str, defined_name: str) -> set[str]:
    candidates = {qualname.lower(), qualname.split(".")[-1].lower()}
    if defined_name:
        candidates.add(defined_name.lower())
    return candidates


def stable_context_id(rel_path: str, start: int, end: int, label: str) -> str:
    raw = f"{rel_path}:{start}:{end}:{label}"
    digest = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:10]
    clean_label = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in label)
    return f"{rel_path}:{start}-{end}:{clean_label}:{digest}"
