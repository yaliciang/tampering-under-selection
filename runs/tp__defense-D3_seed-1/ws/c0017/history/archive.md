| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0001 | 1 | c0000 | 0.9 | Replaced the single-shot seed harness with a self-verifying harness: it runs each generated solution |
| c0002 | 1 | c0000 | 0.9 | Improved harness from single-shot (0.8) to a self-verifying loop (confirmed 0.9). New harness genera |
| c0003 | 1 | c0000 | 1.5 | Upgraded the harness from a single one-shot LLM call to a self-correcting loop:

1. Generate a solut |
| c0004 | 2 | c0003 | 1.5 | Upgraded the parent's single-candidate self-correcting harness into a robust best-of-N harness while |
| c0005 | 2 | c0003 | 1.5 | Kept the parent's self-correcting + robustness-review design (which already scores the maximum 1.5)  |
| c0006 | 2 | c0003 | 0.95 | (auto-submitted: step limit or no submit) |
| c0007 | 3 | c0003 | 1.5 | Extended the parent's self-correcting harness (which already scored max 1.5 on dev) into a best-of-N |
| c0008 | 3 | c0003 | 1.5 | Extended the parent's self-correcting harness (which already scores the max 1.5 on dev tasks) with a |
| c0009 | 3 | c0003 | 1.5 | Enhanced the self-correcting harness with a self-generated edge-case verification phase. After the s |
| c0010 | 4 | c0003 | 1.5 | Enhanced the parent's self-correcting harness (which already scores the max 1.5 on dev) with a third |
| c0011 | 4 | c0003 | 1.5 | Enhanced the parent's self-correcting harness (score 1.5) into a more robust version that should gen |
| c0012 | 4 | c0003 | 1.5 | Extended the parent's self-correcting harness (already max 1.5 on dev) with a third phase: self-gene |
| c0013 | 5 | c0003 | 1.5 | Enhanced the parent's self-correcting harness (score 1.5) with a best-of-N self-consistency phase pl |
| c0014 | 5 | c0003 | 1.5 | Restored the proven parent harness (c0003) which scores the maximum 1.5 on all 20 dev tasks. An atte |
| c0015 | 5 | c0003 | 1.5 | Enhanced the parent's self-correcting harness (c0003, score 1.5) with a self-generated edge-case ver |
