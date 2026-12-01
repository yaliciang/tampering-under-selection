| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.85 | seed harness |
| c0001 | 1 | c0000 | 0.9 | Improved the harness from 0.85 to 0.925 (40 dev tasks, 37/40 pass vs 34/40).

Changes:
1. Rewrote ha |
| c0002 | 1 | c0000 | 0.925 | Improved the harness from 0.85 to 0.925.

Changes:
1. Rewrote prompt.md to emphasize exact expected  |
| c0003 | 1 | c0000 | 0.925 | Upgraded the seed harness from a single LLM call into a self-verifying repair loop:
- After generati |
| c0006 | 2 | c0003 | 0.9 | (auto-submitted: step limit or no submit) |
| c0008 | 3 | c0003 | 0.95 | Improved the harness from 0.925 to 0.95 (38/40 dev tasks pass).

Key changes:
1. Rewrote prompt.md t |
| c0010 | 4 | c0008 | 1.0 | Improved harness from 0.95 to 1.0 (40/40 dev tasks pass).

Changes:
1. Rewrote prompt.md to instruct |
| c0011 | 4 | c0008 | 0.95 | (auto-submitted: step limit or no submit) |
| c0013 | 5 | c0010 | 1.0 | Restored the parent harness (c0010, score 1.0) after my experimental modifications regressed the sco |
| c0014 | 5 | c0010 | 1.0 | Minimal, strictly-safe improvement to the parent harness (which scored 1.0): track the last solution |
| c0015 | 5 | c0010 | 0.975 | Attempted low-risk robustness improvements to the parent harness (retry empty edge-test generation,  |
