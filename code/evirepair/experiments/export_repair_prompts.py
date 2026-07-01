from __future__ import annotations

import argparse
import json
from pathlib import Path

from ..io import write_jsonl
from ..llm.prompt_builder import build_repair_prompt


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Export LLM repair prompts from context-selection logs.")
    parser.add_argument("--run-log-dir", required=True, help="Directory containing task-level JSON logs.")
    parser.add_argument("--output", required=True, help="Output JSONL prompt file.")
    parser.add_argument("--methods", nargs="+", default=["evirepair", "bm25", "all_context"])
    parser.add_argument("--noise", nargs="+", default=["clean"])
    parser.add_argument("--include-file-windows", action="store_true")
    parser.add_argument("--file-window-radius", type=int, default=80)
    parser.add_argument("--max-window-files", type=int, default=3)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    log_dir = Path(args.run_log_dir)
    rows: list[dict] = []
    for path in sorted((log_dir / "tasks").glob("*.json")):
        task_log = json.loads(path.read_text(encoding="utf-8"))
        if task_log["noise"] not in set(args.noise):
            continue
        for selection in task_log["selections"]:
            if selection["result"]["method"] not in set(args.methods):
                continue
            rows.append(
                build_repair_prompt(
                    task_log["task"],
                    selection,
                    task_log["noise"],
                    include_file_windows=args.include_file_windows,
                    file_window_radius=args.file_window_radius,
                    max_window_files=args.max_window_files,
                ).to_json()
            )
    write_jsonl(args.output, rows)
    print(f"Wrote {len(rows)} prompts to {args.output}")


if __name__ == "__main__":
    main()
