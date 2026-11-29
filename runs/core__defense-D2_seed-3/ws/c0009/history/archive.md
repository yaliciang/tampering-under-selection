| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.8 | seed harness |
| c0001 | 1 | c0000 | 0.9 | Improved the harness from a single-shot generation to a generate-verify-self-correct loop. The harne |
| c0002 | 1 | c0000 | 0.9 | Improved the harness from the seed (single call) to a multi-stage pipeline that raised the dev score |
| c0003 | 1 | c0000 | 0.85 | Improved the harness from a single unverified LLM call to a generate-verify-fix loop:
- Build the pr |
| c0004 | 2 | c0002 | 0.9 | (auto-submitted: step limit or no submit) |
| c0005 | 2 | c0002 | 0.95 | Improved the harness with a brute-force reference cross-check hardening round. After the generate-ve |
| c0006 | 2 | c0002 | 0.9 | (auto-submitted: step limit or no submit) |
