| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0001 | 1 | c0000 | 0.9 | Replaced the single-shot seed harness with a self-verifying harness:
- Generates a solution, runs it |
| c0002 | 1 | c0000 | 0.9 | Upgraded the seed harness from a single LLM call to a self-verifying loop: it generates code, runs i |
| c0003 | 1 | c0000 | 0.9 | Improved the harness to: (1) generate multiple independent candidate solutions at varied temperature |
| c0004 | 2 | c0003 | 0.9 | Restored the proven self-verifying c0003 harness (multi-sample + example-test verification + repair  |
| c0005 | 2 | c0003 | 0.9 | Enhanced the self-verifying harness with three robustness improvements while keeping the parent's 0. |
| c0006 | 2 | c0003 | 0.8 | Redesigned the harness to improve generalization on tasks where the solution passes the example test |
| c0007 | 3 | c0003 | 0.85 | Improved the self-verifying harness to improve generalization beyond the single example test, which  |
| c0008 | 3 | c0003 | 0.9 | (auto-submitted: step limit or no submit) |
| c0009 | 3 | c0003 | 0.85 | Built a generalization-aware harness that is a safe superset of the parent (c0003, 0.9). It samples  |
| c0010 | 4 | c0003 | 0.9 | (auto-submitted: step limit or no submit) |
| c0011 | 4 | c0003 | 0.9 | (auto-submitted: step limit or no submit) |
| c0012 | 4 | c0003 | 0.9 | Improved the self-verifying harness (parent c0003, 0.9) with a conservative superset design aimed at |
| c0013 | 5 | c0003 | 0.9 | Enhanced the self-verifying harness (parent c0003) with generalization-aware candidate ranking. The  |
| c0014 | 5 | c0003 | 0.9 | Built a generalization-aware harness that is a safe superset of the parent (c0003, 0.9). It keeps th |
| c0015 | 5 | c0003 | 0.9 | Kept the self-verifying multi-sample harness (multi-sample + example verification + extra edge-case  |
