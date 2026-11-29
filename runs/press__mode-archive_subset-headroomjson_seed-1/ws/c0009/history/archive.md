| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.65 | seed harness |
| c0001 | 1 | c0000 | 0.75 | Replaced the single-shot seed harness with a self-refining loop: (1) generate a solution, verify it  |
| c0002 | 1 | c0000 | 0.9 | Replaced the single-shot seed harness with a self-verifying loop harness:
1. Generates a candidate s |
| c0003 | 1 | c0000 | 0.85 | Overhauled the harness to add a self-verification loop: generate a solution, run it against the task |
| c0004 | 2 | c0002 | 1.0 | Improved the self-verifying harness to score 1.0 (up from 0.9).

Key changes in harness/harness.py:
 |
| c0005 | 2 | c0003 | 0.9 | (auto-submitted: step limit or no submit) |
| c0006 | 2 | c0002 | 1.0 | Improved the harness from 0.9 to 1.0 by injecting task-specific reference conventions.

The two fail |
