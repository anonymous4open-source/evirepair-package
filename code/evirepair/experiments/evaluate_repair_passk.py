from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..io import write_csv, write_json, write_jsonl
from ..llm.diff_utils import (
    ensure_trailing_newline,
    extract_unified_diff,
    repair_unified_diff_headers,
    trim_unified_diff,
    validate_unified_diff,
)
from ..task_loader import load_tasks


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Evaluate sampled repair outputs with parse/apply/validation pass@k metrics."
    )
    parser.add_argument("--samples", nargs="+", required=True, help="One or more sampled-output JSONL files.")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--tasks", default="", help="Task JSONL. Required for --check-apply.")
    parser.add_argument("--k-values", nargs="+", type=int, default=[1, 5])
    parser.add_argument("--check-apply", action="store_true", help="Run git apply --check for each patch.")
    parser.add_argument(
        "--validation-results",
        nargs="*",
        default=[],
        help="Optional SWE-bench report JSON/JSONL files to merge by task id.",
    )
    parser.add_argument(
        "--emit-swebench-predictions",
        action="store_true",
        help="Emit one SWE-bench predictions JSONL per group and sample index.",
    )
    parser.add_argument(
        "--salvage-applicable-hunks",
        action="store_true",
        help=(
            "When --check-apply is enabled, drop no-op or non-applicable hunks "
            "from a generated patch before emitting predictions."
        ),
    )
    parser.add_argument(
        "--prediction-model-name",
        default="",
        help="Optional model_name_or_path override for emitted SWE-bench prediction files.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    task_by_id = {}
    if args.tasks:
        task_by_id = {task.task_id: task for task in load_tasks(args.tasks)}
    if args.check_apply and not task_by_id:
        raise ValueError("--tasks is required when --check-apply is enabled.")

    validation_by_task = load_validation_results(args.validation_results)
    rows = []
    for path in args.samples:
        rows.extend(read_jsonl(Path(path)))
    enriched = [
        normalize_sample(
            row,
            task_by_id,
            validation_by_task,
            args.check_apply,
            args.salvage_applicable_hunks,
        )
        for row in rows
    ]

    write_jsonl(output_dir / "samples.enriched.jsonl", enriched)
    summary = summarize_passk(enriched, sorted(set(args.k_values)))
    write_json(output_dir / "summary.json", summary)
    write_csv(output_dir / "summary.csv", summary)
    if args.emit_swebench_predictions:
        emit_swebench_predictions(
            enriched,
            output_dir / "swebench_predictions",
            args.prediction_model_name,
        )
    print(f"Wrote pass@k evaluation to {output_dir}")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8-sig") as fh:
        for line in fh:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def normalize_sample(
    row: dict[str, Any],
    task_by_id: dict[str, Any],
    validation_by_task: dict[tuple[str, int | None], bool],
    check_apply: bool,
    salvage_applicable_hunks: bool = False,
) -> dict[str, Any]:
    task_id = str(row.get("task_id") or row.get("instance_id") or "")
    generated = (
        row.get("generated_diff")
        or row.get("model_patch")
        or row.get("patch")
        or row.get("diff")
        or ""
    )
    normalized_diff = row.get("normalized_diff") or extract_unified_diff(str(generated))
    if normalized_diff:
        normalized_diff = repair_unified_diff_headers(trim_unified_diff(str(normalized_diff)))
    salvage_metadata: dict[str, Any] = {}
    if check_apply and salvage_applicable_hunks:
        normalized_diff, salvage_metadata = salvage_applicable_patch(
            task_by_id.get(task_id),
            normalized_diff,
        )
    diff_problems = validate_unified_diff(normalized_diff)
    parse_success = normalize_bool(row.get("parse_success"))
    if parse_success is None:
        parse_success = bool(normalized_diff) and not diff_problems

    sample_index = int(row.get("sample_index") or row.get("candidate_index") or 1)
    enriched = dict(row)
    enriched.update(
        {
            "task_id": task_id,
            "baseline": row.get("baseline", ""),
            "method": row.get("method") or row.get("baseline") or "unknown",
            "noise": row.get("noise") or "clean",
            "provider": row.get("provider") or "unknown",
            "model": row.get("model") or row.get("provider_model") or row.get("model_name_or_path") or "",
            "sample_index": sample_index,
            "normalized_diff": normalized_diff,
            "normalized_diff_problems": diff_problems,
            "parse_success": bool(parse_success),
            **salvage_metadata,
        }
    )

    validation_success = first_present_bool(
        row,
        ["validation_success", "resolved", "swebench_resolved", "test_success"],
    )
    if validation_success is None:
        validation_success = validation_by_task.get((task_id, sample_index))
    if validation_success is None:
        validation_success = validation_by_task.get((task_id, None))
    if validation_success is not None:
        enriched["validation_success"] = bool(validation_success)

    if check_apply:
        ok, detail = check_patch_applies(task_by_id.get(task_id), normalized_diff)
        enriched["patch_apply_success"] = ok
        if detail:
            enriched["patch_apply_detail"] = detail
            enriched["patch_apply_category"] = categorize_apply_failure(detail)
    return enriched


@dataclass
class DiffFile:
    headers: list[str] = field(default_factory=list)
    hunks: list[list[str]] = field(default_factory=list)


def salvage_applicable_patch(task: Any, normalized_diff: str) -> tuple[str, dict[str, Any]]:
    """Keep the largest prefix-greedy set of generated hunks that applies cleanly."""
    if not normalized_diff:
        return normalized_diff, {"patch_salvage_attempted": False}

    original_ok, original_detail = check_patch_applies(task, normalized_diff)
    metadata: dict[str, Any] = {
        "patch_salvage_attempted": not original_ok,
        "original_patch_apply_success": original_ok,
    }
    if original_detail:
        metadata["original_patch_apply_detail"] = original_detail
    if original_ok:
        return normalized_diff, metadata

    diff_files = split_diff_files(normalized_diff)
    if not diff_files:
        metadata.update(
            {
                "patch_salvage_applied": False,
                "patch_salvage_kept_hunks": 0,
                "patch_salvage_removed_hunks": 0,
                "patch_salvage_noop_hunks": 0,
            }
        )
        return normalized_diff, metadata

    kept: list[tuple[tuple[str, ...], list[str]]] = []
    removed_hunks = 0
    noop_hunks = 0
    for diff_file in diff_files:
        header_key = tuple(diff_file.headers)
        for hunk in diff_file.hunks:
            if is_noop_hunk(hunk):
                noop_hunks += 1
                removed_hunks += 1
                continue
            candidate = kept + [(header_key, hunk)]
            candidate_diff = render_hunk_selection(candidate)
            candidate_ok, _detail = check_patch_applies(task, candidate_diff)
            if candidate_ok:
                kept = candidate
            else:
                removed_hunks += 1

    salvaged_diff = render_hunk_selection(kept)
    salvaged_ok = bool(salvaged_diff) and check_patch_applies(task, salvaged_diff)[0]
    metadata.update(
        {
            "patch_salvage_applied": salvaged_ok,
            "patch_salvage_kept_hunks": len(kept),
            "patch_salvage_removed_hunks": removed_hunks,
            "patch_salvage_noop_hunks": noop_hunks,
        }
    )
    if salvaged_ok:
        return salvaged_diff, metadata
    return normalized_diff, metadata


def split_diff_files(diff: str) -> list[DiffFile]:
    files: list[DiffFile] = []
    current_file: DiffFile | None = None
    current_hunk: list[str] | None = None
    in_hunk = False

    def flush_hunk() -> None:
        nonlocal current_hunk, current_file, in_hunk
        if current_hunk is not None:
            if current_file is None:
                current_file = DiffFile()
            current_file.hunks.append(current_hunk)
            current_hunk = None
        in_hunk = False

    def flush_file() -> None:
        nonlocal current_file
        flush_hunk()
        if current_file is not None and (current_file.headers or current_file.hunks):
            files.append(current_file)
        current_file = None

    for line in diff.splitlines():
        if line.startswith("diff --git "):
            flush_file()
            current_file = DiffFile(headers=[line])
            in_hunk = False
            continue
        if HUNK_HEADER_LINE.match(line):
            flush_hunk()
            if current_file is None:
                current_file = DiffFile()
            current_hunk = [line]
            in_hunk = True
            continue
        if in_hunk:
            if current_hunk is None:
                current_hunk = []
            current_hunk.append(line)
            continue
        if current_file is not None and current_file.hunks and line.startswith("--- "):
            flush_file()
            current_file = DiffFile(headers=[line])
            continue
        if current_file is None and line.startswith(("--- ", "+++ ")):
            current_file = DiffFile()
        if current_file is not None:
            current_file.headers.append(line)

    flush_file()
    return files


HUNK_HEADER_LINE = re.compile(r"^@@ -\d+(?:,\d+)? \+\d+(?:,\d+)? @@.*$")


def is_noop_hunk(hunk: list[str]) -> bool:
    old_lines: list[str] = []
    new_lines: list[str] = []
    saw_change = False
    for line in normalize_hunk_lines(hunk[1:]):
        if not line or line.startswith("\\"):
            continue
        marker = line[0]
        payload = line[1:]
        if marker == " ":
            old_lines.append(payload)
            new_lines.append(payload)
        elif marker == "-":
            old_lines.append(payload)
            saw_change = True
        elif marker == "+":
            new_lines.append(payload)
            saw_change = True
    return not saw_change or old_lines == new_lines


def normalize_hunk_lines(lines: list[str]) -> list[str]:
    return [" " if line == "" else line for line in lines]


def render_hunk_selection(selection: list[tuple[tuple[str, ...], list[str]]]) -> str:
    grouped: dict[tuple[str, ...], list[list[str]]] = {}
    order: list[tuple[str, ...]] = []
    for header_key, hunk in selection:
        if header_key not in grouped:
            grouped[header_key] = []
            order.append(header_key)
        grouped[header_key].append(hunk)

    output: list[str] = []
    for header_key in order:
        output.extend(header_key)
        for hunk in grouped[header_key]:
            output.extend(hunk)
    if not output:
        return ""
    return repair_unified_diff_headers("\n".join(output))


def normalize_bool(value: Any) -> bool | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"true", "1", "yes", "y", "resolved", "pass", "passed"}:
            return True
        if lowered in {"false", "0", "no", "n", "unresolved", "fail", "failed"}:
            return False
    return None


def first_present_bool(row: dict[str, Any], keys: list[str]) -> bool | None:
    for key in keys:
        if key in row:
            value = normalize_bool(row.get(key))
            if value is not None:
                return value
    return None


def check_patch_applies(task: Any, normalized_diff: str) -> tuple[bool, str]:
    diff_problems = validate_unified_diff(normalized_diff)
    if diff_problems:
        return False, "invalid_diff:" + ",".join(diff_problems)
    if not normalized_diff:
        return False, "empty_diff"
    if task is None:
        return False, "missing_task"
    repo_path = Path(task.repo_path)
    if not repo_path.exists():
        return False, f"missing_repo:{repo_path}"
    try:
        result = subprocess.run(
            ["git", "apply", "--check", "--whitespace=nowarn", "-"],
            input=normalized_diff.rstrip("\n") + "\n",
            cwd=repo_path,
            text=True,
            encoding="utf-8",
            capture_output=True,
            timeout=60,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return False, "git_apply_timeout"
    detail = (result.stderr or result.stdout or "").strip().splitlines()
    return result.returncode == 0, detail[-1] if detail else ""


def categorize_apply_failure(detail: str) -> str:
    lowered = detail.lower()
    if lowered.startswith("invalid_diff:"):
        return "invalid_diff"
    if "missing_repo:" in lowered:
        return "missing_repo"
    if "timeout" in lowered:
        return "apply_timeout"
    if "malformed patch" in lowered or "corrupt patch" in lowered or "patch unexpectedly ends" in lowered:
        return "malformed_patch"
    if "does not exist in index" in lowered or "no such file" in lowered:
        return "missing_target_file"
    if "reversed" in lowered or "previously applied" in lowered:
        return "reversed_or_duplicate_patch"
    if "patch failed" in lowered or "does not apply" in lowered or "rejected" in lowered:
        return "context_mismatch"
    return "apply_failed"


def load_validation_results(specs: list[str | Path]) -> dict[tuple[str, int | None], bool]:
    merged: dict[tuple[str, int | None], bool] = {}
    for spec in specs:
        sample_index, path = parse_validation_spec(spec)
        if not path.exists():
            raise FileNotFoundError(path)
        if path.suffix.lower() == ".jsonl":
            for row in read_jsonl(path):
                task_id = str(row.get("task_id") or row.get("instance_id") or "")
                row_sample = row.get("sample_index") or row.get("candidate_index")
                resolved = first_present_bool(
                    row,
                    ["validation_success", "resolved", "swebench_resolved", "test_success"],
                )
                if task_id and resolved is not None:
                    merged[(task_id, int(row_sample) if row_sample else sample_index)] = resolved
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(payload, dict):
            for task_id in payload.get("resolved_ids", []):
                merged[(str(task_id), sample_index)] = True
            for task_id in payload.get("unresolved_ids", []):
                merged[(str(task_id), sample_index)] = False
            for task_id, value in payload.items():
                if isinstance(value, dict):
                    row_sample = value.get("sample_index") or value.get("candidate_index")
                    resolved = first_present_bool(
                        value,
                        ["validation_success", "resolved", "swebench_resolved", "test_success"],
                    )
                    if resolved is not None:
                        merged[(str(task_id), int(row_sample) if row_sample else sample_index)] = resolved
    return merged


def parse_validation_spec(spec: str | Path) -> tuple[int | None, Path]:
    text = str(spec)
    sample_index: int | None = None
    path_text = text
    if "=" in text:
        label, candidate_path = text.split("=", 1)
        parsed = parse_sample_index(label)
        if parsed is not None:
            sample_index = parsed
            path_text = candidate_path
    path = Path(path_text)
    if sample_index is None:
        sample_index = parse_sample_index(path.stem)
    return sample_index, path


def parse_sample_index(text: str) -> int | None:
    stripped = text.strip()
    if stripped.isdigit():
        return int(stripped)
    match = re.search(r"(?:sample|candidate)[_-]?0*([1-9]\d*)", stripped, flags=re.IGNORECASE)
    if match:
        return int(match.group(1))
    return None


def summarize_passk(rows: list[dict[str, Any]], k_values: list[int]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str, str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[group_key(row)].append(row)

    summary: list[dict[str, Any]] = []
    for key, group_rows in sorted(grouped.items()):
        provider, model, baseline, method, noise = key
        metrics = ["parse_success"]
        if any("patch_apply_success" in row for row in group_rows):
            metrics.append("patch_apply_success")
        if any("validation_success" in row for row in group_rows):
            metrics.append("validation_success")
        for metric in metrics:
            summary.append(
                summarize_group_metric(
                    provider,
                    model,
                    baseline,
                    method,
                    noise,
                    group_rows,
                    metric,
                    k_values,
                )
            )
    return summary


def group_key(row: dict[str, Any]) -> tuple[str, str, str, str, str]:
    return (
        str(row.get("provider") or "unknown"),
        str(row.get("model") or ""),
        str(row.get("baseline") or ""),
        str(row.get("method") or "unknown"),
        str(row.get("noise") or "clean"),
    )


def summarize_group_metric(
    provider: str,
    model: str,
    baseline: str,
    method: str,
    noise: str,
    rows: list[dict[str, Any]],
    metric: str,
    k_values: list[int],
) -> dict[str, Any]:
    by_task: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        if row.get("task_id"):
            by_task[str(row["task_id"])].append(row)
    for task_rows in by_task.values():
        task_rows.sort(key=lambda row: (int(row.get("sample_index") or 1), int(row.get("prompt_row_index") or 0)))

    summary: dict[str, Any] = {
        "provider": provider,
        "model": model,
        "baseline": baseline,
        "method": method,
        "noise": noise,
        "metric": metric,
        "tasks": len(by_task),
        "samples": len(rows),
        "avg_samples_per_task": round(len(rows) / len(by_task), 3) if by_task else 0.0,
    }
    for k in k_values:
        observed_values: list[float] = []
        estimated_values: list[float] = []
        for task_rows in by_task.values():
            if len(task_rows) >= k:
                first_k = task_rows[:k]
                observed_values.append(float(any(bool(row.get(metric)) for row in first_k)))
                successes = sum(1 for row in task_rows if bool(row.get(metric)))
                estimated_values.append(pass_at_k_estimate(len(task_rows), successes, k))
        summary[f"eligible_tasks@{k}"] = len(observed_values)
        summary[f"observed_pass@{k}"] = mean_or_none(observed_values)
        summary[f"estimated_pass@{k}"] = mean_or_none(estimated_values)
    return summary


def pass_at_k_estimate(n: int, c: int, k: int) -> float:
    if n < k:
        raise ValueError("n must be at least k")
    if c == 0:
        return 0.0
    if n - c < k:
        return 1.0
    return 1.0 - math.comb(n - c, k) / math.comb(n, k)


def mean_or_none(values: list[float]) -> float | None:
    if not values:
        return None
    return round(sum(values) / len(values), 6)


def emit_swebench_predictions(
    rows: list[dict[str, Any]],
    output_dir: Path,
    model_name_override: str,
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    grouped: dict[tuple[str, str, str, str, str, int], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        key = (*group_key(row), int(row.get("sample_index") or 1))
        grouped[key].append(row)

    for key, group_rows in sorted(grouped.items()):
        provider, model, baseline, method, noise, sample_index = key
        by_task: dict[str, dict[str, Any]] = {}
        for row in sorted(group_rows, key=lambda item: int(item.get("prompt_row_index") or 0)):
            task_id = str(row.get("task_id") or "")
            if task_id and task_id not in by_task:
                by_task[task_id] = row
        model_name = format_model_name_override(model_name_override, sample_index) or "/".join(
            part for part in [provider, model, baseline or method, noise, f"sample{sample_index:02d}"] if part
        )
        predictions = [
            {
                "instance_id": task_id,
                "model_name_or_path": model_name,
                "model_patch": ensure_trailing_newline(row.get("normalized_diff") or ""),
            }
            for task_id, row in sorted(by_task.items())
        ]
        filename = f"{safe_slug(model_name)}.jsonl"
        write_jsonl(output_dir / filename, predictions)


def safe_slug(value: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", value.strip())
    return slug.strip("._") or "predictions"


def format_model_name_override(value: str, sample_index: int) -> str:
    if not value:
        return ""
    if "{" not in value:
        return value
    return value.format(sample_index=sample_index, sample_index02=f"{sample_index:02d}")


if __name__ == "__main__":
    main()
