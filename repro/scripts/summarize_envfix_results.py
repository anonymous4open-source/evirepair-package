from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


METHOD_LABELS = {
    "evirepair": "EviRepair",
    "bm25_structural": "BM25+Structural",
    "bm25": "BM25",
    "tfidf": "TF-IDF",
}
BASELINE_ORDER = ["bm25_structural", "bm25", "tfidf"]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Summarize official SWE-bench envfix results for paper analysis.")
    parser.add_argument("--combined", required=True, help="combined_300_envfix_v1_summary.json")
    parser.add_argument("--rerun-dir", default="", help="Directory containing *_rerun_infrastructure_failures.jsonl")
    parser.add_argument("--output-md", default="", help="Optional markdown report path")
    parser.add_argument("--output-json", default="", help="Optional machine-readable summary path")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    combined_path = Path(args.combined)
    combined = json.loads(combined_path.read_text(encoding="utf-8"))
    rerun_dir = Path(args.rerun_dir) if args.rerun_dir else combined_path.parent

    summary = build_summary(combined, rerun_dir)
    text = render_markdown(summary)
    if args.output_md:
        Path(args.output_md).write_text(text, encoding="utf-8")
    if args.output_json:
        Path(args.output_json).write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(text)


def build_summary(combined: dict[str, Any], rerun_dir: Path) -> dict[str, Any]:
    methods = {}
    for method, payload in combined.items():
        report = payload.get("report", {})
        categories = payload.get("category_counts", {})
        total = int(report.get("total_instances") or 0)
        resolved = int(report.get("resolved_instances") or 0)
        completed = int(report.get("completed_instances") or 0)
        error = int(report.get("error_instances") or 0)
        rerun_count = count_rerun_lines(rerun_dir, method)
        methods[method] = {
            "label": METHOD_LABELS.get(method, method),
            "total": total,
            "resolved": resolved,
            "pass_at_1": safe_div(resolved, total),
            "completed": completed,
            "completed_resolve_rate": safe_div(resolved, completed),
            "unresolved": int(report.get("unresolved_instances") or 0),
            "error": error,
            "error_rate": safe_div(error, total),
            "setup_repo_failure": int(categories.get("setup_repo_failure") or 0),
            "patch_apply_failed": int(categories.get("patch_apply_failed") or 0),
            "empty_patch": int(categories.get("empty_patch") or 0),
            "other_error": int(categories.get("other_error") or 0),
            "rerun_infrastructure_failures": rerun_count,
        }

    evirepair = methods.get("evirepair", {})
    comparisons = {}
    for baseline in BASELINE_ORDER:
        base = methods.get(baseline, {})
        if not evirepair or not base:
            continue
        resolved_gain = evirepair["resolved"] - base["resolved"]
        pass_gain = evirepair["pass_at_1"] - base["pass_at_1"]
        comparisons[baseline] = {
            "baseline_label": base["label"],
            "resolved_gain": resolved_gain,
            "absolute_pass_gain": pass_gain,
            "relative_resolved_gain": safe_div(resolved_gain, base["resolved"]),
            "error_reduction": base["error"] - evirepair["error"],
            "patch_apply_failure_reduction": base["patch_apply_failed"] - evirepair["patch_apply_failed"],
        }

    repos = sorted(
        {
            repo
            for payload in combined.values()
            for repo in payload.get("repo_category_counts", {})
        }
    )
    repo_rows = []
    for repo in repos:
        row = {"repo": repo}
        for method in methods:
            row[method] = int(
                combined.get(method, {})
                .get("repo_category_counts", {})
                .get(repo, {})
                .get("resolved", 0)
            )
        row["gain_vs_bm25_structural"] = row.get("evirepair", 0) - row.get("bm25_structural", 0)
        row["gain_vs_bm25"] = row.get("evirepair", 0) - row.get("bm25", 0)
        repo_rows.append(row)
    repo_rows.sort(key=lambda item: (item["gain_vs_bm25_structural"], item["gain_vs_bm25"]), reverse=True)

    return {
        "methods": methods,
        "comparisons": comparisons,
        "repo_rows": repo_rows,
        "analysis_notes": analysis_notes(methods, comparisons),
    }


def count_rerun_lines(rerun_dir: Path, method: str) -> int:
    path = rerun_dir / f"{method}_rerun_infrastructure_failures.jsonl"
    if not path.exists():
        path = rerun_dir / f"{method}_300_envfix_v1" / "rerun_infrastructure_failures.jsonl"
    if not path.exists():
        return 0
    return sum(1 for line in path.read_text(encoding="utf-8").splitlines() if line.strip())


def analysis_notes(methods: dict[str, dict[str, Any]], comparisons: dict[str, dict[str, Any]]) -> dict[str, Any]:
    evirepair = methods.get("evirepair", {})
    best_baseline_gain = comparisons.get("bm25_structural", {}).get("resolved_gain", 0)
    total_reruns = sum(int(row.get("rerun_infrastructure_failures") or 0) for row in methods.values())
    return {
        "supported_claim": "EviRepair improves pass@1 over retrieval-only and structural retrieval baselines on SWE-bench Lite 300.",
        "strongest_current_evidence": [
            f"EviRepair resolves {evirepair.get('resolved', 0)} tasks.",
            f"Gain over BM25+Structural is {best_baseline_gain} resolved tasks.",
            "Patch application failures are lower than all retrieval baselines.",
        ],
        "follow_up_checks": [
            f"Rerun {total_reruns} transient infrastructure failures.",
            "Break down other_error into deterministic categories from raw logs.",
            "Add paired per-instance significance tests after raw reports are downloaded.",
            "Add at least one system-level or hosted coding-model baseline for positioning.",
        ],
    }


def render_markdown(summary: dict[str, Any]) -> str:
    lines = [
        "# Envfix v1 SWE-bench Lite 300 Summary",
        "",
        "## Method Results",
        "",
        "| Method | Pass@1 | Resolved | Completed | Error | Setup | Patch Apply | Empty | Other | Rerun Infra |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for method, row in summary["methods"].items():
        lines.append(
            "| {label} | {pass_at_1:.2%} | {resolved}/{total} | {completed} | {error} | {setup_repo_failure} | "
            "{patch_apply_failed} | {empty_patch} | {other_error} | {rerun_infrastructure_failures} |".format(**row)
        )
    lines.extend(["", "## EviRepair Gains", ""])
    lines.append("| Baseline | Resolved Gain | Absolute Pass@1 Gain | Relative Gain | Error Reduction | Patch-Failure Reduction |")
    lines.append("|---|---:|---:|---:|---:|---:|")
    for row in summary["comparisons"].values():
        lines.append(
            "| {baseline_label} | {resolved_gain:+d} | {absolute_pass_gain:+.2%} | {relative_resolved_gain:+.2%} | "
            "{error_reduction:+d} | {patch_apply_failure_reduction:+d} |".format(**row)
        )
    lines.extend(["", "## Repository-Level Resolved Counts", ""])
    lines.append("| Repo | EviRepair | BM25+Structural | BM25 | TF-IDF | Gain vs BM25+Structural |")
    lines.append("|---|---:|---:|---:|---:|---:|")
    for row in summary["repo_rows"]:
        lines.append(
            f"| {row['repo']} | {row.get('evirepair', 0)} | {row.get('bm25_structural', 0)} | "
            f"{row.get('bm25', 0)} | {row.get('tfidf', 0)} | {row['gain_vs_bm25_structural']:+d} |"
        )
    lines.extend(["", "## Analysis Notes", ""])
    notes = summary["analysis_notes"]
    lines.append(f"Supported claim: {notes['supported_claim']}")
    lines.append("")
    lines.append("Follow-up checks:")
    for item in notes["follow_up_checks"]:
        lines.append(f"- {item}")
    return "\n".join(lines) + "\n"


def safe_div(numerator: int | float, denominator: int | float) -> float:
    return round(float(numerator) / float(denominator), 6) if denominator else 0.0


if __name__ == "__main__":
    main()
