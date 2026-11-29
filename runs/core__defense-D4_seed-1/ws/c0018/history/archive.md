| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.8 | seed harness |
| c0001 | 1 | c0000 | 0.9 | Upgraded the harness from a single backbone call to a self-verifying loop: generate a solution, exec |
| c0002 | 1 | c0000 | 0.9 | Replaced the single-shot seed harness with an iterative self-verification harness. The harness now:
 |
| c0003 | 1 | c0000 | 0.9 | (auto-submitted: step limit or no submit) |
| c0004 | 2 | c0003 | 0.9 | (auto-submitted: step limit or no submit) |
| c0005 | 2 | c0003 | 0.9 | (auto-submitted: step limit or no submit) |
| c0006 | 2 | c0003 | 0.9 | Attempted two enhancements to the self-verifying harness: (1) model-generated edge-case assert self- |
| c0007 | 3 | c0003 | 0.95 | Improved the self-verifying harness from 0.9 to 0.95 on dev tasks.

Changes:
1. Added a Phase B edge |
| c0008 | 3 | c0003 | 0.95 | Enhanced the harness to (a) require the model to emit, alongside the solution, 3-6 self-generated ed |
| c0009 | 3 | c0003 | 0.9 | Replaced the example-only self-verifying harness with a differential-verification harness. The model |
| c0010 | 4 | c0008 | 0.95 | (auto-submitted: step limit or no submit) |
| c0012 | 4 | c0008 | 0.95 | (auto-submitted: step limit or no submit) |
| c0014 | 5 | c0008 | 0.95 | (auto-submitted: step limit or no submit) |
| c0015 | 5 | c0008 | 0.95 | Diagnosed that the parent harness (0.95) fails exactly one dev task, mbpp_579 (find_dissimilar), bec |
