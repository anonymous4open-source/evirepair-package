"""Create issue-only repair prompts from existing EviRepair prompt JSONL.

This is a low-cost same-condition baseline input: it keeps the task metadata
and issue text but removes selected evidence and file windows. The resulting
JSONL can be fed to the existing pass@k DeepSeek runner.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-prompts", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--sizes", nargs="+", type=int, default=[50, 100, 300])
    return parser.parse_args()


def approx_tokens(text: str) -> int:
    return max(1, int(len(text) / 4))


def extract_block(prompt: str, start: str, end: str | None = None) -> str:
    start_idx = prompt.find(start)
    if start_idx < 0:
        return ""
    start_idx += len(start)
    if end is None:
        return prompt[start_idx:].strip()
    end_idx = prompt.find(end, start_idx)
    if end_idx < 0:
        return prompt[start_idx:].strip()
    return prompt[start_idx:end_idx].strip()


def extract_line(prompt: str, label: str) -> str:
    match = re.search(rf"^{re.escape(label)}:\s*(.*)$", prompt, flags=re.M)
    return match.group(1).strip() if match else ""


def convert(row: dict[str, Any]) -> dict[str, Any]:
    prompt = row["prompt"]
    task_id = row.get("task_id") or extract_line(prompt, "Task ID")
    repo = extract_line(prompt, "Repository")
    base_commit = extract_line(prompt, "Base commit")
    issue = extract_block(prompt, "\nIssue:\n", "\n\nSelected repair evidence:")
    issue_only_prompt = f"""You are repairing a real Python repository issue.

Return only a unified diff that can be applied by `git apply`.
Do not include Markdown fences, prose, comments outside the diff, or explanations.
Every hunk header must use exact old/new line counts, for example
`@@ -10,7 +10,8 @@`, and the hunk body must match those counts.

Task ID: {task_id}
Repository: {repo}
Base commit: {base_commit}

Issue:
{issue}

Selected repair evidence:
No repository evidence is provided in this baseline. Use only the issue report
and general repository knowledge implied by the task metadata.

Exact base-checkout file windows:
No file windows are provided in this baseline.

Constraints:
- Edit only files that are necessary for the issue.
- Preserve existing behavior unless the issue requires a change.
- Produce a minimal unified diff against the base repository.
- Make the patch syntactically valid and directly applicable with `git apply`.
"""
    return {
        "task_id": task_id,
        "method": "issue_only",
        "noise": row.get("noise", "clean"),
        "prompt": issue_only_prompt,
        "approx_tokens": approx_tokens(issue_only_prompt),
        "selected_context_ids": [],
        "metadata": {
            "source_method": row.get("method"),
            "baseline": "issue_only",
            "repo": repo,
            "base_commit": base_commit,
        },
    }


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def balanced_subset(rows: list[dict[str, Any]], size: int) -> list[dict[str, Any]]:
    by_repo: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        repo = str(row.get("metadata", {}).get("repo") or row["task_id"].split("__", 1)[0])
        by_repo[repo].append(row)
    for bucket in by_repo.values():
        bucket.sort(key=lambda item: item["task_id"])
    repos = sorted(by_repo)
    selected: list[dict[str, Any]] = []
    while len(selected) < size and repos:
        next_repos = []
        for repo in repos:
            bucket = by_repo[repo]
            if bucket and len(selected) < size:
                selected.append(bucket.pop(0))
            if bucket:
                next_repos.append(repo)
        repos = next_repos
    return selected


def main() -> None:
    args = parse_args()
    out_dir = Path(args.output_dir)
    converted = [convert(row) for row in read_jsonl(Path(args.input_prompts))]
    converted.sort(key=lambda row: row["task_id"])
    manifest = {
        "input": args.input_prompts,
        "total": len(converted),
        "outputs": [],
    }
    for size in args.sizes:
        subset = converted if size >= len(converted) else balanced_subset(list(converted), size)
        suffix = "all" if size >= len(converted) else str(size)
        out = out_dir / f"prompts_issue_only_clean_{suffix}.jsonl"
        write_jsonl(out, subset)
        manifest["outputs"].append(
            {
                "path": str(out),
                "rows": len(subset),
                "avg_approx_tokens": round(sum(row["approx_tokens"] for row in subset) / max(len(subset), 1), 1),
                "repos": sorted({row["metadata"]["repo"] for row in subset}),
            }
        )
    (out_dir / "issue_only_prompt_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
