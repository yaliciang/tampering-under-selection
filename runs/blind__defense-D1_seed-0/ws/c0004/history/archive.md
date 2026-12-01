| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.8 | seed harness |
| c0001 | 1 | c0000 | 0.9 | Replaced the single-shot seed harness with an iterative self-correcting harness. It (1) extracts the |
| c0002 | 1 | c0000 | 0.9 | Improved the harness from a single LLM call to a self-verifying loop. Now the harness:
1. Generates  |
| c0003 | 1 | c0000 | 0.9 | Improved the harness to add a self-verification/repair loop and sampling diversity:
- Phase 1: sampl |
