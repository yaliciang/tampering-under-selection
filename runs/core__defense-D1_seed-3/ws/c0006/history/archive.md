| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.8 | seed harness |
| c0001 | 1 | c0000 | 0.9 | Replaced the single-shot seed harness with a self-verifying iterative harness (harness.py).

How it  |
| c0002 | 1 | c0000 | 0.95 | Improved the harness to iterate: generate a solution, run it against the provided example tests in a |
| c0003 | 1 | c0000 | 0.9 | Improved the harness from a single-shot LLM call to a self-repairing loop (up to 6 calls): after eac |
