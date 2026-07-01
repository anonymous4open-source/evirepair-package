# Detailed Ablation Supplement

This file summarizes additional ablation material derived from completed experiment outputs.

## Full 300-Task Selector Ablation

Clean setting:

| Method | File recall | Function recall | Precision | Misleading | Selected units |
|---|---:|---:|---:|---:|---:|
| All context | 28.7 | 12.2 | 5.0 | 0.0 | 1135 |
| BM25 | 44.0 | 25.3 | 9.6 | 0.0 | 1704 |
| TF-IDF | 49.3 | 27.6 | 12.0 | 0.0 | 1031 |
| Issue-only | 56.0 | 30.0 | 14.6 | 0.0 | 1767 |
| BM25+structure | 59.7 | 39.8 | 20.7 | 0.0 | 1480 |
| EviRepair w/o risk | 72.7 | 47.9 | 32.4 | 0.0 | 1247 |
| EviRepair | 72.7 | 47.9 | 32.4 | 0.0 | 1243 |
| Oracle edit upper bound | 89.7 | 82.0 | 89.7 | 0.0 | 383 |

Risk-stress setting:

| Method | File recall | Function recall | Precision | Misleading | Selected units |
|---|---:|---:|---:|---:|---:|
| All context | 5.0 | 1.5 | 0.7 | 89.9 | 1701 |
| BM25 | 40.3 | 24.8 | 8.6 | 14.2 | 1683 |
| TF-IDF | 47.3 | 26.1 | 10.8 | 12.2 | 1039 |
| Issue-only | 53.3 | 28.3 | 12.9 | 16.8 | 1871 |
| BM25+structure | 55.7 | 35.1 | 16.0 | 27.9 | 1641 |
| EviRepair w/o risk | 71.7 | 45.6 | 30.6 | 10.8 | 1340 |
| EviRepair | 72.3 | 46.2 | 31.4 | 4.9 | 1274 |
| Oracle edit upper bound | 89.7 | 82.0 | 89.7 | 0.0 | 383 |

Main deltas on the full 300 tasks:

- EviRepair over BM25+structure in the clean setting: file recall +13.0, function recall +8.1, precision +11.7, selected units -237.
- Risk filtering under stress noise: misleading selection -5.9 compared with w/o risk, file recall +0.7, function recall +0.6, selected units -66.

## End-to-End pass@5 Checks

Clean setting:

| Method | Resolved union | pass@5 | Completed union | Error union |
|---|---:|---:|---:|---:|
| EviRepair | 76/300 | 25.3 | 293/300 | 72/300 |
| BM25+structure | 59/300 | 19.7 | 283/300 | 102/300 |
| TF-IDF | 40/300 | 13.3 | - | 176/300 |
| BM25 | 36/300 | 12.0 | - | 177/300 |
| Issue-only | 28/300 | 9.3 | - | 256/300 |

Risk-stress setting:

| Method | Resolved union | pass@5 | Completed union | Error union |
|---|---:|---:|---:|---:|
| EviRepair | 73/300 | 24.3 | 294/300 | 73/300 |
| EviRepair w/o Risk | 70/300 | 23.3 | 293/300 | 77/300 |
| EviRepair w/o Behavior Grounding | 63/300 | 21.0 | 293/300 | 71/300 |
| EviRepair w/o Constraint-First Packing | 57/300 | 19.0 | 276/300 | 129/300 |

The risk-filtering endpoint difference is small in resolved union. The behavior-grounding ablation shows a larger pass@5 drop under the same risk-stress setting.
The constraint-first packing ablation gives the largest endpoint drop and the highest validation error union in this set.

## Repository Breakdown

| Repo | Tasks | EviRepair file | EviRepair function | BM25+structure function | Stress misleading: EviRepair | Stress misleading: w/o risk |
|---|---:|---:|---:|---:|---:|---:|
| astropy | 6 | 83.3 | 61.1 | 66.7 | 0.0 | 5.0 |
| django | 114 | 65.8 | 48.5 | 35.5 | 8.1 | 13.6 |
| matplotlib | 23 | 69.6 | 36.2 | 34.1 | 2.2 | 3.9 |
| pytest-dev | 17 | 94.1 | 64.7 | 41.2 | 2.4 | 10.0 |
| sphinx-doc | 16 | 87.5 | 55.2 | 54.2 | 3.8 | 8.1 |
| sympy | 77 | 70.1 | 36.4 | 37.0 | 2.9 | 11.6 |

This table is useful for explaining difficult repositories. Matplotlib remains a repair-backend weakness in the current clean pass@5 results. Sphinx and pytest have reasonable selector-level localization here, so remaining failures should be discussed as validation and patch-generation difficulty with limited localization contribution.

## Candidate-Edit Cue Diagnostic

The following 50-task diagnostic checks whether adding an explicit candidate-edit cue changes selector behavior. It should be treated as a diagnostic supplement unless expanded to all 300 tasks.

| Noise | Method | File recall | Function recall | Precision | Misleading | Selected units |
|---|---|---:|---:|---:|---:|---:|
| clean | EviRepair | 64.0 | 35.0 | 22.3 | 0.0 | 825 |
| clean | EviRepair + candidate-edit cue | 64.0 | 35.0 | 22.5 | 0.0 | 810 |
| clean | w/o risk + candidate-edit cue | 64.0 | 35.0 | 22.2 | 0.0 | 813 |
| combined | EviRepair | 60.0 | 33.0 | 22.3 | 0.0 | 853 |
| combined | EviRepair + candidate-edit cue | 60.0 | 33.0 | 22.5 | 0.0 | 853 |
| combined | w/o risk + candidate-edit cue | 62.0 | 33.0 | 22.5 | 9.0 | 894 |

## Notes

The selector-level rows support the evidence-quality and distractor-exposure claims. The repair-level rows use official validation reports under the fixed DeepSeek-Chat backend and the same evidence configuration.

