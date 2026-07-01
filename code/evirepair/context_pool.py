from __future__ import annotations

import ast
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from .repo_indexer import RepoIndex, build_repo_index
from .schema import ContextUnit, Task
from .text import approx_token_count, cosine_counter, path_terms, term_set, tokenize


GENERIC_SYMBOL_TERMS = {
    "__init__",
    "base",
    "build",
    "call",
    "change",
    "changes",
    "check",
    "clear",
    "current",
    "currently",
    "docs",
    "done",
    "error",
    "func",
    "get",
    "init",
    "line",
    "list",
    "main",
    "make",
    "name",
    "node",
    "over",
    "project",
    "read",
    "render",
    "run",
    "set",
    "setup",
    "single",
    "test",
    "value",
    "write",
}

GENERIC_PATH_TERMS = {
    "astropy",
    "code",
    "core",
    "build",
    "change",
    "changes",
    "doc",
    "docs",
    "en",
    "ext",
    "file",
    "files",
    "django",
    "__init__",
    "init",
    "lib",
    "matplotlib",
    "module",
    "modules",
    "project",
    "py",
    "pylint",
    "pytest",
    "python",
    "requests",
    "sphinx",
    "src",
    "single",
    "sympy",
    "test",
    "testing",
    "tests",
    "util",
    "utils",
    "xarray",
}

SHORT_DOMAIN_TERMS = {"ast", "cfg", "ini", "rst", "xml", "yaml", "yml"}


def build_context_pool(task: Task) -> tuple[list[ContextUnit], RepoIndex]:
    index = build_repo_index(task)
    issue = issue_context(task)
    contexts = [issue] + index.contexts
    failing_tests = parse_string_list(metadata_value(task.metadata, "FAIL_TO_PASS"))
    annotate_issue_signals(
        task.issue,
        contexts,
        auxiliary_signal=build_auxiliary_signal_text(task),
        failing_tests=failing_tests,
    )
    return contexts, index


def build_retrieval_query(task: Task) -> str:
    return task.issue


def build_auxiliary_signal_text(task: Task) -> str:
    signals = [task.issue]
    fail_to_pass = metadata_value(task.metadata, "FAIL_TO_PASS")
    failing_tests = parse_string_list(fail_to_pass)
    if failing_tests:
        signals.append("Failing tests:")
        signals.extend(failing_tests[:30])
    return "\n".join(item for item in signals if item)


def issue_context(task: Task) -> ContextUnit:
    compact_issue = compact_issue_text(task.issue)
    return ContextUnit(
        task_id=task.task_id,
        context_id="issue::facts",
        type="issue",
        source_file="<issue>",
        start_line=1,
        end_line=1,
        text=compact_issue,
        token_count=approx_token_count(compact_issue),
        evidence_role="symptom",
        metadata={"symbols": sorted(term_set(task.issue))},
    )


def compact_issue_text(issue: str, max_chars: int = 3500) -> str:
    text = re.sub(r"<!--.*?-->", "", issue, flags=re.DOTALL).strip()
    if len(text) <= max_chars:
        return text
    lower = text.lower()
    environment_markers = [
        "\n### matplotlib version",
        "\n**matplotlib version**",
        "\n### operating system",
        "\n### installation",
        "\n# name                    version",
        "\n_libgcc_mutex",
    ]
    cut_points = [
        lower.find(marker)
        for marker in environment_markers
        if lower.find(marker) >= max(1200, max_chars // 3)
    ]
    if cut_points:
        text = text[: min(cut_points)].rstrip()
    if len(text) > max_chars:
        text = text[:max_chars].rstrip()
    return f"{text}\n[issue truncated for evidence selection]"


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


def annotate_issue_signals(
    issue: str,
    contexts: list[ContextUnit],
    auxiliary_signal: str = "",
    failing_tests: list[str] | None = None,
) -> None:
    signal_lower = "\n".join(item for item in [issue, auxiliary_signal] if item).lower()
    issue_terms = term_set(issue)
    signal_terms = term_set("\n".join(item for item in [issue, auxiliary_signal] if item))
    issue_counter = Counter(tokenize(issue))
    stack_frames = extract_stack_frames(issue)
    exception_signals = extract_exception_signals(issue)
    code_identifier_signals = extract_code_identifier_signals(issue)
    failing_test_signals = extract_failing_test_signals(failing_tests or [])
    for context in contexts:
        context_terms = cached_symbol_set(context)
        source_terms = cached_path_terms(context)
        name_terms = cached_symbol_terms(context)
        overlap = issue_terms & (context_terms | source_terms | name_terms)
        lexical = cosine_counter(issue_counter, cached_counter(context))
        mention = direct_mention_signals(signal_lower, context)
        path_signal_terms = path_signal_hits(signal_terms, context)
        symbol_signal_terms = symbol_signal_hits(signal_terms, context)
        stack_hits = [
            frame
            for frame in stack_frames
            if frame_matches_context(frame, context)
        ]
        test_path_hits = failing_test_path_hits(failing_test_signals, context)
        test_target_hits = failing_test_target_hits(failing_test_signals, context)
        test_symbol_hits = failing_test_symbol_hits(failing_test_signals, context)
        exception_hits = exception_signal_hits(exception_signals, context)
        code_identifier_hits = code_identifier_signal_hits(code_identifier_signals, context)
        direct_mention = (
            mention["symbol"]
            or mention["file"]
            or bool(path_signal_terms)
            or bool(stack_hits)
            or bool(test_path_hits)
            or bool(test_target_hits)
            or bool(test_symbol_hits)
            or bool(exception_hits["targets"])
            or bool(exception_hits["attributes"])
            or bool(code_identifier_hits)
        )
        context.similarity_score = lexical
        context.metadata["issue_overlap_terms"] = sorted(overlap)
        context.metadata["issue_overlap_count"] = len(overlap)
        context.metadata["source_path_overlap"] = sorted(issue_terms & source_terms)
        context.metadata["symbol_overlap"] = sorted(issue_terms & name_terms)
        context.metadata["path_signal_terms"] = sorted(path_signal_terms)
        context.metadata["path_signal_count"] = len(path_signal_terms)
        context.metadata["symbol_signal_terms"] = sorted(symbol_signal_terms)
        context.metadata["symbol_signal_count"] = len(symbol_signal_terms)
        context.metadata["auxiliary_signal_terms"] = sorted(signal_terms - issue_terms)
        context.metadata["direct_symbol_mention"] = mention["symbol"]
        context.metadata["direct_file_mention"] = mention["file"]
        context.metadata["direct_path_mention"] = bool(path_signal_terms)
        context.metadata["generic_symbol_mention"] = mention["generic_symbol"]
        context.metadata["direct_mention"] = direct_mention
        context.metadata["mentioned_in_issue"] = direct_mention
        context.metadata["stack_frame_hit"] = bool(stack_hits)
        context.metadata["stack_frame_lines"] = [frame["line"] for frame in stack_hits]
        context.metadata["stack_depth_min"] = min([frame["depth"] for frame in stack_hits], default=None)
        context.metadata["stack_depth_max"] = max([frame["depth"] for frame in stack_hits], default=None)
        context.metadata["failing_test_path_terms"] = sorted(test_path_hits)
        context.metadata["failing_test_path_count"] = len(test_path_hits)
        context.metadata["failing_test_target_terms"] = sorted(test_target_hits)
        context.metadata["failing_test_target_count"] = len(test_target_hits)
        context.metadata["failing_test_symbol_terms"] = sorted(test_symbol_hits)
        context.metadata["failing_test_symbol_count"] = len(test_symbol_hits)
        context.metadata["failing_test_hit"] = bool(test_path_hits or test_target_hits or test_symbol_hits)
        context.metadata["exception_target_terms"] = sorted(exception_hits["targets"])
        context.metadata["exception_target_count"] = len(exception_hits["targets"])
        context.metadata["exception_attribute_terms"] = sorted(exception_hits["attributes"])
        context.metadata["exception_attribute_count"] = len(exception_hits["attributes"])
        context.metadata["exception_keyword_terms"] = sorted(exception_hits["keywords"])
        context.metadata["exception_keyword_count"] = len(exception_hits["keywords"])
        context.metadata["exception_target_hit"] = bool(
            exception_hits["targets"] or exception_hits["attributes"]
        )
        context.metadata["code_identifier_terms"] = sorted(code_identifier_hits)
        context.metadata["code_identifier_count"] = len(code_identifier_hits)


STACK_RE = re.compile(r'File "([^"]+)", line (\d+)')
UNEXPECTED_KEYWORD_RE = re.compile(
    r"(?P<target>[A-Za-z_][\w]*(?:\.[A-Za-z_][\w]*)*)\(\)\s+got an unexpected keyword argument ['\"](?P<keyword>[A-Za-z_][\w]*)['\"]",
    re.IGNORECASE,
)
ATTRIBUTE_ERROR_RE = re.compile(
    r"has no attribute ['\"](?P<attribute>[A-Za-z_][\w]*)['\"]",
    re.IGNORECASE,
)
IMPORT_NAME_RE = re.compile(
    r"cannot import name ['\"](?P<name>[A-Za-z_][\w]*)['\"]",
    re.IGNORECASE,
)
INLINE_CODE_SPAN_RE = re.compile(r"(?<!`)`([^`\n]+)`(?!`)")
CODE_IDENTIFIER_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
DOTTED_IDENTIFIER_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+")
CALL_IDENTIFIER_RE = re.compile(r"(?<![A-Za-z0-9_])([A-Za-z_][A-Za-z0-9_]*)\s*\(")
UNDERSCORE_IDENTIFIER_RE = re.compile(r"(?<![A-Za-z0-9_])([A-Za-z_][A-Za-z0-9_]*_[A-Za-z0-9_]*)")
GENERIC_CODE_IDENTIFIERS = {
    "args",
    "array",
    "artist",
    "backend",
    "call",
    "canvas",
    "class",
    "data",
    "draw",
    "fig",
    "figure",
    "file",
    "from",
    "func",
    "import",
    "kwargs",
    "method",
    "module",
    "plot",
    "print",
    "return",
    "self",
    "show",
    "this",
    "value",
    "values",
    "with",
}


def extract_stack_frames(issue: str) -> list[dict]:
    frames: list[dict] = []
    for depth, match in enumerate(STACK_RE.finditer(issue)):
        frames.append(
            {
                "path": match.group(1).replace("\\", "/").lower(),
                "line": int(match.group(2)),
                "depth": depth,
            }
        )
    return frames


def extract_exception_signals(issue: str) -> dict[str, set[str]]:
    targets: set[str] = set()
    attributes: set[str] = set()
    keywords: set[str] = set()
    for match in UNEXPECTED_KEYWORD_RE.finditer(issue):
        targets.add(match.group("target").lower())
        keywords.add(match.group("keyword").lower())
    for match in ATTRIBUTE_ERROR_RE.finditer(issue):
        attributes.add(match.group("attribute").lower())
    for match in IMPORT_NAME_RE.finditer(issue):
        attributes.add(match.group("name").lower())
    return {
        "targets": targets,
        "attributes": attributes,
        "keywords": keywords,
    }


def extract_code_identifier_signals(issue: str) -> dict[str, set[str]]:
    raw_identifiers: set[str] = set()
    terms: set[str] = set()

    def add_identifier(value: str, *, precise: bool = False) -> None:
        clean = value.strip().strip("'\"`").lower()
        if not clean:
            return
        if ".py" in clean or clean.startswith(("self.", "fig.", "ax.", "plt.")):
            return
        compact = normalize_identifier(clean)
        if clean in GENERIC_CODE_IDENTIFIERS or compact in GENERIC_CODE_IDENTIFIERS:
            return
        pieces = [piece.lower() for piece in re.split(r"[^A-Za-z0-9_]+", clean) if piece]
        is_precise = precise or clean.startswith("__") or clean.endswith("__") or "_" in clean
        if "." not in clean and not is_precise and len(compact) < 8:
            return
        if is_precise or "." in clean or len(compact) >= 8:
            raw_identifiers.add(clean)
        if compact and (len(compact) >= 4 or clean.startswith("__")):
            raw_identifiers.add(compact)
        if "." in clean:
            for piece in pieces:
                if piece in GENERIC_CODE_IDENTIFIERS:
                    continue
                for term in term_set(piece):
                    if high_signal_term(term, GENERIC_SYMBOL_TERMS | GENERIC_PATH_TERMS):
                        terms.add(term)

    issue_without_blocks = issue
    for span in INLINE_CODE_SPAN_RE.findall(issue_without_blocks):
        for dotted in DOTTED_IDENTIFIER_RE.findall(span):
            add_identifier(dotted, precise=True)
            for part in dotted.split("."):
                add_identifier(part)
        for ident in CODE_IDENTIFIER_RE.findall(span):
            add_identifier(ident, precise=True)
    for identifier in UNDERSCORE_IDENTIFIER_RE.findall(issue_without_blocks):
        add_identifier(identifier, precise=True)
    for call in CALL_IDENTIFIER_RE.findall(issue_without_blocks):
        if "_" in call or call.startswith("__"):
            add_identifier(call, precise=True)

    return {"raw": raw_identifiers, "terms": terms}


def extract_failing_test_signals(failing_tests: list[str]) -> list[dict[str, set[str] | str]]:
    signals: list[dict[str, set[str] | str]] = []
    for item in failing_tests:
        text = str(item).strip()
        if not text:
            continue
        path_part, _, selector = text.partition("::")
        path = path_part.replace("\\", "/").lower()
        stem = Path(path).stem
        selector = selector.split("[", 1)[0]
        symbols = {
            part.lower()
            for part in re.split(r"::|\\.|\\s+", selector)
            if part and part.strip()
        }
        target_terms = set(path_terms(stem))
        if stem.startswith("test_"):
            target_terms.update(path_terms(stem[len("test_") :]))
        if stem.endswith("_test"):
            target_terms.update(path_terms(stem[: -len("_test")]))
        target_terms = {term for term in target_terms if high_signal_path_term(term)}
        signals.append(
            {
                "raw": text,
                "path": path,
                "path_terms": path_terms(path),
                "target_terms": target_terms,
                "symbols": {symbol for symbol in symbols if high_signal_term(symbol, GENERIC_SYMBOL_TERMS)},
            }
        )
    return signals


def failing_test_path_hits(signals: list[dict[str, set[str] | str]], context: ContextUnit) -> set[str]:
    source = context.source_file.replace("\\", "/").lower()
    if source in {"<issue>", ""}:
        return set()
    hits: set[str] = set()
    source_terms = cached_path_terms(context)
    for signal in signals:
        path = str(signal["path"])
        if source.endswith(path) or path.endswith(source):
            hits.add(path)
        path_signal_terms = signal.get("path_terms", set())
        if isinstance(path_signal_terms, set):
            hits.update(source_terms & {term for term in path_signal_terms if high_signal_path_term(term)})
    return hits


def failing_test_target_hits(signals: list[dict[str, set[str] | str]], context: ContextUnit) -> set[str]:
    source = context.source_file.replace("\\", "/").lower()
    if source in {"<issue>", ""}:
        return set()
    source_terms = path_terms(Path(source).stem)
    hits: set[str] = set()
    for signal in signals:
        target_terms = signal.get("target_terms", set())
        if isinstance(target_terms, set):
            hits.update(source_terms & target_terms)
    return hits


def failing_test_symbol_hits(signals: list[dict[str, set[str] | str]], context: ContextUnit) -> set[str]:
    candidates = cached_set(context, "_direct_symbol_candidates", set())
    if not candidates:
        candidates = fallback_direct_symbol_candidates(context)
    normalized_candidates = {normalize_identifier(candidate) for candidate in candidates}
    hits: set[str] = set()
    for signal in signals:
        symbols = signal.get("symbols", set())
        if not isinstance(symbols, set):
            continue
        for symbol in symbols:
            normalized = normalize_identifier(symbol)
            if normalized and normalized in normalized_candidates:
                hits.add(symbol)
    return hits


def exception_signal_hits(exception_signals: dict[str, set[str]], context: ContextUnit) -> dict[str, set[str]]:
    raw_candidates = cached_set(context, "_direct_symbol_candidates", set())
    if not raw_candidates:
        raw_candidates = fallback_direct_symbol_candidates(context)
    normalized_candidates = {normalize_identifier(candidate) for candidate in raw_candidates}
    qualname = str(context.metadata.get("qualname") or context.symbol or "").lower()
    defined = str(context.metadata.get("defined_name") or "").lower()

    target_hits: set[str] = set()
    for target in exception_signals.get("targets", set()):
        normalized = normalize_identifier(target)
        if normalized and (
            normalized in normalized_candidates
            or normalize_identifier(qualname).endswith(normalized)
        ):
            target_hits.add(target)

    attribute_hits: set[str] = set()
    for attribute in exception_signals.get("attributes", set()):
        normalized = normalize_identifier(attribute)
        if normalized and (
            normalized == normalize_identifier(defined)
            or normalized in normalized_candidates
        ):
            attribute_hits.add(attribute)

    keyword_hits = {
        keyword
        for keyword in exception_signals.get("keywords", set())
        if keyword in context.text.lower()
    }
    return {
        "targets": target_hits,
        "attributes": attribute_hits,
        "keywords": keyword_hits,
    }


def code_identifier_signal_hits(
    signals: dict[str, set[str]],
    context: ContextUnit,
) -> set[str]:
    if context.source_file in {"<issue>", ""}:
        return set()
    raw_candidates = cached_set(context, "_direct_raw_candidates", set())
    symbol_candidates = cached_set(context, "_direct_symbol_candidates", set())
    normalized_candidates = {
        normalize_identifier(candidate)
        for candidate in raw_candidates | symbol_candidates
        if candidate
    }
    context_terms = cached_symbol_set(context) | cached_path_terms(context) | cached_symbol_terms(context)
    text_lower = context.text.lower()
    hits: set[str] = set()

    for raw in signals.get("raw", set()):
        normalized = normalize_identifier(raw)
        if not normalized:
            continue
        if normalized in normalized_candidates:
            hits.add(raw)
            continue
        if ("_" in raw or raw.startswith("__") or "." in raw) and contains_identifier(text_lower, raw):
            hits.add(raw)
            continue
        if raw.startswith("__") and raw in text_lower:
            hits.add(raw)

    term_hits = {term for term in signals.get("terms", set()) if term in context_terms}
    if len(term_hits) >= 2:
        hits.update(term_hits)

    return hits


def frame_matches_context(frame: dict, context: ContextUnit) -> bool:
    source = context.source_file.replace("\\", "/").lower()
    if source in {"<issue>", ""}:
        return False
    source_variants = {source}
    for prefix in ("lib/", "src/"):
        if source.startswith(prefix):
            source_variants.add(source[len(prefix) :])
    if not any(str(frame["path"]).endswith(variant) for variant in source_variants):
        return False
    return context.start_line <= int(frame["line"]) <= context.end_line


def direct_mention_signals(issue_lower: str, context: ContextUnit) -> dict[str, bool]:
    raw_candidates = cached_set(context, "_direct_raw_candidates", set())
    symbol_candidates = cached_set(context, "_direct_symbol_candidates", set())
    if not raw_candidates and context.source_file not in {"<issue>", ""}:
        raw_candidates = fallback_direct_raw_candidates(context.source_file)
    if not symbol_candidates:
        symbol_candidates = fallback_direct_symbol_candidates(context)
    non_generic_symbols = {
        item
        for item in symbol_candidates
        if item not in GENERIC_SYMBOL_TERMS and item.strip("_") not in GENERIC_SYMBOL_TERMS
    }
    generic_symbols = symbol_candidates - non_generic_symbols
    return {
        "file": any(
            len(item) >= 4 and item in issue_lower and contains_identifier(issue_lower, item)
            for item in raw_candidates
        ),
        "symbol": any(
            len(item) >= 4 and item in issue_lower and contains_identifier(issue_lower, item)
            for item in non_generic_symbols
        ),
        "generic_symbol": any(
            len(item) >= 4 and item in issue_lower and contains_identifier(issue_lower, item)
            for item in generic_symbols
        ),
    }


def contains_identifier(text: str, needle: str) -> bool:
    escaped = re.escape(needle.lower())
    pattern = rf"(?<![A-Za-z0-9_]){escaped}(?![A-Za-z0-9_])"
    return re.search(pattern, text) is not None


def path_signal_hits(issue_terms: set[str], context: ContextUnit) -> set[str]:
    source_file = context.source_file
    if source_file in {"<issue>", ""}:
        return set()
    terms = {term for term in cached_path_terms(context) if high_signal_path_term(term)}
    hits = issue_terms & terms
    raw_parts = context.metadata.get("_raw_path_parts")
    if not isinstance(raw_parts, list):
        raw_parts = [part.lower() for part in Path(source_file).parts]
    hits.update(fuzzy_identifier_hits(issue_terms, raw_parts, GENERIC_PATH_TERMS))
    return hits


def symbol_signal_hits(issue_terms: set[str], context: ContextUnit) -> set[str]:
    candidates = list(cached_set(context, "_direct_symbol_candidates", set()))
    if not candidates:
        candidates = list(fallback_direct_symbol_candidates(context))
    return fuzzy_identifier_hits(issue_terms, candidates, GENERIC_SYMBOL_TERMS)


def cached_set(context: ContextUnit, key: str, fallback: set[str]) -> set[str]:
    value = context.metadata.get(key)
    if isinstance(value, set):
        return value
    if isinstance(value, list):
        return set(value)
    return fallback


def cached_symbol_set(context: ContextUnit) -> set[str]:
    value = context.metadata.get("_symbol_set")
    if isinstance(value, set):
        return value
    if isinstance(value, list):
        return set(value)
    return set(context.metadata.get("symbols", []))


def cached_path_terms(context: ContextUnit) -> set[str]:
    value = context.metadata.get("_path_terms")
    if isinstance(value, set):
        return value
    if isinstance(value, list):
        return set(value)
    return path_terms(context.source_file)


def cached_symbol_terms(context: ContextUnit) -> set[str]:
    value = context.metadata.get("_symbol_terms")
    if isinstance(value, set):
        return value
    if isinstance(value, list):
        return set(value)
    if context.symbol:
        return term_set(context.symbol)
    return set()


def cached_counter(context: ContextUnit) -> Counter[str]:
    value = context.metadata.get("_token_counter")
    if isinstance(value, Counter):
        return value
    return Counter(context.metadata.get("_tokens") or tokenize(context.text))


def fallback_direct_raw_candidates(source_file: str) -> set[str]:
    candidates: set[str] = set()
    path = Path(source_file)
    candidates.add(source_file.lower())
    if source_file.endswith(".py"):
        module_name = source_file[:-3].replace("/", ".").replace("\\", ".").lower()
        if module_name.endswith(".__init__"):
            module_name = module_name[: -len(".__init__")]
        candidates.add(module_name)
    candidates.add(path.name.lower())
    if path.stem.lower() != "__init__":
        candidates.add(path.stem.lower())
    return candidates


def fallback_direct_symbol_candidates(context: ContextUnit) -> set[str]:
    candidates: set[str] = set()
    if context.symbol:
        candidates.add(context.symbol.lower())
        candidates.add(context.symbol.split(".")[-1].lower())
    defined_name = context.metadata.get("defined_name")
    if defined_name:
        candidates.add(str(defined_name).lower())
    return candidates


def fuzzy_identifier_hits(
    issue_terms: set[str],
    raw_values: list[str],
    generic_terms: set[str],
) -> set[str]:
    hits: set[str] = set()
    for raw in raw_values:
        compact = normalize_identifier(raw)
        if not compact:
            continue
        raw_terms = {term for term in term_set(raw) if high_signal_term(term, generic_terms)}
        hits.update(issue_terms & raw_terms)
        for term in issue_terms:
            if not high_signal_term(term, generic_terms):
                continue
            if term in compact:
                hits.add(term)
    return hits


def normalize_identifier(value: str) -> str:
    return "".join(ch for ch in value.lower() if ch.isalnum())


def high_signal_path_term(term: str) -> bool:
    return high_signal_term(term, GENERIC_PATH_TERMS)


def high_signal_term(term: str, generic_terms: set[str]) -> bool:
    clean = term.lower().strip("_")
    if not clean or clean in generic_terms:
        return False
    return len(clean) >= 4 or clean in SHORT_DOMAIN_TERMS
