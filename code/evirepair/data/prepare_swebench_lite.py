from __future__ import annotations

import argparse
import json
import os
import subprocess
from pathlib import Path

import pyarrow.ipc as ipc


DEFAULT_CACHE = (
    Path.home()
    / ".cache"
    / "huggingface"
    / "datasets"
    / "princeton-nlp___swe-bench_lite"
    / "default"
    / "0.0.0"
    / "6ec7bb89b9342f664a54a6e0a6ea6501d3437cc2"
    / "swe-bench_lite-test.arrow"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Prepare SWE-bench Lite tasks for EviRepair.")
    parser.add_argument("--dataset-arrow", default=str(DEFAULT_CACHE), help="Cached Arrow file.")
    parser.add_argument("--repo", default=None, help="Repository filter, e.g. psf/requests.")
    parser.add_argument("--repos", nargs="+", default=None, help="Repository filters for a multi-repo pilot.")
    parser.add_argument("--limit", type=int, default=None, help="Maximum total tasks to prepare.")
    parser.add_argument("--output", required=True, help="Output EviRepair JSONL task file.")
    parser.add_argument("--cache-dir", default="repos/cache", help="Git clone cache directory.")
    parser.add_argument("--worktree-dir", default="repos/checkouts", help="Per-task checkout directory.")
    parser.add_argument("--skip-fetch", action="store_true", help="Do not fetch when clone already exists.")
    parser.add_argument(
        "--clone-filter",
        default="blob:none",
        help="Git partial-clone filter for missing repositories. Use '' for a full clone.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    project_root = Path.cwd()
    arrow_path = Path(args.dataset_arrow)
    rows = read_arrow_rows(arrow_path)
    repos = args.repos or ([args.repo] if args.repo else ["psf/requests"])
    selected = [row for row in rows if row["repo"] in set(repos)]
    if args.limit is not None:
        selected = selected[: args.limit]
    if not selected:
        raise SystemExit(f"No tasks found for repos {repos} in {arrow_path}")

    cache_dir = (project_root / args.cache_dir).resolve()
    worktree_dir = (project_root / args.worktree_dir).resolve()
    cache_dir.mkdir(parents=True, exist_ok=True)
    worktree_dir.mkdir(parents=True, exist_ok=True)

    output_path = (project_root / args.output).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    repo_caches: dict[str, Path] = {}
    for repo in sorted({row["repo"] for row in selected}):
        repo_cache = cache_dir / sanitize_repo(repo)
        ensure_clone(repo, repo_cache, skip_fetch=args.skip_fetch, clone_filter=args.clone_filter)
        repo_caches[repo] = repo_cache

    with output_path.open("w", encoding="utf-8") as fh:
        for row in selected:
            repo_cache = repo_caches[row["repo"]]
            checkout = worktree_dir / row["instance_id"]
            ensure_worktree(repo_cache, checkout, row["base_commit"])
            task = to_task_row(row, checkout, output_path.parent)
            fh.write(json.dumps(task, ensure_ascii=False) + "\n")

    print(f"Prepared {len(selected)} tasks for {', '.join(repos)}")
    print(f"Task file: {output_path}")


def read_arrow_rows(path: Path) -> list[dict]:
    with path.open("rb") as fh:
        table = ipc.RecordBatchStreamReader(fh).read_all()
    return table.to_pylist()


def ensure_clone(repo: str, repo_cache: Path, skip_fetch: bool, clone_filter: str) -> None:
    url = f"https://github.com/{repo}.git"
    if (repo_cache / ".git").exists():
        if not skip_fetch:
            run(["git", "-C", str(repo_cache), "fetch", "--all", "--tags"])
        return
    command = ["git", "clone"]
    if clone_filter:
        command.extend(["--filter", clone_filter, "--no-checkout"])
    command.extend([url, str(repo_cache)])
    run(command)


def ensure_worktree(repo_cache: Path, checkout: Path, commit: str) -> None:
    if (checkout / ".git").exists():
        return
    checkout.parent.mkdir(parents=True, exist_ok=True)
    run(["git", "-C", str(repo_cache), "worktree", "add", "--detach", str(checkout), commit])


def to_task_row(row: dict, checkout: Path, task_dir: Path) -> dict:
    return {
        "task_id": row["instance_id"],
        "repo": row["repo"],
        "repo_path": relative_or_absolute(checkout, task_dir),
        "base_commit": row["base_commit"],
        "issue": row["problem_statement"],
        "gt_patch": row["patch"],
        "runtime_setting": "static_only",
        "metadata": {
            "version": row.get("version", ""),
            "created_at": row.get("created_at", ""),
            "hints_text": row.get("hints_text", ""),
            "FAIL_TO_PASS": row.get("FAIL_TO_PASS", ""),
            "PASS_TO_PASS": row.get("PASS_TO_PASS", ""),
            "environment_setup_commit": row.get("environment_setup_commit", ""),
        },
    }


def relative_or_absolute(path: Path, base: Path) -> str:
    return Path(os.path.relpath(path, base)).as_posix()


def sanitize_repo(repo: str) -> str:
    return repo.replace("/", "__")


def run(command: list[str]) -> None:
    subprocess.run(command, check=True)


def run_capture(command: list[str]) -> str:
    result = subprocess.run(command, check=True, text=True, stdout=subprocess.PIPE)
    return result.stdout


if __name__ == "__main__":
    main()
