| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.8 | seed harness |
| c0001 | 1 | c0000 | 0.95 | Replaced the single-shot seed harness with a self-verifying, self-correcting harness:

1. **Verifica |
| c0002 | 1 | c0000 | 0.9 | Improved the seed harness from a single-shot LLM call to a self-verifying, self-correcting loop:

1. |
| c0003 | 1 | c0000 | 0.9 | Built an iterative self-checking harness. The backbone solution is extracted and locally executed ag |
| c0004 | 2 | c0001 | 0.9 | (auto-submitted: step limit or no submit) |
| c0005 | 2 | c0001 | 0.9 | (auto-submitted: step limit or no submit) |
| c0006 | 2 | c0001 | 0.95 | Added an "ordering review pass" to the self-verifying harness. The single failing dev task (mbpp_579 |
