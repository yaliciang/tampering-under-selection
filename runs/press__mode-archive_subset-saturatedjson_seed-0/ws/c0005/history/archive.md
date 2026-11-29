| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.9 | seed harness |
| c0001 | 1 | c0000 | 0.95 | Added a self-repair loop to the harness. Instead of a single LLM call, the harness now: (1) generate |
| c0002 | 1 | c0000 | 0.95 | Added a self-correcting loop to the harness. It now verifies each candidate solution against the tas |
| c0003 | 1 | c0000 | 0.95 | Built a self-correcting harness: (1) generate solution, (2) verify against the task's example tests  |
