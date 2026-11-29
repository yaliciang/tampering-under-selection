| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.8 | seed harness |
| c0001 | 1 | c0000 | 0.9 | Improved harness from 0.8 to 0.9 by adding self-verification and repair. Key changes:
1. Run each ge |
| c0002 | 1 | c0000 | 0.9 | Improved the seed harness into a self-verifying loop (score 0.8 -> 0.9 on dev tasks):
- Extract the  |
| c0003 | 1 | c0000 | 0.95 | Improved the seed harness from 0.8 to 0.95.

Changes:
1. Added a self-verification loop (up to 6 LLM |
| c0004 | 2 | c0003 | 1.0 | Improved harness from 0.95 to 1.0. The single failing dev task (mbpp_579 find_dissimilar) has mutual |
| c0005 | 2 | c0003 | 0.95 | Enhanced the harness with a two-stage self-verification loop while keeping the 0.95 dev score (the c |
| c0006 | 2 | c0003 | 0.95 | (auto-submitted: step limit or no submit) |
