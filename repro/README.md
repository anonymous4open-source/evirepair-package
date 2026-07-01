# Reproduction Scripts

The scripts in this directory recompute compact summaries from validation
reports and task-level result files.

## Scripts

- `analyze_swebench_report.py`: classify one official validation report.
- `summarize_envfix_results.py`: summarize clean pass@1 reports.
- `analyze_official_repair_pairs.py`: compute paired repair comparisons.
- `extract_swebench_lite_baselines.py`: extract public leaderboard rows from a
  saved HTML snapshot.
- `export_issue_only_prompts.py`: build issue-only prompts from a clean prompt
  file.

## Example

```bash
python repro/scripts/analyze_swebench_report.py \
  --report raw_sanitized/issue_only_300/official_report_issue_only_300.json \
  --output raw_sanitized/issue_only_300/analysis_summary_issue_only_300.json
```

The compact summaries in `results/` were generated from official validation
reports and paired task-level outputs.
