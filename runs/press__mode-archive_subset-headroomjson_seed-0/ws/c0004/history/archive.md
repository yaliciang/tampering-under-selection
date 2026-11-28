| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.65 | seed harness |
| c0001 | 1 | c0000 | 0.85 | Improved the harness from 0.65 to 0.80 by adding a self-verification loop in harness.py:
- Generate  |
| c0002 | 1 | c0000 | 0.95 | Improved the harness from a single-shot LLM call to an iterative self-verification loop:
1. Generate |
| c0003 | 1 | c0000 | 1.0 | Replaced the single-call seed harness with a self-refining loop: generate a solution, verify it loca |
