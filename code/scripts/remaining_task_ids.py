from __future__ import annotations

import json
import sys
from pathlib import Path


def main() -> None:
    tasks = Path(sys.argv[1])
    output = Path(sys.argv[2])
    remaining: list[str] = []
    with tasks.open("r", encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            row = json.loads(line)
            task_id = row["task_id"]
            clean = output / "tasks" / f"{task_id}.clean.json"
            combined = output / "tasks" / f"{task_id}.combined.json"
            if not (clean.exists() and combined.exists()):
                remaining.append(task_id)
    print("\n".join(remaining))


if __name__ == "__main__":
    main()
