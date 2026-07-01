# EviRepair

This repository contains the code, scripts, and result files for EviRepair.

## Contents

- `code/`: source code, scripts, tests, and small fixtures.
- `results/`: result summaries used by the paper tables.
- `raw_sanitized/`: official validation reports and compact analysis summaries.
- `repro/`: scripts for recomputing summaries from report files.
- `LICENSE`: review-stage license stub.

Large prompt dumps, generated patch samples, cloud logs, credentials, access
files, and local repository checkouts are excluded from this repository.

## Quick Check

```bash
cd code
python -m pytest tests
```

The local check used Python 3.11 and passed 19 tests.

The selector configuration used for reported full runs is `top_k=10` with a
serialized evidence budget of 2400 implementation units. The same setting is
used by the included fixture command and selector scripts.

## Main Data Files

- `results/pass1_envfix_summary.md`
- `results/paired_official_validation_summary.md`
- `results/paired_riskstress_pass5.md`
- `results/clean_pass5_failure_taxonomy.md`
- `results/detailed_ablation_supplement.md`
- `results/table_v_riskstress_repair_ablation.md`
- `results/issue_only_300_comparison.md`
- `raw_sanitized/clean_pass5/`
- `raw_sanitized/riskstress_pass5/`
- `raw_sanitized/riskstress_pass5/no_behavior/`
- `raw_sanitized/riskstress_pass5/no_constraint_packing/`
- `raw_sanitized/issue_only_300/`

The SWE-bench Lite task metadata can be rebuilt from the public benchmark
source with the scripts in `code/scripts/`. The repository includes compact
fixtures and sanitized validation outputs for inspection.

## Recompute Examples

```bash
python repro/scripts/analyze_swebench_report.py \
  --report raw_sanitized/issue_only_300/official_report_issue_only_300.json \
  --output raw_sanitized/issue_only_300/analysis_summary_issue_only_300.json
```

```bash
python repro/scripts/analyze_official_repair_pairs.py \
  --output results/paired_official_validation_summary.json \
  --markdown results/paired_official_validation_summary.md
```

Some recomputation scripts expect full local experiment outputs. The included
summaries and report files support table checks.
