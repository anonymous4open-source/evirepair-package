"""Paired analysis for official SWE-bench repair reports.

The script compares two methods on the same task list using resolved-id sets.
It reports paired discordance counts, a two-sided exact sign-test p-value, and
a bootstrap confidence interval for the resolved-rate difference.
"""

from __future__ import annotations

import argparse
import json
import math
import random
from pathlib import Path
from typing import Iterable


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tasks", required=True, help="JSONL task list with task_id fields.")
    parser.add_argument(
        "--method",
        action="append",
        required=True,
        help="Method spec: label=report_or_summary[,report_or_summary...]",
    )
    parser.add_argument(
        "--pair",
        action="append",
        required=True,
        help="Pair spec: left_label,right_label",
    )
    parser.add_argument("--output", required=True, help="Output JSON path.")
    parser.add_argument("--markdown", help="Optional Markdown summary path.")
    parser.add_argument("--bootstrap", type=int, default=10000)
    parser.add_argument("--seed", type=int, default=13)
    args = parser.parse_args()

    task_ids = load_task_ids(Path(args.tasks))
    method_sets: dict[str, set[str]] = {}
    method_inputs: dict[str, list[str]] = {}

    for spec in args.method:
        label, paths = parse_method_spec(spec)
        resolved: set[str] = set()
        for path in paths:
            resolved.update(load_resolved_ids(Path(path)))
        method_sets[label] = resolved
        method_inputs[label] = [str(path) for path in paths]

    rng = random.Random(args.seed)
    pairs = []
    for pair_spec in args.pair:
        left, right = [part.strip() for part in pair_spec.split(",", 1)]
        if left not in method_sets or right not in method_sets:
            raise SystemExit(f"Unknown pair labels: {pair_spec}")
        pairs.append(compare_pair(task_ids, left, method_sets[left], right, method_sets[right], args.bootstrap, rng))

    output = {
        "task_count": len(task_ids),
        "methods": {
            label: {
                "resolved": len(resolved),
                "pass_rate": round(len(resolved) / len(task_ids), 6),
                "inputs": method_inputs[label],
            }
            for label, resolved in method_sets.items()
        },
        "pairs": pairs,
    }

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(output, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    if args.markdown:
        md_path = Path(args.markdown)
        md_path.parent.mkdir(parents=True, exist_ok=True)
        md_path.write_text(render_markdown(output), encoding="utf-8")


def parse_method_spec(spec: str) -> tuple[str, list[Path]]:
    if "=" not in spec:
        raise SystemExit(f"Bad method spec: {spec}")
    label, raw_paths = spec.split("=", 1)
    paths = [Path(part.strip()) for part in raw_paths.split(",") if part.strip()]
    if not label.strip() or not paths:
        raise SystemExit(f"Bad method spec: {spec}")
    return label.strip(), paths


def load_task_ids(path: Path) -> list[str]:
    ids = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                ids.append(json.loads(line)["task_id"])
    if not ids:
        raise SystemExit(f"No task ids loaded from {path}")
    return ids


def load_resolved_ids(path: Path) -> set[str]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if "resolved_ids_union" in payload:
        return set(payload["resolved_ids_union"])
    if "resolved_ids" in payload:
        return set(payload["resolved_ids"])
    if "resolved" in payload and isinstance(payload["resolved"], list):
        return set(payload["resolved"])
    raise SystemExit(f"Cannot find resolved ids in {path}")


def compare_pair(
    task_ids: list[str],
    left_label: str,
    left_resolved: set[str],
    right_label: str,
    right_resolved: set[str],
    bootstrap: int,
    rng: random.Random,
) -> dict[str, object]:
    left_only = sorted(t for t in task_ids if t in left_resolved and t not in right_resolved)
    right_only = sorted(t for t in task_ids if t in right_resolved and t not in left_resolved)
    both = sorted(t for t in task_ids if t in left_resolved and t in right_resolved)
    neither = sorted(t for t in task_ids if t not in left_resolved and t not in right_resolved)
    diffs = [
        (1 if t in left_resolved else 0) - (1 if t in right_resolved else 0)
        for t in task_ids
    ]
    ci_low, ci_high = bootstrap_ci(diffs, bootstrap, rng)
    return {
        "left": left_label,
        "right": right_label,
        "left_resolved": len(left_resolved),
        "right_resolved": len(right_resolved),
        "diff_count": len(left_resolved) - len(right_resolved),
        "diff_rate": round((len(left_resolved) - len(right_resolved)) / len(task_ids), 6),
        "bootstrap_ci95": [round(ci_low, 6), round(ci_high, 6)],
        "left_only": len(left_only),
        "right_only": len(right_only),
        "both": len(both),
        "neither": len(neither),
        "sign_test_p_two_sided": exact_sign_test_p(len(left_only), len(right_only)),
        "left_only_ids": left_only,
        "right_only_ids": right_only,
    }


def bootstrap_ci(diffs: list[int], iterations: int, rng: random.Random) -> tuple[float, float]:
    if iterations <= 0:
        mean = sum(diffs) / len(diffs)
        return mean, mean
    estimates = []
    n = len(diffs)
    for _ in range(iterations):
        estimates.append(sum(diffs[rng.randrange(n)] for _ in range(n)) / n)
    estimates.sort()
    lo = estimates[int(0.025 * (iterations - 1))]
    hi = estimates[int(0.975 * (iterations - 1))]
    return lo, hi


def exact_sign_test_p(left_only: int, right_only: int) -> float:
    discordant = left_only + right_only
    if discordant == 0:
        return 1.0
    observed = min(left_only, right_only)
    tail = sum(math.comb(discordant, k) for k in range(observed + 1)) / (2**discordant)
    return round(min(1.0, 2.0 * tail), 6)


def render_markdown(output: dict[str, object]) -> str:
    lines = ["# Official Repair Paired Analysis", ""]
    lines.append(f"Tasks: {output['task_count']}")
    lines.append("")
    lines.append("| Method | Resolved | Pass rate |")
    lines.append("|---|---:|---:|")
    for label, data in output["methods"].items():
        lines.append(f"| {label} | {data['resolved']} | {100 * data['pass_rate']:.2f}% |")
    lines.append("")
    lines.append("| Pair | Diff | 95% bootstrap CI | Left-only | Right-only | Sign p |")
    lines.append("|---|---:|---:|---:|---:|---:|")
    for pair in output["pairs"]:
        ci = pair["bootstrap_ci95"]
        lines.append(
            f"| {pair['left']} - {pair['right']} | "
            f"{pair['diff_count']} ({100 * pair['diff_rate']:.2f} pp) | "
            f"[{100 * ci[0]:.2f}, {100 * ci[1]:.2f}] pp | "
            f"{pair['left_only']} | {pair['right_only']} | "
            f"{pair['sign_test_p_two_sided']:.6f} |"
        )
    lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    main()
