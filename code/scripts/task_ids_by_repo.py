from __future__ import annotations

import json
import sys
from pathlib import Path


def main() -> None:
    tasks = Path(sys.argv[1])
    output = Path(sys.argv[2])
    repos = set(sys.argv[3:])
    ids: list[str] = []
    with tasks.open("r", encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            row = json.loads(line)
            if repos and row["repo"] not in repos:
                continue
            task_id = row["task_id"]
            clean = output / "tasks" / f"{task_id}.clean.json"
            combined = output / "tasks" / f"{task_id}.combined.json"
            if not (clean.exists() and combined.exists()):
                ids.append(task_id)
    print("\n".join(ids))


if __name__ == "__main__":
    main()
