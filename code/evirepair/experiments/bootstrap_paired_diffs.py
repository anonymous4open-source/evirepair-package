from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from statistics import mean

from ..io import write_csv, write_json


DEFAULT_METRICS = [
    "file_recall_at_k",
    "function_recall_at_k",
    "context_precision",
    "evidence_density",
    "misleading_selection_rate",
    "prompt_tokens",
]

DEFAULT_PAIRS = [
    ("evirepair", "bm25_structural"),
    ("evirepair", "bm25"),
    ("evirepair", "tfidf"),
    ("evirepair", "evirepair_wo_risk"),
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Bootstrap paired selector differences.")
    parser.add_argument("--summary", required=True, help="Context-quality summary JSON.")
    parser.add_argument("--output", required=True, help="Output JSON path.")
    parser.add_argument("--iterations", type=int, default=5000)
    parser.add_argument("--seed", type=int, default=0)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    data = json.loads(Path(args.summary).read_text(encoding="utf-8"))
    rows = data["rows"]
    records: list[dict] = []
    rng = random.Random(args.seed)

    for noise in sorted({row["noise"] for row in rows}):
        by_method = {
            method: {
                row["task_id"]: row
                for row in rows
                if row["noise"] == noise and row["method"] == method
            }
            for method in sorted({row["method"] for row in rows if row["noise"] == noise})
        }
        for left, right in DEFAULT_PAIRS:
            if left not in by_method or right not in by_method:
                continue
            task_ids = sorted(set(by_method[left]) & set(by_method[right]))
            if not task_ids:
                continue
            for metric in DEFAULT_METRICS:
                diffs = [
                    float(by_method[left][task_id][metric])
                    - float(by_method[right][task_id][metric])
                    for task_id in task_ids
                ]
                ci_low, ci_high = bootstrap_ci(diffs, args.iterations, rng)
                records.append(
                    {
                        "noise": noise,
                        "left": left,
                        "right": right,
                        "metric": metric,
                        "tasks": len(diffs),
                        "mean_diff": round(mean(diffs), 6),
                        "ci_low": round(ci_low, 6),
                        "ci_high": round(ci_high, 6),
                    }
                )

    output = Path(args.output)
    write_json(output, {"rows": records})
    write_csv(output.with_suffix(".csv"), records)
    print(f"Wrote {len(records)} bootstrap records to {output}")


def bootstrap_ci(diffs: list[float], iterations: int, rng: random.Random) -> tuple[float, float]:
    if not diffs:
        return 0.0, 0.0
    n = len(diffs)
    samples: list[float] = []
    for _ in range(iterations):
        samples.append(mean(diffs[rng.randrange(n)] for _ in range(n)))
    samples.sort()
    low_idx = int(0.025 * (iterations - 1))
    high_idx = int(0.975 * (iterations - 1))
    return samples[low_idx], samples[high_idx]


if __name__ == "__main__":
    main()
