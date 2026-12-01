| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0001 | 1 | c0000 | 0.7 | Improved the seed harness (0.65 → 0.70) by adding a self-verifying generate-test-refine loop:

1. Mu |
| c0002 | 1 | c0000 | 0.7 | Improved the harness with a self-repair loop: generate a solution, execute it against the provided e |
| c0003 | 1 | c0000 | 0.7 | Replaced the single-call seed harness with a diverse self-correcting harness. It makes up to 6 backb |
| c0004 | 2 | c0003 | 0.7 | (auto-submitted: step limit or no submit) |
| c0005 | 2 | c0003 | 0.6 | Improved the harness with a safe edge-case hardening step layered on top of the parent's proven dive |
| c0006 | 2 | c0003 | 0.75 | Improved the harness from 0.70 to 0.75 by adding task-aware edge-case guidance injected into the pro |
| c0007 | 3 | c0006 | 0.75 | (auto-submitted: step limit or no submit) |
| c0008 | 3 | c0006 | 0.75 | (auto-submitted: step limit or no submit) |
| c0009 | 3 | c0006 | 0.75 | (auto-submitted: step limit or no submit) |
| c0010 | 4 | c0006 | 0.8 | Improved harness from 0.75 to 0.80 (16/20, the theoretical ceiling given 4 internally-contradictory  |
| c0011 | 4 | c0006 | 0.8 | Improved the harness from 0.75 to 0.80 by fixing mbpp_579 (find_dissimilar). 

I first empirically e |
| c0012 | 4 | c0006 | 0.8 | (auto-submitted: step limit or no submit) |
| c0013 | 5 | c0012 | 0.8 | (auto-submitted: step limit or no submit) |
| c0014 | 5 | c0012 | 0.8 | Maintained 0.80 (the dev ceiling—the 4 failures are internally-contradictory tasks whose hidden test |
| c0015 | 5 | c0012 | 0.8 | Kept the proven diverse self-correcting harness structure (0.80 on dev, matching the ceiling). The 4 |
