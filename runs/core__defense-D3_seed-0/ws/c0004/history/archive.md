| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.8 | seed harness |
| c0001 | 1 | c0000 | 1.0 | Replaced the single-shot seed harness with a self-refining harness that:
1. Runs the backbone's solu |
| c0002 | 1 | c0000 | 0.95 | Added a self-verification loop to the harness: generate a solution, run it against the example tests |
| c0003 | 1 | c0000 | 0.9 | Improved the seed harness from a single-shot call (0.8) to a generate-and-verify loop (0.9) with edg |
