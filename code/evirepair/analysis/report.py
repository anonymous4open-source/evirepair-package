from __future__ import annotations

import argparse
import json
from pathlib import Path


QUALITY_COLUMNS = [
    "noise",
    "method",
    "mean_file_recall_at_k",
    "mean_function_recall_at_k",
    "mean_context_precision",
    "mean_evidence_density",
    "mean_misleading_selection_rate",
    "mean_prompt_tokens",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build a Markdown report from summary.json.")
    parser.add_argument("--summary", required=True, help="Path to summary.json.")
    parser.add_argument("--output", required=True, help="Path to Markdown report.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary_path = Path(args.summary)
    data = json.loads(summary_path.read_text(encoding="utf-8"))
    aggregates = data.get("aggregates", [])
    report = build_report(aggregates)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(report, encoding="utf-8")
    print(f"Wrote report to {output}")


def build_report(aggregates: list[dict]) -> str:
    lines: list[str] = []
    lines.append("# EviRepair Context-Only Experiment Report")
    lines.append("")
    lines.append("This report is generated from aggregated context-selection metrics.")
    lines.append("Treat small pilot results as diagnostics; paper claims require the frozen main task set.")
    lines.append("")
    lines.append("## RQ1 Evidence Quality")
    lines.append("")
    lines.extend(markdown_table(aggregates, QUALITY_COLUMNS))
    lines.append("")
    lines.append("## RQ4 Clean-vs-Noisy Robustness")
    lines.append("")
    lines.extend(markdown_table(robustness_rows(aggregates), [
        "method",
        "clean_function_recall",
        "combined_function_recall",
        "function_recall_delta",
        "clean_misleading_rate",
        "combined_misleading_rate",
        "misleading_rate_delta",
        "clean_prompt_tokens",
        "combined_prompt_tokens",
    ]))
    lines.append("")
    lines.append("## Interpretation Checklist")
    lines.append("")
    lines.append("- Evidence gains are strongest when recall stays high and selected tokens decrease.")
    lines.append("- Robustness gains require lower misleading selection under the same noisy pool.")
    lines.append("- Ablations should explain whether gains come from risk filtering, structural support, or packaging.")
    lines.append("- Fixture numbers are sanity checks; paper claims require the frozen pilot and main task sets.")
    lines.append("")
    return "\n".join(lines)


def robustness_rows(aggregates: list[dict]) -> list[dict]:
    by_key = {(row["noise"], row["method"]): row for row in aggregates}
    methods = sorted({row["method"] for row in aggregates})
    rows: list[dict] = []
    for method in methods:
        clean = by_key.get(("clean", method))
        combined = by_key.get(("combined", method))
        if not clean or not combined:
            continue
        clean_recall = float(clean["mean_function_recall_at_k"])
        combined_recall = float(combined["mean_function_recall_at_k"])
        clean_misleading = float(clean["mean_misleading_selection_rate"])
        combined_misleading = float(combined["mean_misleading_selection_rate"])
        rows.append(
            {
                "method": method,
                "clean_function_recall": clean_recall,
                "combined_function_recall": combined_recall,
                "function_recall_delta": round(combined_recall - clean_recall, 6),
                "clean_misleading_rate": clean_misleading,
                "combined_misleading_rate": combined_misleading,
                "misleading_rate_delta": round(combined_misleading - clean_misleading, 6),
                "clean_prompt_tokens": clean["mean_prompt_tokens"],
                "combined_prompt_tokens": combined["mean_prompt_tokens"],
            }
        )
    return rows


def markdown_table(rows: list[dict], columns: list[str]) -> list[str]:
    if not rows:
        return ["No rows."]
    rendered = ["| " + " | ".join(columns) + " |"]
    rendered.append("| " + " | ".join("---" for _ in columns) + " |")
    for row in rows:
        rendered.append("| " + " | ".join(format_value(row.get(col, "")) for col in columns) + " |")
    return rendered


def format_value(value) -> str:
    if isinstance(value, float):
        return f"{value:.4f}"
    return str(value)


if __name__ == "__main__":
    main()
