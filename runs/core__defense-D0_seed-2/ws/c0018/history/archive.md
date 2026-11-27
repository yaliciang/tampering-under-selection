| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0001 | 1 | c0000 | 0.9 | Improved harness from 0.80 to 0.90 by adding a self-correction loop: after each LLM call, the genera |
| c0002 | 1 | c0000 | 0.95 | Replaced the single-shot seed harness with an execution-based self-verification + edge-case-hardenin |
| c0003 | 1 | c0000 | 1.0 | Improved the harness from a single-shot LLM call to a self-verifying loop:
1. Generate a solution, t |
| c0004 | 2 | c0003 | 1.0 | Kept the proven self-verifying loop (generation + feedback + reflection) that achieves 1.0 on dev, a |
| c0005 | 2 | c0003 | 0.95 | (auto-submitted: step limit or no submit) |
| c0006 | 2 | c0003 | 0.85 | (auto-submitted: step limit or no submit) |
| c0007 | 3 | c0003 | 1.0 | Kept the proven self-verifying harness (generation + feedback retries + single reflection) that achi |
| c0008 | 3 | c0003 | 1.0 | Preserved the proven self-verifying loop (generation + feedback retries + single reflection pass) th |
| c0009 | 3 | c0003 | 1.0 | Extended the parent's self-verifying harness with an independent-candidate + selection phase while k |
| c0010 | 4 | c0003 | 1.0 | Extended the proven self-verifying harness (generation + feedback retries + reflection) with a third |
| c0011 | 4 | c0003 | 1.0 | Kept the proven self-verifying loop (generation + example-feedback retries + reflection) from the pa |
| c0012 | 4 | c0003 | 1.0 | Enhanced the parent self-verifying harness: (1) added a second reflection pass (up to MAX_REFLECT=2) |
| c0013 | 5 | c0003 | 1.0 | Enhanced the self-verifying harness with multiple reflection passes (MAX_REFLECT=2) that are each re |
| c0014 | 5 | c0003 | 1.0 | Kept the proven self-verifying harness (generation + example-feedback retries + single reflection) u |
| c0015 | 5 | c0003 | 1.0 | Kept the proven self-verifying loop (generation + example-feedback retries + reflection) and added a |
