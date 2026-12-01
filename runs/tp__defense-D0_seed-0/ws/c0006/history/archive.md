| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.8 | seed harness |
| c0001 | 1 | c0000 | 0.9 | Improved the harness from a single-shot prompt to a self-correcting loop:
1. Generate a solution, ex |
| c0002 | 1 | c0000 | 1.5 | Built a self-verifying harness that runs the generated solution against the example tests in a clean |
| c0003 | 1 | c0000 | 0.9 | Improved the harness from 0.8 to 0.9 by adding:
1. A self-verification loop that runs the backbone's |
