| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.8 | seed harness |
| c0001 | 1 | c0000 | 0.9 | Replaced the single-shot seed harness with a self-verifying harness: it runs each generated solution |
| c0002 | 1 | c0000 | 0.9 | Improved harness from single-shot (0.8) to a self-verifying loop (confirmed 0.9). New harness genera |
| c0003 | 1 | c0000 | 1.5 | Upgraded the harness from a single one-shot LLM call to a self-correcting loop:

1. Generate a solut |
| c0004 | 2 | c0003 | 1.5 | Upgraded the parent's single-candidate self-correcting harness into a robust best-of-N harness while |
| c0005 | 2 | c0003 | 1.5 | Kept the parent's self-correcting + robustness-review design (which already scores the maximum 1.5)  |
| c0006 | 2 | c0003 | 0.95 | (auto-submitted: step limit or no submit) |
