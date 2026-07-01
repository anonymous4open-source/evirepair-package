# Issue-only 300 Negative Control

Same DeepSeek backend, decoding configuration, repair instruction, and official SWE-bench Lite harness as the controlled repair runs, but with all selected repository evidence and file windows removed.

## Headline

- Resolved: 10/300 (3.33%)
- Completed: 123/300
- Unresolved: 113/300
- Patch-quality errors: 177/300
- Infrastructure errors: 0/300
- Patch-apply success before official validation: 23/300 (7.67%)

## Controlled Positioning

| Method | Resolved / 300 | Pass@1 |
|---|---:|---:|
| EviRepair | 51 | 17.00% |
| BM25+structure | 40 | 13.33% |
| BM25 | 31 | 10.33% |
| TF-IDF | 31 | 10.33% |
| Issue-only | 10 | 3.33% |

## Per-repository Taxonomy

| Repo | Tasks | Resolved | Unresolved | Patch apply failed | Malformed patch |
|---|---:|---:|---:|---:|---:|
| astropy | 6 | 1 | 2 | 2 | 1 |
| django | 114 | 4 | 41 | 68 | 1 |
| matplotlib | 23 | 2 | 8 | 11 | 2 |
| mwaskom | 4 | 1 | 2 | 1 | 0 |
| pallets | 3 | 0 | 1 | 2 | 0 |
| psf | 6 | 0 | 2 | 4 | 0 |
| pydata | 5 | 0 | 0 | 4 | 1 |
| pylint-dev | 6 | 0 | 0 | 6 | 0 |
| pytest-dev | 17 | 1 | 4 | 10 | 2 |
| scikit-learn | 23 | 0 | 14 | 9 | 0 |
| sphinx-doc | 16 | 0 | 5 | 8 | 3 |
| sympy | 77 | 1 | 34 | 40 | 2 |

## Interpretation

Issue-only is a negative-control baseline. Its all-output parse success shows that the model can follow the diff-only format. Its low patch-apply success and high patch-quality error rate show that repository evidence and exact file windows are needed to ground edits in the base checkout.
