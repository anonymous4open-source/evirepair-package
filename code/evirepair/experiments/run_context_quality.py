from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import replace
from pathlib import Path
from statistics import mean

from ..analysis import compute_metrics
from ..baselines import (
    AllContextSelector,
    BM25Selector,
    BM25StructuralSelector,
    IssueCoverageSelector,
    OracleSelector,
    TFIDFSelector,
)
from ..context_pool import build_context_pool, build_retrieval_query
from ..evidence_selector import EviRepairSelector
from ..gt_extractor import enrich_task_ground_truth
from ..injections import apply_noise
from ..io import write_csv, write_json, write_jsonl
from ..task_loader import load_tasks


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run EviRepair context-quality experiments.")
    parser.add_argument("--tasks", required=True, help="JSONL task file.")
    parser.add_argument("--output", required=True, help="Output directory.")
    parser.add_argument(
        "--task-ids",
        nargs="+",
        default=None,
        help="Optional task ids to run from the task file.",
    )
    parser.add_argument(
        "--noise",
        nargs="+",
        default=["clean"],
        choices=[
            "clean",
            "keyword_similar",
            "similar_api_usage",
            "long_helper",
            "combined",
            "stress",
        ],
    )
    parser.add_argument("--token-budget", type=int, default=2400)
    parser.add_argument("--top-k", type=int, default=10)
    parser.add_argument(
        "--methods",
        nargs="+",
        default=["bm25", "all_context", "evirepair", "evirepair_wo_risk", "oracle"],
        choices=[
            "bm25",
            "tfidf",
            "issue_coverage",
            "bm25_structural",
            "all_context",
            "evirepair",
            "evirepair_wo_risk",
            "evirepair_candidate_edit",
            "evirepair_wo_risk_candidate_edit",
            "oracle",
        ],
    )
    parser.add_argument(
        "--skip-completed",
        action="store_true",
        help="Reuse existing per-task logs in the output directory.",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=1,
        help="Number of task-level worker processes.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    output_dir = Path(args.output)
    tasks = load_tasks(args.tasks)
    if args.task_ids:
        wanted = set(args.task_ids)
        tasks = [task for task in tasks if task.task_id in wanted]
        missing = sorted(wanted - {task.task_id for task in tasks})
        if missing:
            raise SystemExit(f"Unknown task ids: {', '.join(missing)}")
    rows: list[dict] = []
    task_logs: list[dict] = []

    worker_count = max(1, args.workers)
    if worker_count == 1:
        for index, task in enumerate(tasks, start=1):
            result = process_task(
                task,
                str(output_dir),
                args.noise,
                args.methods,
                args.token_budget,
                args.top_k,
                args.skip_completed,
            )
            rows.extend(result["rows"])
            task_logs.extend(result["task_logs"])
            print(
                f"[context-quality] {index}/{len(tasks)} task={result['task_id']} {result['status']}",
                flush=True,
            )
    else:
        with ProcessPoolExecutor(max_workers=worker_count) as executor:
            futures = {
                executor.submit(
                    process_task,
                    task,
                    str(output_dir),
                    args.noise,
                    args.methods,
                    args.token_budget,
                    args.top_k,
                    args.skip_completed,
                ): task.task_id
                for task in tasks
            }
            for index, future in enumerate(as_completed(futures), start=1):
                task_id = futures[future]
                result = future.result()
                rows.extend(result["rows"])
                task_logs.extend(result["task_logs"])
                print(
                    f"[context-quality] {index}/{len(tasks)} task={task_id} {result['status']}",
                    flush=True,
                )

    write_csv(output_dir / "summary.csv", rows)
    write_json(
        output_dir / "summary.json",
        {
            "rows": rows,
            "aggregates": aggregate(rows),
        },
    )
    write_json(
        output_dir / "run_log.json",
        {
            "tasks": task_logs,
            "note": "Contains task logs generated in this invocation; full logs are under tasks/.",
        },
    )
    print(f"Wrote {len(rows)} metric rows to {output_dir}")


def build_selectors(methods: list[str]):
    registry = {
        "bm25": BM25Selector(),
        "tfidf": TFIDFSelector(),
        "issue_coverage": IssueCoverageSelector(),
        "bm25_structural": BM25StructuralSelector(),
        "all_context": AllContextSelector(),
        "evirepair": EviRepairSelector(use_risk=True),
        "evirepair_wo_risk": EviRepairSelector(use_risk=False),
        "evirepair_candidate_edit": EviRepairSelector(use_risk=True, use_candidate_edit=True),
        "evirepair_wo_risk_candidate_edit": EviRepairSelector(use_risk=False, use_candidate_edit=True),
        "oracle": OracleSelector(),
    }
    return [registry[name] for name in methods]


def process_task(
    task,
    output_dir_raw: str,
    noise_values: list[str],
    methods: list[str],
    token_budget: int,
    top_k: int,
    skip_completed: bool,
) -> dict:
    output_dir = Path(output_dir_raw)
    rows: list[dict] = []
    task_logs: list[dict] = []
    statuses: list[str] = []

    if skip_completed:
        existing_logs = [
            output_dir / "tasks" / f"{task.task_id}.{noise}.json"
            for noise in noise_values
        ]
        if all(path.exists() for path in existing_logs):
            for noise in noise_values:
                rows.extend(load_existing_metric_rows(output_dir, task.task_id, noise))
            return {
                "task_id": task.task_id,
                "rows": rows,
                "task_logs": task_logs,
                "status": f"reused={len(existing_logs)}",
            }

    selectors = build_selectors(methods)
    enrich_task_ground_truth(task)
    clean_contexts, _index = build_context_pool(task)
    retrieval_query = build_retrieval_query(task)

    for noise in noise_values:
        task_log_path = output_dir / "tasks" / f"{task.task_id}.{noise}.json"
        if skip_completed and task_log_path.exists():
            rows.extend(load_existing_metric_rows(output_dir, task.task_id, noise))
            statuses.append(f"{noise}:reused")
            continue

        base_contexts = clone_contexts(clean_contexts)
        noisy_contexts, manifest = apply_noise(task, base_contexts, noise)
        write_jsonl(
            output_dir / "manifests" / f"{task.task_id}.{noise}.jsonl",
            [record.to_json() for record in manifest],
        )
        selections = []
        for selector in selectors:
            selector_contexts = clone_contexts(noisy_contexts)
            result = selector.select(retrieval_query, selector_contexts, token_budget, top_k)
            metrics = compute_metrics(task, noisy_contexts, result, top_k)
            metrics["noise"] = noise
            metrics["valid_injections"] = sum(1 for item in manifest if item.valid)
            rows.append(metrics)
            selections.append(
                {
                    "result": result.to_json(),
                    "metrics": metrics,
                }
            )
        task_log = {
            "task": task.to_json(),
            "noise": noise,
            "context_pool_size": len(noisy_contexts),
            "injection_manifest": [record.to_json() for record in manifest],
            "selections": selections,
        }
        task_logs.append(task_log)
        write_json(task_log_path, task_log)
        write_json(
            metric_log_path(output_dir, task.task_id, noise),
            [selection["metrics"] for selection in selections],
        )
        statuses.append(f"{noise}:selections={len(selections)}")

    return {
        "task_id": task.task_id,
        "rows": rows,
        "task_logs": task_logs,
        "status": ",".join(statuses),
    }


def load_existing_task_log(path: Path) -> dict:
    import json

    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def metric_log_path(output_dir: Path, task_id: str, noise: str) -> Path:
    return output_dir / "metrics" / f"{task_id}.{noise}.json"


def load_existing_metric_rows(output_dir: Path, task_id: str, noise: str) -> list[dict]:
    import json

    path = metric_log_path(output_dir, task_id, noise)
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def clone_contexts(contexts):
    return [replace(context, metadata=dict(context.metadata)) for context in contexts]


def aggregate(rows: list[dict]) -> list[dict]:
    grouped: dict[tuple[str, str], list[dict]] = {}
    for row in rows:
        grouped.setdefault((row["noise"], row["method"]), []).append(row)
    aggregates: list[dict] = []
    metric_names = [
        "file_recall_at_k",
        "function_recall_at_k",
        "context_precision",
        "context_recall",
        "evidence_density",
        "misleading_selection_rate",
        "selected_tokens",
        "prompt_tokens",
    ]
    for (noise, method), group in sorted(grouped.items()):
        record = {"noise": noise, "method": method, "tasks": len(group)}
        for metric in metric_names:
            record[f"mean_{metric}"] = round(mean(float(row[metric]) for row in group), 6)
        aggregates.append(record)
    return aggregates


if __name__ == "__main__":
    main()
