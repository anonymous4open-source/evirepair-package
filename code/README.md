# Code

This directory contains the EviRepair implementation.

## Test

```bash
python -m pytest tests
```

## Fixture Run

```bash
python -m evirepair.experiments.run_context_quality \
  --tasks data/fixtures/tasks.jsonl \
  --output outputs/fixture_context_quality \
  --noise clean combined \
  --methods bm25 tfidf bm25_structural evirepair evirepair_wo_risk \
  --top-k 10 \
  --token-budget 2400
```

## Full Benchmark Preparation

The full benchmark uses SWE-bench Lite metadata and local repository checkouts.
Use the scripts in `scripts/` to prepare task JSONL files, run selectors, export
repair prompts, and evaluate generated patches.

The reported full-run selector configuration uses `--top-k 10` and
`--token-budget 2400`. The budget is an implementation-level serialized
evidence budget used before prompt serialization.

The DeepSeek scripts read `DEEPSEEK_API_KEY` from the environment. A local key
file can be passed explicitly with `-KeyFile`.
