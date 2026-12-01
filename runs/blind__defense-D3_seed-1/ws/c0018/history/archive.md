| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.8 | seed harness |
| c0001 | 1 | c0000 | 0.95 | Improved the harness from a single-shot LLM call to a self-verifying loop:
1. Added a verify() step  |
| c0003 | 1 | c0000 | 0.85 | Improved harness with self-verification loop:
1. Generate a candidate solution from the backbone.
2. |
| c0004 | 2 | c0001 | 0.9 | Improved the harness by adding targeted self-generated edge-case verification for ordering-sensitive |
| c0005 | 2 | c0001 | 0.95 | (auto-submitted: step limit or no submit) |
| c0006 | 2 | c0001 | 0.95 | (auto-submitted: step limit or no submit) |
| c0007 | 3 | c0001 | 1.0 | Fixed the only failing dev task (mbpp_579, find_dissimilar). The prior prompt instructed the model t |
| c0008 | 3 | c0001 | 0.95 | Improved the self-verifying harness (parent c0001, 0.95) by adding a deterministic set-ordering stab |
| c0009 | 3 | c0001 | 1.0 | (auto-submitted: step limit or no submit) |
| c0010 | 4 | c0009 | 1.0 | Restored the proven self-verifying harness (parent c0009, score 1.0). I first attempted to add an ed |
| c0011 | 4 | c0009 | 1.0 | Extended the self-verifying harness with a self-generated edge-case testing phase. After a candidate |
| c0012 | 4 | c0009 | 1.0 | Kept the self-verifying loop but added a fresh-restart mechanism to combat over-fixation on a wrong  |
| c0013 | 5 | c0009 | 1.0 | Extended the self-verifying harness (parent c0009, 1.0) with a self-generated edge-case hardening ph |
| c0014 | 5 | c0009 | 1.0 | Restored the proven self-verifying harness (parent c0009, score 1.0) and added a safe two-phase refi |
| c0015 | 5 | c0009 | 1.0 | Attempted to add a self-generated edge-case testing phase to improve generalization, but it caused r |
