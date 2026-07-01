# Risk-Stress Repair Ablation

Setting: DeepSeek-Chat repair validation on 300 SWE-bench Lite tasks with risk-stress noise.

| Method | Pass@1 | Pass@5 | Apply@5 | Distr. |
|---|---:|---:|---:|---:|
| EviRepair | 48/300 | 73/300 | 89.00% | 0.049 |
| EviRepair w/o Risk Filtering | 48/300 | 70/300 | 88.33% | 0.108 |
| EviRepair w/o Behavior Grounding | 48/300 | 63/300 | 87.67% | 0.049 |
| EviRepair w/o Constraint-First Packing | 33/300 | 57/300 | 79.67% | 0.079 |

`Distr.` is the mean selected misleading-context ratio under the same `top_k=10`
selector setting and a serialized evidence budget of 2400 implementation units.

The largest drop occurs when constraint-first packing is removed. The result
shows that evidence ordering and budget allocation contribute to repair
stability in addition to relevance, support, behavior, and risk scores.
