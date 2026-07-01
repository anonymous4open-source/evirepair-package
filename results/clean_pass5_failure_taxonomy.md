# Clean Pass@5 Failure Taxonomy and Repository Breakdown

This analysis uses the five clean official SWE-bench Lite validation samples for EviRepair and BM25+structure.
Task-level categories are mutually exclusive. Sample-level categories count all 1,500 generated attempts per method.

## Headline

| Method | Pass@5 | Resolved union | Official error seen | Patch apply@5 | Parse@5 |
|---|---:|---:|---:|---:|---:|
| EviRepair | 25.33% | 76/300 | 72 | 87.33% | 100.00% |
| BM25+structure | 19.67% | 59/300 | 102 | 81.33% | 100.00% |

## Task-Level Outcome Categories

| Method | Resolved at least once | Unresolved all attempts | Mixed unresolved/error | Error all attempts | Empty/incomplete |
|---|---:|---:|---:|---:|---:|
| EviRepair | 76 | 162 | 55 | 7 | 0 |
| BM25+structure | 59 | 147 | 77 | 17 | 0 |

## Sample-Level Failure Categories

| Method | Resolved attempts | Unresolved attempts | Patch apply failed | Malformed patch | Infrastructure |
|---|---:|---:|---:|---:|---:|
| EviRepair | 248 | 1082 | 156 | 14 | 0 |
| BM25+structure | 181 | 1051 | 253 | 15 | 0 |

## Focus Repositories

| Repo | Method | Tasks | Resolved@5 | Never resolved | Error seen | Resolved attempts | Error attempts |
|---|---|---:|---:|---:|---:|---:|---:|
| astropy | EviRepair | 6 | 3 | 3 | 2 | 7 | 6 |
| astropy | BM25+structure | 6 | 2 | 4 | 0 | 5 | 0 |
| matplotlib | EviRepair | 23 | 0 | 23 | 5 | 0 | 13 |
| matplotlib | BM25+structure | 23 | 1 | 22 | 3 | 4 | 6 |
| sphinx-doc | EviRepair | 16 | 4 | 12 | 2 | 17 | 4 |
| sphinx-doc | BM25+structure | 16 | 4 | 12 | 7 | 17 | 21 |
| pytest-dev | EviRepair | 17 | 4 | 13 | 4 | 14 | 7 |
| pytest-dev | BM25+structure | 17 | 4 | 13 | 5 | 7 | 13 |

## Interpretation

- EviRepair's clean pass@5 advantage is not caused by parsing: both methods reached 100% parse@5.
- EviRepair improves patch applicability and validation success: patch apply@5 is 87.33% versus 81.33%, and validation pass@5 is 76/300 versus 59/300.
- Astropy and Matplotlib remain difficult at end-to-end repair level even when selector diagnostics improve; the paper should present them as hard cases.
- Sphinx and Pytest should be discussed separately: selector-level evidence improved, but official repair can still fail because generated patches do not satisfy hidden tests.
