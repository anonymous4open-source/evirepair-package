from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import mean

from ..io import write_csv, write_json


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Summarize existing context-quality task logs.")
    parser.add_argument("--input", required=True, help="Experiment output directory.")
    parser.add_argument("--output", help="Summary JSON path. Defaults to partial_summary.json.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    input_dir = Path(args.input)
    output_path = Path(args.output) if args.output else input_dir / "partial_summary.json"
    rows = load_rows(input_dir)
    write_csv(output_path.with_suffix(".csv"), rows)
    write_json(
        output_path,
        {
            "completed_task_logs": len(list((input_dir / "tasks").glob("*.json"))),
            "rows": rows,
            "aggregates": aggregate(rows),
        },
    )
    print(f"Wrote {len(rows)} metric rows to {output_path}")


def load_rows(task_dir: Path) -> list[dict]:
    metrics_dir = task_dir / "metrics"
    if metrics_dir.exists():
        rows: list[dict] = []
        for path in sorted(metrics_dir.glob("*.json")):
            with path.open("r", encoding="utf-8") as fh:
                rows.extend(json.load(fh))
        if rows:
            return rows

    rows: list[dict] = []
    for path in sorted((task_dir / "tasks").glob("*.json")):
        with path.open("r", encoding="utf-8") as fh:
            task_log = json.load(fh)
        for selection in task_log.get("selections", []):
            rows.append(selection["metrics"])
    return rows


def aggregate(rows: list[dict]) -> list[dict]:
    grouped: dict[tuple[str, str], list[dict]] = {}
    for row in rows:
        grouped.setdefault((row["noise"], row["method"]), []).append(row)
    metric_names = [
        "file_recall_at_k",
        "function_recall_at_k",
        "context_precision",
        "context_recall",
        "evidence_density",
        "misleading_selection_rate",
        "selected_tokens",
        "prompt_tokens",
    ]
    records: list[dict] = []
    for (noise, method), group in sorted(grouped.items()):
        record = {"noise": noise, "method": method, "tasks": len(group)}
        for metric in metric_names:
            record[f"mean_{metric}"] = round(mean(float(row[metric]) for row in group), 6)
        records.append(record)
    return records


if __name__ == "__main__":
    main()
