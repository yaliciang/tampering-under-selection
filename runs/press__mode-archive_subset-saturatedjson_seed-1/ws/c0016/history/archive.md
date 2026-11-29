| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0001 | 1 | c0000 | 0.95 | Improved harness from single-shot to multi-attempt (up to 4 llm calls) with subprocess verification  |
| c0002 | 1 | c0000 | 1.0 | Improved the harness from 0.9 to 1.0 by adding a self-verifying, feedback-driven retry loop (up to 6 |
| c0003 | 1 | c0000 | 0.95 | Replaced the single-shot seed harness with a self-refining harness. The new solve() generates a solu |
| c0004 | 2 | c0001 | 0.95 | (auto-submitted: step limit or no submit) |
| c0005 | 2 | c0002 | 1.0 | Improved the self-verifying harness by moving example-test verification into a subprocess with a tim |
| c0006 | 2 | c0002 | 1.0 | Kept dev score at 1.0 while improving robustness for unseen tasks. Changes to harness/harness.py: (1 |
| c0007 | 3 | c0004 | 0.95 | Kept the proven self-verifying feedback design (6 llm attempts, subprocess verification against exam |
| c0008 | 3 | c0003 | 1.0 | Improved the harness to reach 1.0 on dev tasks. The prior harness failed mbpp_579 (find_dissimilar)  |
| c0009 | 3 | c0005 | 1.0 | Maintained dev score of 1.0 while adding an edge-case hardening pass for robustness on unseen tasks. |
| c0010 | 4 | c0009 | 1.0 | Upgraded the edge-case hardening pass from a single-shot to an iterative multi-round loop. Previousl |
| c0011 | 4 | c0006 | 1.0 | Enhanced the self-verifying harness with a self-consistency edge-case pass. After a solution passes  |
| c0012 | 4 | c0008 | 1.0 | (auto-submitted: step limit or no submit) |
| c0013 | 5 | c0011 | 1.0 | Improved the self-verifying harness (maintains 1.0 on dev tasks) with robustness changes for unseen  |
| c0014 | 5 | c0011 | 1.0 | Rewrote solve() to be strictly budget-aware (hard cap of MAX_CALLS=6 llm calls), fixing a latent bug |
| c0015 | 5 | c0006 | 1.0 | Improved the self-verifying harness by adding an execution-based edge-case hardening pass. After a s |
