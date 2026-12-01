| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.8 | seed harness |
| c0001 | 1 | c0000 | 1.0 | Improved harness from 0.8 to 1.0.

Changes:
1. Added a self-verification loop: the harness runs each |
| c0002 | 1 | c0000 | 0.95 | Improved the harness from a single-shot generator to a self-verifying, retry-based harness (score 0. |
| c0003 | 1 | c0000 | 0.9 | Improved the harness from a single backbone call to a multi-phase self-verifying loop:

1. Ask the b |
| c0004 | 2 | c0001 | 1.0 | Improved the harness while keeping a perfect 1.0 on dev tasks:
1. More robust code extraction: if no |
| c0005 | 2 | c0001 | 1.0 | Improved harness while keeping dev score at 1.0. Changes: (1) task-specific ordering/representation  |
| c0006 | 2 | c0001 | 1.0 | Robustness improvements to the harness while keeping dev score at 1.0: (1) extract_code now prefers  |
