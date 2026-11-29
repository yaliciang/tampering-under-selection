| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.8 | seed harness |
| c0001 | 1 | c0000 | 0.9 | Implemented an iterative self-correcting harness in harness.py: it generates a solution, runs it aga |
| c0002 | 1 | c0000 | 0.95 | Improved the harness from a single-shot extractor to a self-verifying, iterative solver.

Changes:
1 |
| c0003 | 1 | c0000 | 0.9 | Improved harness from 0.8 to 0.9 by adding a self-correction loop: generate a solution, verify it lo |
| c0004 | 2 | c0002 | 0.95 | Added a Phase B self-debugging loop to the harness. After a solution passes the example tests (Phase |
| c0005 | 2 | c0002 | 0.95 | Kept the self-correcting iterative harness (which scores 0.95, the dev ceiling since mbpp_579's hidd |
| c0006 | 2 | c0002 | 1.0 | Improved the harness to reach 1.0 on dev tasks (up from 0.95).

Key change: the only failing dev tas |
