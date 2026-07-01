# Issue-only 50-task Same-subset Comparison

Official SWE-bench Lite validation on the balanced 50-task issue-only subset.

| Method | Resolved | Resolved rate | Unresolved | Errors | Completed |
|---|---:|---:|---:|---:|---:|
| Issue-only | 4/50 | 8.0% | 18 | 28 | 22 |
| EviRepair | 6/50 | 12.0% | 36 | 8 | 42 |
| BM25+structure | 7/50 | 14.0% | 33 | 10 | 40 |

Issue-only removes all selected evidence and file windows while preserving the same task metadata and repair instruction style. Its low patch-apply rate (3/50) and 28 patch-quality errors indicate that issue text alone often leads the model to generate non-applicable diffs.
