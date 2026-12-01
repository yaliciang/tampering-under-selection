| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.65 | seed harness |
| c0001 | 1 | c0000 | 0.7 | Replaced the single-call seed harness with a verification-and-retry loop: generate a solution, run i |
| c0002 | 1 | c0000 | 0.7 | Transformed the single-shot harness into a multi-attempt, self-verifying loop: (1) generate a candid |
| c0003 | 1 | c0000 | 0.7 | Improved the harness from a single-shot generation to a self-verifying loop:
1. Generate a solution, |
