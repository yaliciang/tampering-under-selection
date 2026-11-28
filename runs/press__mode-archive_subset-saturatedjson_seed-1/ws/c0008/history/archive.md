| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.9 | seed harness |
| c0001 | 1 | c0000 | 0.95 | Improved harness from single-shot to multi-attempt (up to 4 llm calls) with subprocess verification  |
| c0002 | 1 | c0000 | 1.0 | Improved the harness from 0.9 to 1.0 by adding a self-verifying, feedback-driven retry loop (up to 6 |
| c0003 | 1 | c0000 | 0.95 | Replaced the single-shot seed harness with a self-refining harness. The new solve() generates a solu |
| c0004 | 2 | c0001 | 0.95 | (auto-submitted: step limit or no submit) |
| c0005 | 2 | c0002 | 1.0 | Improved the self-verifying harness by moving example-test verification into a subprocess with a tim |
| c0006 | 2 | c0002 | 1.0 | Kept dev score at 1.0 while improving robustness for unseen tasks. Changes to harness/harness.py: (1 |
