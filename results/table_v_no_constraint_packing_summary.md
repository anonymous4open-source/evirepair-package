# No Constraint-First Packing Ablation

Method: EviRepair w/o Constraint-First Packing

Setting: DeepSeek-chat repair validation under risk-stress noise, pass@5, 300 SWE-bench Lite tasks.

## Table V Row

| Method | Pass@1 | Pass@5 | Apply@5 | Distractor exposure |
| --- | ---: | ---: | ---: | ---: |
| EviRepair w/o Constraint-First Packing | 33/300 | 57/300 | 79.67% | 0.079 |

## Official Validation Samples

| Sample | Resolved | Unresolved | Errors | Completed |
| --- | ---: | ---: | ---: | ---: |
| 1 | 33 | 215 | 52 | 248 |
| 2 | 36 | 193 | 71 | 229 |
| 3 | 36 | 205 | 59 | 241 |
| 4 | 37 | 201 | 62 | 238 |
| 5 | 36 | 188 | 76 | 224 |

## Selector-Level Summary

| Metric | Value |
| --- | ---: |
| File recall | 0.530 |
| Function recall | 0.323 |
| Context precision | 0.192 |
| Evidence density | 0.218 |
| Distractor exposure | 0.079 |

## Interpretation

The ablation keeps the relevance, support, behavior, and risk scores, then replaces constraint-first packing with a simple global ranking under the same top-k and budget. It preserves moderate selector-level recall but produces a lower repair pass@5 and a high number of official validation errors. This supports the claim that packing order contributes to repair reliability and context retrieval quality.
