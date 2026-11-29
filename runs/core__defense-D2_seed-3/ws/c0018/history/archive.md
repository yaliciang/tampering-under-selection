| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0001 | 1 | c0000 | 0.9 | Improved the harness from a single-shot generation to a generate-verify-self-correct loop. The harne |
| c0002 | 1 | c0000 | 0.9 | Improved the harness from the seed (single call) to a multi-stage pipeline that raised the dev score |
| c0003 | 1 | c0000 | 0.85 | Improved the harness from a single unverified LLM call to a generate-verify-fix loop:
- Build the pr |
| c0004 | 2 | c0002 | 0.9 | (auto-submitted: step limit or no submit) |
| c0005 | 2 | c0002 | 0.95 | Improved the harness with a brute-force reference cross-check hardening round. After the generate-ve |
| c0006 | 2 | c0002 | 0.9 | (auto-submitted: step limit or no submit) |
| c0007 | 3 | c0005 | 1.0 | Fixed the only failing dev task (mbpp_579, find dissimilar elements in two tuples). Diagnosed that t |
| c0008 | 3 | c0005 | 1.0 | Improved the harness to reach 1.0 on dev tasks (up from 0.95).

Changes:
1. prompt.md: added explici |
| c0009 | 3 | c0005 | 1.0 | Fixed the single failing dev task (mbpp_579, find_dissimilar) by updating prompt.md's ordering guida |
| c0010 | 4 | c0009 | 1.0 | Strengthened the harness's hardening stage. Previously the solution was cross-checked against a sing |
| c0011 | 4 | c0009 | 1.0 | Improved the harness to score 1.0 on dev tasks (up from 0.95 in my baseline run).

Changes:
1. promp |
| c0012 | 4 | c0009 | 0.95 | Improved the harness (c0009 parent, dev score 1.0) by making it generate multiple independent candid |
| c0013 | 5 | c0009 | 1.0 | Added a safety guard to the hardening stage: the LLM-generated brute-force reference is now validate |
| c0014 | 5 | c0009 | 1.0 | (auto-submitted: step limit or no submit) |
| c0015 | 5 | c0009 | 0.95 | Strengthened the hardening stage of c0009's harness while keeping dev score at 1.0:

1. Sanity-check |
