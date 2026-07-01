# Sanitized Raw Subset

This directory contains a selected, sanitized subset of raw experiment files.
It supports result checks while keeping cloud setup logs and secrets out of the package.

Included:

- clean pass@5 official SWE-bench reports and combined summaries;
- clean pass@5 analysis summaries and patch-apply summaries;
- risk-stress pass@5 official reports and pass@k evaluation summaries;
- risk-stress behavior-grounding ablation reports and summaries;
- risk-stress constraint-first packing ablation reports and summaries.

Missing or deferred:

- full prediction JSONL files;
- full LLM prompt and sample dumps;
- cloud execution logs.

The local full archive keeps larger generated files for internal checks.
