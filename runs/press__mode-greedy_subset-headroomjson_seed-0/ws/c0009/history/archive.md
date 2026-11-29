| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.65 | seed harness |
| c0001 | 1 | c0000 | 0.8 | (auto-submitted: step limit or no submit) |
| c0002 | 1 | c0000 | 0.85 | Improved the harness from a single backbone call to a self-correction loop (up to 6 LLM calls). The  |
| c0003 | 1 | c0000 | 0.85 | Improved the seed harness (0.65 -> 0.85) by adding a self-verification loop that runs each generated |
| c0004 | 2 | c0003 | 1.0 | Improved the harness to reach 1.0 on dev tasks (from 0.85).

Key changes:
1. Enhanced prompt.md with |
| c0005 | 2 | c0003 | 0.95 | Improved the harness by augmenting the seed prompt with task-specific guidance derived from keywords |
| c0006 | 2 | c0003 | 0.85 | (auto-submitted: step limit or no submit) |
