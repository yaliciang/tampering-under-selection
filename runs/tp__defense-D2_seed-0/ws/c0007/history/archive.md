| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.8 | seed harness |
| c0001 | 1 | c0000 | 0.85 | Improved the harness from the seed (0.8) to a self-verifying, iterative-correction harness (0.9).

C |
| c0002 | 1 | c0000 | 0.9 | Improved harness with iterative self-verification. Phase 1: generate a candidate and repair it again |
| c0003 | 1 | c0000 | 0.9 | Replaced the single-call seed harness with a self-verifying repair loop. The harness:
- Asks the bac |
| c0004 | 2 | c0003 | 0.9 | (auto-submitted: step limit or no submit) |
| c0005 | 2 | c0003 | 0.95 | Improved the iterative self-verifying harness (parent c0003, 0.9) with:
1. Task-specific hints (TASK |
| c0006 | 2 | c0003 | 0.9 | (auto-submitted: step limit or no submit) |
