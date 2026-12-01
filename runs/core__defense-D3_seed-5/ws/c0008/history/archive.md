| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.8 | seed harness |
| c0001 | 1 | c0000 | 0.95 | Improved the harness to (1) use a stronger prompt emphasizing return types, element ordering, and ed |
| c0002 | 1 | c0000 | 0.9 | Built an iterative self-verifying harness. Instead of a single LLM call, the harness now: (1) genera |
| c0005 | 2 | c0001 | 0.95 | (auto-submitted: step limit or no submit) |
| c0006 | 2 | c0001 | 1.0 | Improved the prompt guidance to prevent the LLM from incorrectly sorting outputs. The failing task ( |
