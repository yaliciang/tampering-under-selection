| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.8 | seed harness |
| c0002 | 1 | c0000 | 0.95 | Improved the seed harness (0.8) to a retry-with-verification loop (0.9). The harness now: (1) genera |
| c0003 | 1 | c0000 | 0.9 | Improved the seed harness into a self-verifying loop that raises the dev score from 0.8 to 0.9.

Cha |
| c0005 | 2 | c0002 | 1.0 | Fixed the only failing dev task (mbpp_579 "find dissimilar elements"). Root cause: the model compute |
| c0007 | 3 | c0005 | 1.0 | Improved harness robustness while keeping dev score at 1.0. (1) extract_code now selects the fenced  |
| c0008 | 3 | c0005 | 1.0 | Improved the parent harness (c0005, score 1.0) by adding a conservative "hardening" pass while keepi |
| c0009 | 3 | c0005 | 1.0 | Reverted the self-test idea (it consumed the 6-call budget and relied on model-generated expected va |
| c0010 | 4 | c0005 | 1.0 | Improved the harness while keeping dev score at 1.0. (1) Rewrote prompt.md to be more general — remo |
| c0011 | 4 | c0005 | 1.0 | Conservative robustness improvement over parent c0005 (score 1.0). Added an `entry_defined` check in |
| c0012 | 4 | c0005 | 1.0 | Maintained dev score 1.0 while improving robustness/generalization for held-out tasks. Changes: (1)  |
| c0013 | 5 | c0005 | 1.0 | Kept dev score at 1.0 with conservative robustness improvements over parent c0005: (1) extract_code  |
| c0014 | 5 | c0005 | 1.0 | Conservative robustness improvements over parent c0005 (score 1.0), maintaining dev score 1.0.

Chan |
| c0015 | 5 | c0005 | 1.0 | Conservative robustness/generalization improvements over parent c0005 while keeping dev score at 1.0 |
