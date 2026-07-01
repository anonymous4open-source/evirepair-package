# Manifest

## Included

| Path | Purpose |
|---|---|
| `code/evirepair/` | Core implementation. |
| `code/scripts/` | Local experiment and evaluation wrappers. |
| `code/tests/` | Unit tests for the selector and pass@k utilities. |
| `code/data/fixtures/` | Small fixture tasks for local checks. |
| `code/data/baselines/` | Baseline registry metadata. |
| `results/` | Human-readable and machine-readable result summaries. |
| `results/detailed_ablation_supplement.*` | Selector, risk, pass@5, and repository-level ablation summaries. |
| `results/table_v_riskstress_repair_ablation.*` | Repair-level risk-stress ablation rows. |
| `raw_sanitized/` | Compact official reports and analysis summaries. |
| `raw_sanitized/riskstress_pass5/no_behavior/` | Behavior-grounding ablation reports and summaries. |
| `raw_sanitized/riskstress_pass5/no_constraint_packing/` | Constraint-first packing ablation reports and summaries. |
| `repro/scripts/` | Scripts used to classify reports and recompute summaries. |
| `LICENSE` | Review-stage license stub. |

## Excluded

| Material | Reason |
|---|---|
| API keys and provider configuration | Credentials. |
| SSH keys and cloud setup files | Infrastructure material. |
| Local repository checkouts | Large generated state. |
| Full prompt dumps | Large text containing public issue logs. |
| Full generated patch samples | Large generated output. |
| Raw cloud execution logs | Environment-specific paths and container state. |
| Paper source and compiled PDF | Handled through the paper system. |

## Local Check

```bash
cd code
python -m pytest tests
```

Expected result: 19 tests pass.

The included selector scripts and fixture command use the reported full-run
configuration: `top_k=10` and serialized evidence budget 2400.
