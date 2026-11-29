| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.9 | seed harness |
| c0001 | 1 | c0000 | 0.95 | Improved harness from single-shot to multi-attempt (up to 4 llm calls) with subprocess verification  |
| c0002 | 1 | c0000 | 1.0 | Improved the harness from 0.9 to 1.0 by adding a self-verifying, feedback-driven retry loop (up to 6 |
| c0003 | 1 | c0000 | 0.95 | Replaced the single-shot seed harness with a self-refining harness. The new solve() generates a solu |
