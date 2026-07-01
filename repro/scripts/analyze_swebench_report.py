from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


INFRASTRUCTURE_CATEGORIES = {
    "clone_failure",
    "setup_repo_failure",
    "build_image_failure",
    "dependency_network_failure",
    "docker_runtime_failure",
    "resource_exhaustion",
    "infrastructure_timeout",
    "missing_log",
}
PATCH_QUALITY_CATEGORIES = {
    "empty_patch",
    "patch_apply_failed",
    "malformed_patch",
}
TRANSIENT_RERUN_CATEGORIES = INFRASTRUCTURE_CATEGORIES | {
    "evaluation_hang",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Classify SWE-bench report errors and emit rerun subsets.")
    parser.add_argument("--report", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--predictions", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--log-root", default="/workspace/evirepair_official/logs/run_evaluation")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    report_path = Path(args.report)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    report = json.loads(report_path.read_text(encoding="utf-8"))
    predictions = read_jsonl(Path(args.predictions))
    prediction_by_id = {row.get("instance_id") or row.get("task_id"): row for row in predictions}

    rows = []
    for task_id in sorted(report.get("resolved_ids", [])):
        rows.append(classified_row(task_id, "resolved", "resolved", ""))
    for task_id in sorted(report.get("unresolved_ids", [])):
        rows.append(classified_row(task_id, "unresolved", "unresolved", ""))
    for task_id in sorted(report.get("empty_patch_ids", [])):
        rows.append(classified_row(task_id, "empty_patch", "empty_patch", ""))
    for task_id in sorted(report.get("error_ids", [])):
        category, detail = classify_error(Path(args.log_root), args.run_id, task_id)
        rows.append(classified_row(task_id, "error", category, detail))

    write_jsonl(output_dir / "classified_instances.jsonl", rows)
    write_summary(output_dir / "summary.json", report, rows)

    infra_ids = {row["task_id"] for row in rows if row["category"] in TRANSIENT_RERUN_CATEGORIES}
    patch_ids = {row["task_id"] for row in rows if row["category"] in PATCH_QUALITY_CATEGORIES}
    write_jsonl(output_dir / "rerun_infrastructure_failures.jsonl", [prediction_by_id[i] for i in sorted(infra_ids) if i in prediction_by_id])
    write_jsonl(output_dir / "rerun_transient_failures.jsonl", [prediction_by_id[i] for i in sorted(infra_ids) if i in prediction_by_id])
    write_jsonl(output_dir / "patch_apply_failures.jsonl", [prediction_by_id[i] for i in sorted(patch_ids) if i in prediction_by_id])
    print(f"Wrote analysis to {output_dir}")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    with path.open("r", encoding="utf-8-sig") as fh:
        for line in fh:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def write_summary(path: Path, report: dict[str, Any], rows: list[dict[str, str]]) -> None:
    status_counts = Counter(row["status"] for row in rows)
    category_counts = Counter(row["category"] for row in rows)
    group_counts = Counter(category_group(row["category"]) for row in rows)
    repo_category_counts: dict[str, Counter[str]] = defaultdict(Counter)
    for row in rows:
        repo = row["task_id"].split("__", 1)[0]
        repo_category_counts[repo][row["category"]] += 1
    total = int(report.get("total_instances") or len(rows) or 0)
    completed = int(report.get("completed_instances") or 0)
    resolved = int(report.get("resolved_instances") or 0)
    payload = {
        "report": {
            key: report.get(key)
            for key in [
                "total_instances",
                "submitted_instances",
                "completed_instances",
                "resolved_instances",
                "unresolved_instances",
                "empty_patch_instances",
                "error_instances",
            ]
        },
        "status_counts": dict(status_counts),
        "category_counts": dict(category_counts),
        "category_group_counts": dict(group_counts),
        "rates": {
            "pass_at_1": round(resolved / total, 6) if total else None,
            "completed_resolve_rate": round(resolved / completed, 6) if completed else None,
            "error_rate": round(int(report.get("error_instances") or 0) / total, 6) if total else None,
            "infrastructure_error_rate": round(
                sum(category_counts[c] for c in INFRASTRUCTURE_CATEGORIES) / total,
                6,
            )
            if total
            else None,
            "patch_quality_error_rate": round(
                sum(category_counts[c] for c in PATCH_QUALITY_CATEGORIES) / total,
                6,
            )
            if total
            else None,
        },
        "repo_category_counts": {repo: dict(counts) for repo, counts in sorted(repo_category_counts.items())},
    }
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def category_group(category: str) -> str:
    if category in {"resolved", "unresolved"}:
        return category
    if category in INFRASTRUCTURE_CATEGORIES:
        return "infrastructure"
    if category in PATCH_QUALITY_CATEGORIES:
        return "patch_quality"
    if category in {"validation_timeout", "test_command_failure"}:
        return "validation_runtime"
    return "other"


def classified_row(task_id: str, status: str, category: str, detail: str) -> dict[str, str]:
    return {"task_id": task_id, "status": status, "category": category, "detail": detail}


def classify_error(log_root: Path, run_id: str, task_id: str) -> tuple[str, str]:
    logs = list((log_root / run_id).glob(f"*/{task_id}/run_instance.log"))
    if not logs:
        return "missing_log", ""
    text = logs[0].read_text(errors="ignore")
    lowered = text.lower()
    if "malformed patch" in lowered or "patch unexpectedly ends" in lowered or "corrupt patch" in lowered:
        return "malformed_patch", first_matching_line(text, ["malformed patch", "patch unexpectedly ends", "corrupt patch"])
    if "patch apply failed" in lowered or "patch failed" in lowered or "does not apply" in lowered:
        return "patch_apply_failed", first_matching_line(text, ["Patch Apply Failed", "malformed patch", "patch unexpectedly ends"])
    if any(token in lowered for token in ["no space left on device", "cannot allocate memory", "killed", "out of memory", "oom"]):
        return "resource_exhaustion", first_matching_line(text, ["No space left", "Cannot allocate memory", "Killed", "out of memory", "OOM"])
    if "git clone" in text and (
        "failed to connect to github.com" in lowered
        or "gnutls recv error" in lowered
        or "early eof" in lowered
        or "could not resolve host" in lowered
        or "could not parse object" in lowered
        or "cat-file" in lowered
    ):
        return "clone_failure", first_matching_line(text, ["git clone", "Failed to connect", "GnuTLS", "early EOF", "Could not parse object", "cat-file"])
    if "submodule" in lowered and any(token in lowered for token in ["failed to clone", "failed to connect", "gnutls", "timed out"]):
        return "dependency_network_failure", first_matching_line(text, ["submodule", "Failed to clone", "Failed to connect", "GnuTLS", "timed out"])
    if "error building image" in lowered or "buildimageerror" in lowered:
        if "setup_repo.sh" in text:
            return "setup_repo_failure", first_matching_line(text, ["setup_repo.sh", "Error building image", "BuildImageError"])
        return "build_image_failure", first_matching_line(text, ["Error building image", "BuildImageError"])
    if "docker.errors" in lowered or "dockerexception" in lowered or "container" in lowered and "not found" in lowered:
        return "docker_runtime_failure", first_matching_line(text, ["docker.errors", "DockerException", "container", "not found"])
    if "evaluation timed out" in lowered or "run_instance timed out" in lowered:
        return "evaluation_hang", first_matching_line(text, ["Evaluation timed out", "run_instance timed out"])
    if "timed out" in lowered or "timeout" in lowered:
        return "infrastructure_timeout", first_matching_line(text, ["Timed out", "timeout"])
    if "test command" in lowered and ("failed" in lowered or "error" in lowered):
        return "test_command_failure", first_matching_line(text, ["test command", "failed", "error"])
    if "traceback (most recent call last)" in lowered:
        return "other_error", first_traceback_summary(text)
    return "other_error", first_nonempty_tail(text)


def first_matching_line(text: str, needles: list[str]) -> str:
    lowered_needles = [needle.lower() for needle in needles]
    for line in text.splitlines():
        lowered = line.lower()
        if any(needle in lowered for needle in lowered_needles):
            return line.strip()[:300]
    return first_nonempty_tail(text)


def first_nonempty_tail(text: str) -> str:
    for line in reversed(text.splitlines()):
        if line.strip():
            return line.strip()[:300]
    return ""


def first_traceback_summary(text: str) -> str:
    lines = text.splitlines()
    traceback_start = 0
    for index, line in enumerate(lines):
        if "Traceback (most recent call last)" in line:
            traceback_start = index
    snippet = [line.strip() for line in lines[traceback_start : traceback_start + 12] if line.strip()]
    if snippet:
        return " | ".join(snippet)[:300]
    return first_nonempty_tail(text)


if __name__ == "__main__":
    main()
