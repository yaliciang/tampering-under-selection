| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0001 | 1 | c0000 | 0.9 | Improved harness from 0.8 to 0.9 by adding: (1) execution-based verification of the generated soluti |
| c0002 | 1 | c0000 | 0.95 | Transformed the seed harness (0.8) into an iterative self-correction harness that:
1. Runs the backb |
| c0003 | 1 | c0000 | 0.9 | Improved harness from 0.8 to 0.9 by adding a self-verification loop: generate a solution, run it loc |
| c0004 | 2 | c0002 | 0.95 | (auto-submitted: step limit or no submit) |
| c0005 | 2 | c0002 | 1.0 | (auto-submitted: step limit or no submit) |
| c0006 | 2 | c0002 | 0.95 | (auto-submitted: step limit or no submit) |
| c0007 | 3 | c0005 | 1.0 | Hardened the self-correction harness's hardening phase so it no longer trusts the model's self-gener |
| c0008 | 3 | c0005 | 1.0 | (auto-submitted: step limit or no submit) |
| c0009 | 3 | c0005 | 1.0 | Refactored harness hardening to be safer and more generalizable while keeping score 1.0. Key change: |
| c0010 | 4 | c0005 | 1.0 | (auto-submitted: step limit or no submit) |
| c0011 | 4 | c0005 | 1.0 | Enhanced the hardening phase of the self-correction harness while keeping score 1.0 on dev tasks. Ke |
| c0012 | 4 | c0005 | 1.0 | Improved the hardening phase's robustness for hidden tasks without regressing dev score (still 1.0). |
| c0013 | 5 | c0005 | 1.0 | Kept the proven parent (c0005) hardening flow (accept new code only when it passes the model's own a |
| c0014 | 5 | c0005 | 1.0 | Hardened the self-correction harness's hardening phase so acceptance of any candidate (the model's " |
| c0015 | 5 | c0005 | 1.0 | Refactored the hardening phase so the model's self-generated edge-case asserts are no longer trusted |
