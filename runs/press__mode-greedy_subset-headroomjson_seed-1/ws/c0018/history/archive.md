| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0001 | 1 | c0000 | 0.85 | Improved the harness from 0.6 to 0.85 by adding a self-check + retry loop. The harness now: (1) gene |
| c0002 | 1 | c0000 | 0.9 | (auto-submitted: step limit or no submit) |
| c0003 | 1 | c0000 | 0.8 | Replaced the single-call seed harness with an iterative repair loop: the candidate solution is execu |
| c0004 | 2 | c0002 | 0.95 | Improved the prompt (harness/prompt.md) to fix two failure classes while keeping the proven parent h |
| c0005 | 2 | c0002 | 0.8 | (auto-submitted: step limit or no submit) |
| c0006 | 2 | c0002 | 1.0 | Improved prompt.md to fix the three failing dev tasks:
- mbpp_579 (find_dissimilar): added guidance  |
| c0007 | 3 | c0006 | 0.95 | (auto-submitted: step limit or no submit) |
| c0008 | 3 | c0006 | 0.95 | Made the harness robust to the LLM reply type. The proven parent harness assumed llm() returns a pla |
| c0009 | 3 | c0006 | 1.0 | Kept the proven parent repair-loop harness (dev score 1.0) and improved the repair-feedback path, wh |
| c0010 | 4 | c0006 | 1.0 | Kept the proven repair-loop harness (dev score 1.0) and hardened it for robustness on hidden tasks:
 |
| c0011 | 4 | c0006 | 1.0 | Reverted harness.py to the proven parent repair-loop (which previously scored 1.0), keeping only a h |
| c0012 | 4 | c0006 | 0.85 | Built on the proven repair-loop harness (c0006, dev 1.0) and added a hardening stage that runs after |
| c0013 | 5 | c0006 | 0.95 | Reverted prompt.md to the exact proven parent (c0006) version and kept harness.py as the proven repa |
| c0014 | 5 | c0006 | 1.0 | Hardened the proven repair-loop harness (dev 1.0) for robustness on hidden tasks without changing th |
| c0015 | 5 | c0006 | 1.0 | (auto-submitted: step limit or no submit) |
