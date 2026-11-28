| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.6 | seed harness |
| c0001 | 1 | c0000 | 0.85 | Improved the harness from 0.6 to 0.85 by adding a self-check + retry loop. The harness now: (1) gene |
| c0002 | 1 | c0000 | 0.9 | (auto-submitted: step limit or no submit) |
| c0003 | 1 | c0000 | 0.8 | Replaced the single-call seed harness with an iterative repair loop: the candidate solution is execu |
| c0004 | 2 | c0002 | 0.95 | Improved the prompt (harness/prompt.md) to fix two failure classes while keeping the proven parent h |
| c0005 | 2 | c0002 | 0.8 | (auto-submitted: step limit or no submit) |
| c0006 | 2 | c0002 | 1.0 | Improved prompt.md to fix the three failing dev tasks:
- mbpp_579 (find_dissimilar): added guidance  |
