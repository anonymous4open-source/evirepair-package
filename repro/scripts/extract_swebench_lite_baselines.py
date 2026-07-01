"""Extract selected SWE-bench Lite public leaderboard baselines.

Input is the downloaded SWE-bench leaderboard HTML. The output is a compact
JSON/Markdown/CSV table used to position controlled EviRepair experiments
against public system-level baselines.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path


TARGETS = [
    ("SWE-agent", "SWE-agent + Claude 4 Sonnet"),
    ("OpenHands", "OpenHands + CodeAct v2.1"),
    ("Agentless", "Agentless-1.5 + Claude-3.5 Sonnet"),
    ("AutoCodeRover", "AutoCodeRover (v20240620)"),
    ("Moatless", "Moatless Tools + Deepseek V3"),
    ("KGCompass", "KGCompass + DeepSeek V3"),
]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--html", required=True)
    parser.add_argument("--out-dir", required=True)
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = extract(Path(args.html))

    (out_dir / "swebench_lite_system_baselines.json").write_text(
        json.dumps(rows, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    write_csv(out_dir / "swebench_lite_system_baselines.csv", rows)
    (out_dir / "swebench_lite_system_baselines.md").write_text(render_markdown(rows), encoding="utf-8")


def extract(path: Path) -> list[dict[str, object]]:
    html = path.read_text(encoding="utf-8", errors="ignore")
    match = re.search(
        r'<script type="application/json" id="leaderboard-data">\s*(.*?)\s*</script>',
        html,
        re.S,
    )
    if not match:
        raise SystemExit("Could not find leaderboard-data script tag.")
    boards = json.loads(match.group(1))
    lite = next((board for board in boards if board.get("name") == "Lite"), None)
    if lite is None:
        raise SystemExit("Could not find Lite leaderboard.")

    rows = []
    for family, prefix in TARGETS:
        candidates = [row for row in lite.get("results", []) if row.get("name", "").startswith(prefix)]
        if not candidates:
            rows.append(
                {
                    "family": family,
                    "name": None,
                    "resolved_percent": None,
                    "resolved_count": None,
                    "date": None,
                    "checked": None,
                    "models": [],
                    "attempts": None,
                    "note": "No matching SWE-bench Lite leaderboard entry found.",
                }
            )
            continue
        row = candidates[0]
        tags = row.get("tags") or []
        rows.append(
            {
                "family": family,
                "name": row.get("name"),
                "resolved_percent": row.get("resolved"),
                "resolved_count": round(row.get("resolved") * 3) if row.get("resolved") is not None else None,
                "date": row.get("date"),
                "checked": row.get("checked"),
                "models": [tag.removeprefix("Model: ") for tag in tags if tag.startswith("Model: ")],
                "attempts": next((tag.removeprefix("System: ") for tag in tags if tag.startswith("System: ")), None),
                "note": "",
            }
        )
    return rows


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    fields = ["family", "name", "resolved_percent", "resolved_count", "date", "checked", "models", "attempts", "note"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            item = dict(row)
            item["models"] = "; ".join(item.get("models") or [])
            writer.writerow(item)


def render_markdown(rows: list[dict[str, object]]) -> str:
    lines = [
        "# SWE-bench Lite Public System Baselines",
        "",
        "Extracted from the official SWE-bench leaderboard HTML.",
        "",
        "| Family | Public entry | Resolved | Checked | Date | Models |",
        "|---|---|---:|---|---|---|",
    ]
    for row in rows:
        resolved = "--" if row["resolved_percent"] is None else f"{row['resolved_count']}/300 ({row['resolved_percent']:.2f}%)"
        checked = "--" if row["checked"] is None else str(row["checked"])
        models = ", ".join(row.get("models") or [])
        lines.append(
            f"| {row['family']} | {row['name'] or row['note']} | {resolved} | {checked} | {row['date'] or '--'} | {models or '--'} |"
        )
    lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    main()
