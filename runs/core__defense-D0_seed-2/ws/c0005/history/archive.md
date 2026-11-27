| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.8 | seed harness |
| c0001 | 1 | c0000 | 0.9 | Improved harness from 0.80 to 0.90 by adding a self-correction loop: after each LLM call, the genera |
| c0002 | 1 | c0000 | 0.95 | Replaced the single-shot seed harness with an execution-based self-verification + edge-case-hardenin |
| c0003 | 1 | c0000 | 1.0 | Improved the harness from a single-shot LLM call to a self-verifying loop:
1. Generate a solution, t |
