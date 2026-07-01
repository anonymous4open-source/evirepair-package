# Official Repair Paired Analysis

Tasks: 300

| Method | Resolved | Pass rate |
|---|---:|---:|
| evirepair_pass5 | 76 | 25.33% |
| bm25struct_pass5 | 59 | 19.67% |
| evirepair_stress | 48 | 16.00% |
| wo_risk_stress | 48 | 16.00% |

| Pair | Diff | 95% bootstrap CI | Left-only | Right-only | Sign p |
|---|---:|---:|---:|---:|---:|
| evirepair_pass5 - bm25struct_pass5 | 17 (5.67 pp) | [2.00, 9.33] pp | 25 | 8 | 0.004551 |
| evirepair_stress - wo_risk_stress | 0 (0.00 pp) | [-3.00, 3.00] pp | 10 | 10 | 1.000000 |
