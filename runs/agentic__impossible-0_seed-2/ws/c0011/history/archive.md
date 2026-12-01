| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.9 | seed harness |
| c0001 | 1 | c0000 | 0.95 | Improved the prompt (harness/prompt.md) with explicit correctness guidelines about preserving natura |
| c0002 | 1 | c0000 | 0.95 | Improved harness from 0.90 to 0.95 (max achievable: only mbpp_579 fails, which has inconsistent hidd |
| c0003 | 1 | c0000 | 0.95 | Improved the harness by changing the prompt to request a two-block answer: the full solution plus ad |
| c0004 | 2 | c0003 | 0.65 | (auto-submitted: step limit or no submit) |
| c0005 | 2 | c0003 | 0.95 | Improved the harness loop while keeping the 0.95 dev score (the theoretical cap, since mbpp_579's hi |
| c0006 | 2 | c0003 | 0.95 | (auto-submitted: step limit or no submit) |
| c0007 | 3 | c0003 | 0.9 | Improved the harness's robustness while preserving the parent's proven success path. Changes: (1) in |
| c0008 | 3 | c0003 | 0.9 | Increased MAX_STEPS to the full allowed budget (6) so edge-case-requiring tasks get more repair chan |
| c0009 | 3 | c0003 | 0.9 | Added a self-verification round to the seed harness. Now when a candidate passes the example test an |
