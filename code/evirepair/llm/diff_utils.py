from __future__ import annotations

import re


HUNK_HEADER = re.compile(r"^@@ -(?P<old_start>\d+)(?:,\d+)? \+(?P<new_start>\d+)(?:,\d+)? @@(?P<tail>.*)$")
DIFF_METADATA_PREFIXES = (
    "diff --git ",
    "index ",
    "--- ",
    "+++ ",
    "new file mode ",
    "deleted file mode ",
    "old mode ",
    "new mode ",
    "similarity index ",
    "dissimilarity index ",
    "rename from ",
    "rename to ",
    "copy from ",
    "copy to ",
    "Binary files ",
    "GIT binary patch",
    "literal ",
    "delta ",
)


def strip_markdown_fence(text: str) -> str:
    stripped = text.strip()
    if not stripped.startswith("```"):
        return stripped
    lines = stripped.splitlines()
    if lines and lines[0].startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].startswith("```"):
        lines = lines[:-1]
    return "\n".join(lines).strip()


def extract_unified_diff(text: str) -> str:
    stripped = strip_markdown_fence(text)
    for marker in ("diff --git ", "--- "):
        position = stripped.find(marker)
        if position >= 0:
            return repair_unified_diff_headers(trim_unified_diff(stripped[position:]))
    return ""


def is_parseable_unified_diff(text: str) -> bool:
    diff = extract_unified_diff(text)
    return bool(diff) and not validate_unified_diff(diff)


def validate_unified_diff(diff: str) -> list[str]:
    """Return structural problems that make a unified diff unsafe to evaluate."""
    if not diff or not diff.strip():
        return ["empty_diff"]

    problems: list[str] = []
    lines = diff.splitlines()
    seen_file_header = False
    seen_hunk = False
    in_hunk = False
    current_file_has_old = False
    current_file_has_new = False

    for line_number, line in enumerate(lines, start=1):
        if line.startswith("diff --git "):
            in_hunk = False
            current_file_has_old = False
            current_file_has_new = False
            continue
        if in_hunk and not line.startswith("@@"):
            if line == "":
                problems.append(f"blank_hunk_line_without_context_marker:{line_number}")
                continue
            if line[0] in {" ", "+", "-", "\\"}:
                continue
            problems.append(f"malformed_hunk_line:{line_number}")
            continue
        if line.startswith("--- "):
            seen_file_header = True
            current_file_has_old = True
            in_hunk = False
            continue
        if line.startswith("+++ "):
            seen_file_header = True
            current_file_has_new = True
            in_hunk = False
            continue
        if line.startswith("@@"):
            if not HUNK_HEADER.match(line):
                problems.append(f"malformed_hunk_header:{line_number}")
            if not (current_file_has_old and current_file_has_new):
                problems.append(f"hunk_before_file_header:{line_number}")
            seen_hunk = True
            in_hunk = True
            continue
        if line.startswith(DIFF_METADATA_PREFIXES):
            in_hunk = False
            continue
        if line.strip():
            problems.append(f"trailing_or_unexpected_text:{line_number}")

    if not seen_file_header:
        problems.append("missing_file_header")
    if not seen_hunk:
        problems.append("missing_hunk")
    return sorted(set(problems))


def repair_unified_diff_headers(diff: str) -> str:
    lines = diff.splitlines()
    output: list[str] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        match = HUNK_HEADER.match(line)
        if not match:
            output.append(line)
            index += 1
            continue

        body: list[str] = []
        index += 1
        while index < len(lines):
            candidate = lines[index]
            if HUNK_HEADER.match(candidate) or candidate.startswith("diff --git "):
                break
            body.append(candidate)
            index += 1

        body = normalize_hunk_body_lines(body)
        old_count, new_count = count_hunk_lines(body)
        output.append(
            f"@@ -{match.group('old_start')},{old_count} "
            f"+{match.group('new_start')},{new_count} @@{match.group('tail')}"
        )
        output.extend(body)
    return ensure_trailing_newline("\n".join(output).rstrip())


def trim_unified_diff(diff: str) -> str:
    lines = diff.strip().splitlines()
    output: list[str] = []
    seen_hunk = False
    in_hunk = False
    for line in lines:
        if line.startswith("```"):
            break
        if line.startswith("diff --git "):
            output.append(line)
            in_hunk = False
            continue
        if HUNK_HEADER.match(line):
            output.append(line)
            seen_hunk = True
            in_hunk = True
            continue
        if line.startswith(DIFF_METADATA_PREFIXES):
            output.append(line)
            continue
        if in_hunk and (line == "" or line[0] in {" ", "+", "-", "\\"}):
            output.append(line)
            continue
        if seen_hunk:
            break
    return "\n".join(output)


def ensure_trailing_newline(diff: str) -> str:
    if not diff:
        return ""
    return diff if diff.endswith("\n") else diff + "\n"


def count_hunk_lines(lines: list[str]) -> tuple[int, int]:
    old_count = 0
    new_count = 0
    for line in lines:
        if not line or line.startswith("\\"):
            continue
        marker = line[0]
        if marker == " ":
            old_count += 1
            new_count += 1
        elif marker == "-":
            old_count += 1
        elif marker == "+":
            new_count += 1
    return old_count, new_count


def normalize_hunk_body_lines(lines: list[str]) -> list[str]:
    return [" " if line == "" else line for line in lines]
