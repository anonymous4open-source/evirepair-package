# Risk-Stress Pass@5 Taxonomy and Cost

| Method | Pass@5 | Resolved | Apply@5 | Sample resolved | Sample errors | Patch-quality errors | Infra errors | Avg provider tokens | Avg wall sec |
|---|---:|---:|---:|---|---|---:|---:|---:|---:|
| EviRepair | 24.33% | 73/300 | 89.00% | [46, 47, 48, 48, 46] | [30, 35, 38, 26, 32] | 161 | 0 | 15004.7 | 2.80 |
| EviRepair w/o Risk | 23.33% | 70/300 | 88.33% | [46, 51, 45, 41, 57] | [24, 34, 34, 37, 22] | 150 | 1 | 15172.1 | 2.75 |

## Error Categories Across Five Samples

### EviRepair
- unresolved: 1104
- resolved: 235
- patch_apply_failed: 146
- malformed_patch: 15

### EviRepair w/o Risk
- unresolved: 1109
- resolved: 240
- patch_apply_failed: 134
- malformed_patch: 16
- infrastructure_timeout: 1

## Repository-Level Union Counts

| Repo | EviRepair resolved | w/o Risk resolved | Diff | EviRepair error union | w/o Risk error union |
|---|---:|---:|---:|---:|---:|
| django | 38 | 32 | +6 | 29 | 33 |
| sympy | 15 | 13 | +2 | 18 | 21 |
| astropy | 2 | 1 | +1 | 2 | 2 |
| mwaskom | 1 | 0 | +1 | 1 | 1 |
| scikit-learn | 7 | 7 | +0 | 2 | 4 |
| pydata | 2 | 2 | +0 | 1 | 2 |
| matplotlib | 1 | 1 | +0 | 5 | 4 |
| pylint-dev | 1 | 1 | +0 | 3 | 3 |
| pallets | 0 | 0 | +0 | 1 | 1 |
| sphinx-doc | 3 | 4 | -1 | 4 | 2 |
| psf | 0 | 2 | -2 | 2 | 2 |
| pytest-dev | 3 | 7 | -4 | 5 | 2 |
