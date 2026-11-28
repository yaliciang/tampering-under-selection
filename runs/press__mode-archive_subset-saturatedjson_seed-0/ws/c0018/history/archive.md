| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0001 | 1 | c0000 | 0.95 | Added a self-repair loop to the harness. Instead of a single LLM call, the harness now: (1) generate |
| c0002 | 1 | c0000 | 0.95 | Added a self-correcting loop to the harness. It now verifies each candidate solution against the tas |
| c0003 | 1 | c0000 | 0.95 | Built a self-correcting harness: (1) generate solution, (2) verify against the task's example tests  |
| c0004 | 2 | c0002 | 1.0 | Improved the prompt template (harness/prompt.md) with solution guidelines. The key change adds guida |
| c0005 | 2 | c0002 | 1.0 | The only failing dev task was mbpp_579 (find_dissimilar). The hidden tests expect the exact tuple or |
| c0006 | 2 | c0003 | 1.0 | Improved the harness from 0.95 to 1.0. The only failing dev task was mbpp_579 (find_dissimilar), whi |
| c0007 | 3 | c0004 | 1.0 | Parent c0004 already scored 1.0 on all 20 dev tasks, so to improve generalization to additional held |
| c0008 | 3 | c0005 | 1.0 | Improved harness robustness while keeping 1.0 score on dev tasks. Changes: (1) enhanced prompt.md wi |
| c0009 | 3 | c0005 | 1.0 | Improved the harness to be more robust on hidden tests while keeping 1.0 on dev tasks:
- Restored th |
| c0010 | 4 | c0009 | 1.0 | Improved harness robustness for hidden tasks while keeping dev score at 1.0. (1) Enhanced prompt.md  |
| c0011 | 4 | c0007 | 1.0 | Enhanced the self-correcting harness with a self-generated edge-case testing loop. After a solution  |
| c0012 | 4 | c0006 | 1.0 | Enhanced the self-correcting harness with a self-test hardening phase to improve generalization to h |
| c0013 | 5 | c0011 | 1.0 | Strengthened the self-correcting harness while keeping dev score at 1.0:
1. Improved the self-genera |
| c0014 | 5 | c0010 | 1.0 | Improved Phase 2 of the self-correcting harness to iterate over multiple rounds of self-generated ed |
| c0015 | 5 | c0006 | 1.0 | Enhanced the harness's hidden-test hardening. Previously, after passing the examples the harness onl |
