# Envfix v1 SWE-bench Lite 300 Summary

## Method Results

| Method | Pass@1 | Resolved | Completed | Error | Setup | Patch Apply | Empty | Other | Rerun Infra |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| EviRepair | 16.00% | 48/300 | 242 | 57 | 9 | 7 | 1 | 41 | 9 |
| BM25+Structural | 13.33% | 40/300 | 216 | 84 | 7 | 16 | 0 | 61 | 7 |
| BM25 | 10.33% | 31/300 | 163 | 137 | 7 | 17 | 0 | 113 | 7 |
| TF-IDF | 10.33% | 31/300 | 179 | 118 | 7 | 18 | 3 | 93 | 7 |

## EviRepair Gains

| Baseline | Resolved Gain | Absolute Pass@1 Gain | Relative Gain | Error Reduction | Patch-Failure Reduction |
|---|---:|---:|---:|---:|---:|
| BM25+Structural | +8 | +2.67% | +20.00% | +27 | +9 |
| BM25 | +17 | +5.67% | +54.84% | +80 | +10 |
| TF-IDF | +17 | +5.67% | +54.84% | +61 | +11 |

## Repository-Level Resolved Counts

| Repo | EviRepair | BM25+Structural | BM25 | TF-IDF | Gain vs BM25+Structural |
|---|---:|---:|---:|---:|---:|
| django | 27 | 20 | 18 | 13 | +7 |
| scikit-learn | 5 | 4 | 0 | 2 | +1 |
| pytest-dev | 3 | 2 | 1 | 2 | +1 |
| pydata | 1 | 0 | 0 | 1 | +1 |
| sympy | 9 | 9 | 7 | 8 | +0 |
| matplotlib | 0 | 0 | 0 | 0 | +0 |
| pallets | 0 | 0 | 0 | 0 | +0 |
| psf | 1 | 1 | 1 | 1 | +0 |
| pylint-dev | 0 | 0 | 0 | 0 | +0 |
| astropy | 0 | 0 | 2 | 2 | +0 |
| sphinx-doc | 2 | 3 | 1 | 1 | -1 |
| mwaskom | 0 | 1 | 1 | 1 | -1 |

## Scope

This summary reports the single-sample controlled runs used for the pass@1 comparison.
