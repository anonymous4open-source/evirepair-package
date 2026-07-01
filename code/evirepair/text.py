from __future__ import annotations

import math
import re
from collections import Counter
from pathlib import Path
from typing import Iterable


TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*|\d+")
CAMEL_RE = re.compile(r"(?<!^)(?=[A-Z])")
STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "but",
    "by",
    "can",
    "do",
    "does",
    "for",
    "from",
    "has",
    "have",
    "if",
    "in",
    "into",
    "is",
    "it",
    "its",
    "no",
    "not",
    "of",
    "on",
    "or",
    "our",
    "should",
    "that",
    "the",
    "this",
    "to",
    "was",
    "when",
    "with",
}


def split_identifier(token: str) -> list[str]:
    parts: list[str] = []
    for chunk in token.replace("-", "_").split("_"):
        if chunk.isupper():
            parts.append(chunk.lower())
        else:
            parts.extend(CAMEL_RE.sub(" ", chunk).split())
    return [p.lower() for p in parts if p]


def tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    for match in TOKEN_RE.finditer(text):
        raw = match.group(0)
        pieces = split_identifier(raw)
        tokens.extend(p for p in pieces if p and p not in STOPWORDS)
        lowered = raw.lower()
        if lowered not in STOPWORDS:
            tokens.append(lowered)
    return tokens


def approx_token_count(text: str) -> int:
    return max(1, len(TOKEN_RE.findall(text)))


def term_set(text: str) -> set[str]:
    return set(tokenize(text))


def cosine_counter(a: Counter[str], b: Counter[str]) -> float:
    if not a or not b:
        return 0.0
    dot = sum(count * b.get(term, 0) for term, count in a.items())
    norm_a = math.sqrt(sum(count * count for count in a.values()))
    norm_b = math.sqrt(sum(count * count for count in b.values()))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def jaccard(a: Iterable[str], b: Iterable[str]) -> float:
    left = set(a)
    right = set(b)
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


def path_terms(path: str | Path) -> set[str]:
    p = Path(path)
    terms: set[str] = set()
    for part in p.parts:
        terms.update(tokenize(part))
    return terms


def compact_text(text: str, max_lines: int = 120) -> str:
    lines = text.splitlines()
    if len(lines) <= max_lines:
        return text
    head = max_lines // 2
    tail = max_lines - head
    return "\n".join(lines[:head] + ["# ... truncated ..."] + lines[-tail:])
