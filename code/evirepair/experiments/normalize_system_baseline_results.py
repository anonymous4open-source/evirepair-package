from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from ..io import write_jsonl
from ..llm.diff_utils import extract_unified_diff
from .evaluate_repair_passk import first_present_bool, load_validation_results


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Normalize external system-baseline patches into EviRepair pass@k rows."
    )
    parser.add_argument("--input", required=True, help="Input JSON or JSONL baseline artifact.")
    parser.add_argument("--output", required=True, help="Normalized output JSONL.")
    parser.add_argument("--baseline", required=True, help="Baseline id, e.g., agentless.")
    parser.add_argument("--model", default="", help="Backbone model used by the baseline.")
    parser.add_argument("--provider", default="system-baseline")
    parser.add_argument("--noise", default="clean")
    parser.add_argument("--sample-index", type=int, default=1)
    parser.add_argument("--validation-results", nargs="*", default=[])
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    rows = read_rows(Path(args.input))
    validation_by_task = load_validation_results(args.validation_results)
    normalized = [
        normalize_row(row, args, validation_by_task)
        for row in rows
    ]
    write_jsonl(args.output, normalized)
    print(f"Wrote {len(normalized)} normalized baseline rows to {args.output}")


def read_rows(path: Path) -> list[dict[str, Any]]:
    if path.suffix.lower() == ".jsonl":
        rows: list[dict[str, Any]] = []
        with path.open("r", encoding="utf-8-sig") as fh:
            for line in fh:
                if line.strip():
                    rows.append(json.loads(line))
        return rows
    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, list):
        return [row for row in payload if isinstance(row, dict)]
    if isinstance(payload, dict):
        if isinstance(payload.get("predictions"), list):
            return [row for row in payload["predictions"] if isinstance(row, dict)]
        if isinstance(payload.get("results"), list):
            return [row for row in payload["results"] if isinstance(row, dict)]
        rows = []
        for task_id, value in payload.items():
            if isinstance(value, dict):
                row = dict(value)
                row.setdefault("task_id", task_id)
                rows.append(row)
        return rows
    raise ValueError(f"Unsupported artifact format: {path}")


def normalize_row(
    row: dict[str, Any],
    args: argparse.Namespace,
    validation_by_task: dict[tuple[str, int | None], bool],
) -> dict[str, Any]:
    task_id = str(row.get("task_id") or row.get("instance_id") or row.get("id") or "")
    sample_index = int(row.get("sample_index") or row.get("candidate_index") or args.sample_index)
    generated = (
        row.get("normalized_diff")
        or row.get("generated_diff")
        or row.get("model_patch")
        or row.get("patch")
        or row.get("diff")
        or ""
    )
    normalized_diff = extract_unified_diff(str(generated))
    validation_success = first_present_bool(
        row,
        ["validation_success", "resolved", "swebench_resolved", "test_success"],
    )
    if validation_success is None:
        validation_success = validation_by_task.get((task_id, sample_index))
    if validation_success is None:
        validation_success = validation_by_task.get((task_id, None))

    out = {
        "task_id": task_id,
        "baseline": args.baseline,
        "method": f"system:{args.baseline}",
        "noise": args.noise,
        "provider": args.provider,
        "model": args.model or row.get("model") or row.get("model_name_or_path") or "",
        "sample_index": sample_index,
        "generated_diff": str(generated),
        "normalized_diff": normalized_diff,
        "parse_success": bool(normalized_diff),
        "source_artifact": str(Path(args.input)),
    }
    if validation_success is not None:
        out["validation_success"] = bool(validation_success)
    for key in ["cost_usd", "wall_time_sec", "trajectory_path", "run_id"]:
        if key in row:
            out[key] = row[key]
    return out


if __name__ == "__main__":
    main()
