from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from ..io import write_jsonl
from ..llm.diff_utils import extract_unified_diff
from ..llm.lmstudio_client import LMStudioClient


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run exported repair prompts with LM Studio.")
    parser.add_argument("--prompts", required=True, help="JSONL file from export_repair_prompts.")
    parser.add_argument("--output", required=True, help="Output JSONL with model responses.")
    parser.add_argument("--base-url", default="http://127.0.0.1:1234/v1")
    parser.add_argument("--model", default="", help="LM Studio model id. Defaults to first loaded model.")
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--max-tokens", type=int, default=1024)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument(
        "--qwen-no-think",
        action="store_true",
        help="Prefix prompts with /no_think for Qwen thinking models.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    client = LMStudioClient(args.base_url)
    model = args.model or first_model(client)
    rows = read_jsonl(Path(args.prompts))
    if args.limit:
        rows = rows[: args.limit]

    outputs: list[dict[str, Any]] = []
    for index, row in enumerate(rows, start=1):
        record = {
            "row_index": index,
            "task_id": row.get("task_id"),
            "method": row.get("method"),
            "noise": row.get("noise"),
            "model": model,
            "provider": "lmstudio",
            "base_url": args.base_url,
            "approx_prompt_tokens": row.get("approx_tokens"),
            "selected_context_ids": row.get("selected_context_ids", []),
        }
        try:
            response = client.chat_completion(
                model=model,
                prompt=prepare_prompt(row["prompt"], args.qwen_no_think),
                temperature=args.temperature,
                max_tokens=args.max_tokens,
                )
            normalized_diff = extract_unified_diff(response.text)
            record.update(
                {
                    "ok": True,
                    "generated_diff": response.text,
                    "normalized_diff": normalized_diff,
                    "provider_model": response.model,
                    "provider_usage": response.usage,
                    "wall_time_sec": round(response.wall_time_sec, 3),
                    "parse_success": bool(normalized_diff),
                }
            )
        except Exception as exc:  # pragma: no cover - integration path
            record.update({"ok": False, "error": str(exc)})
        outputs.append(record)
        write_jsonl(args.output, outputs)
    print(f"Wrote {len(outputs)} LM Studio responses to {args.output}")


def first_model(client: LMStudioClient) -> str:
    models = client.list_models()
    if not models:
        raise RuntimeError("LM Studio server is running but no model is loaded.")
    return models[0]


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8-sig") as fh:
        for line in fh:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def prepare_prompt(prompt: str, qwen_no_think: bool) -> str:
    if not qwen_no_think:
        return prompt
    return f"/no_think\n{prompt}"


if __name__ == "__main__":
    main()
