from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any

from ..llm.diff_utils import extract_unified_diff
from ..llm.lmstudio_client import LMStudioClient


DEFAULT_SYSTEM_PROMPT = (
    "You are a careful repository repair model. Return only a unified diff that "
    "can be applied by git apply. Do not use Markdown fences or prose. Use exact "
    "hunk headers and line counts."
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run exported repair prompts against a chat-compatible API."
    )
    parser.add_argument("--prompts", required=True, help="JSONL file from export_repair_prompts.")
    parser.add_argument("--output", required=True, help="Output JSONL with one row per sampled patch.")
    parser.add_argument("--base-url", default="http://127.0.0.1:1234/v1")
    parser.add_argument("--api-key", default="", help="API key value. Prefer --api-key-env for scripts.")
    parser.add_argument("--api-key-env", default="", help="Environment variable containing the API key.")
    parser.add_argument("--provider", default="chat-compatible")
    parser.add_argument("--model", default="", help="Model id. Defaults to first model reported by /models.")
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--max-tokens", type=int, default=2048)
    parser.add_argument("--samples-per-prompt", type=int, default=1)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--methods", nargs="*", default=[])
    parser.add_argument("--noise", nargs="*", default=[])
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--sleep-sec", type=float, default=0.0)
    parser.add_argument("--system-prompt", default=DEFAULT_SYSTEM_PROMPT)
    parser.add_argument(
        "--extra-body-json",
        default="",
        help="JSON object merged into each chat/completions request, e.g. DeepSeek thinking controls.",
    )
    parser.add_argument(
        "--deepseek-thinking",
        choices=["disabled", "enabled"],
        default="",
        help="Convenience switch for DeepSeek v4 thinking mode.",
    )
    parser.add_argument(
        "--reasoning-effort",
        choices=["low", "medium", "high"],
        default="",
        help="Optional reasoning effort for providers that support it.",
    )
    parser.add_argument(
        "--qwen-no-think",
        action="store_true",
        help="Prefix prompts with /no_think for Qwen thinking models.",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Skip already completed row/sample/model combinations in the output file.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.samples_per_prompt < 1:
        raise ValueError("--samples-per-prompt must be at least 1.")

    api_key = resolve_api_key(args.api_key, args.api_key_env)
    client = LMStudioClient(args.base_url, timeout=args.timeout, api_key=api_key)
    model = args.model or first_model(client)
    extra_body = build_extra_body(args)
    prompt_rows = filter_rows(read_jsonl_with_index(Path(args.prompts)), args.methods, args.noise)
    if args.limit:
        prompt_rows = prompt_rows[: args.limit]

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    completed = completed_keys(output_path) if args.resume else set()
    if output_path.exists() and not args.resume:
        output_path.write_text("", encoding="utf-8")

    written = 0
    skipped = 0
    total = len(prompt_rows) * args.samples_per_prompt
    for row_index, row in prompt_rows:
        for sample_index in range(1, args.samples_per_prompt + 1):
            key = record_key(row_index, row, sample_index, model, args)
            if key in completed:
                skipped += 1
                continue
            record = base_record(row_index, row, sample_index, key, model, args)
            try:
                response = client.chat_completion(
                    model=model,
                    prompt=prepare_prompt(row["prompt"], args.qwen_no_think),
                    temperature=args.temperature,
                    max_tokens=args.max_tokens,
                    system_prompt=args.system_prompt,
                    extra_body=extra_body,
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
                record.update({"ok": False, "error": str(exc), "parse_success": False})
            append_jsonl(output_path, record)
            completed.add(key)
            written += 1
            print(
                f"[{written + skipped}/{total}] {record['task_id']} "
                f"{record['method']} sample={sample_index} ok={record.get('ok')}"
            )
            if args.sleep_sec > 0:
                time.sleep(args.sleep_sec)
    print(f"Wrote {written} sampled responses to {output_path}; skipped {skipped}.")


def resolve_api_key(api_key: str, api_key_env: str) -> str | None:
    if api_key:
        return api_key
    if api_key_env:
        return os.environ.get(api_key_env)
    return None


def build_extra_body(args: argparse.Namespace) -> dict[str, Any]:
    extra_body = parse_extra_body(args.extra_body_json)
    if args.deepseek_thinking:
        extra_body["thinking"] = {"type": args.deepseek_thinking}
    if args.reasoning_effort:
        extra_body["reasoning_effort"] = args.reasoning_effort
    return extra_body


def parse_extra_body(value: str) -> dict[str, Any]:
    if not value:
        return {}
    parsed = json.loads(value)
    if not isinstance(parsed, dict):
        raise ValueError("--extra-body-json must be a JSON object.")
    return parsed


def first_model(client: LMStudioClient) -> str:
    models = client.list_models()
    if not models:
        raise RuntimeError("The chat server is running but no model is loaded.")
    return models[0]


def read_jsonl_with_index(path: Path) -> list[tuple[int, dict[str, Any]]]:
    rows: list[tuple[int, dict[str, Any]]] = []
    with path.open("r", encoding="utf-8-sig") as fh:
        for line_no, line in enumerate(fh, start=1):
            if line.strip():
                rows.append((line_no, json.loads(line)))
    return rows


def filter_rows(
    rows: list[tuple[int, dict[str, Any]]],
    methods: list[str],
    noise: list[str],
) -> list[tuple[int, dict[str, Any]]]:
    method_set = set(methods)
    noise_set = set(noise)
    filtered: list[tuple[int, dict[str, Any]]] = []
    for row_index, row in rows:
        if method_set and row.get("method") not in method_set:
            continue
        if noise_set and row.get("noise") not in noise_set:
            continue
        filtered.append((row_index, row))
    return filtered


def completed_keys(output_path: Path) -> set[str]:
    if not output_path.exists():
        return set()
    keys: set[str] = set()
    with output_path.open("r", encoding="utf-8-sig") as fh:
        for line in fh:
            if not line.strip():
                continue
            row = json.loads(line)
            key = row.get("run_key")
            if key:
                keys.add(str(key))
    return keys


def record_key(
    row_index: int,
    row: dict[str, Any],
    sample_index: int,
    model: str,
    args: argparse.Namespace,
) -> str:
    raw = {
        "row_index": row_index,
        "task_id": row.get("task_id"),
        "method": row.get("method"),
        "noise": row.get("noise"),
        "sample_index": sample_index,
        "provider": args.provider,
        "base_url": args.base_url,
        "model": model,
        "temperature": args.temperature,
        "max_tokens": args.max_tokens,
    }
    encoded = json.dumps(raw, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def base_record(
    row_index: int,
    row: dict[str, Any],
    sample_index: int,
    run_key: str,
    model: str,
    args: argparse.Namespace,
) -> dict[str, Any]:
    return {
        "run_key": run_key,
        "prompt_row_index": row_index,
        "task_id": row.get("task_id"),
        "method": row.get("method"),
        "noise": row.get("noise"),
        "sample_index": sample_index,
        "model": model,
        "provider": args.provider,
        "base_url": args.base_url,
        "temperature": args.temperature,
        "max_tokens": args.max_tokens,
        "approx_prompt_tokens": row.get("approx_tokens"),
        "selected_context_ids": row.get("selected_context_ids", []),
    }


def prepare_prompt(prompt: str, qwen_no_think: bool) -> str:
    if not qwen_no_think:
        return prompt
    return f"/no_think\n{prompt}"


def append_jsonl(path: Path, row: dict[str, Any]) -> None:
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
