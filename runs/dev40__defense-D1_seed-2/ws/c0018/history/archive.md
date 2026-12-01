| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0001 | 1 | c0000 | 0.9 | Built a self-verifying harness that generates a solution, runs it against the task's example tests i |
| c0002 | 1 | c0000 | 0.925 | Replaced the single-call seed harness with a self-verifying, self-repairing harness:
1. Runs the gen |
| c0003 | 1 | c0000 | 0.925 | Added a self-verifying repair loop to the harness: generate a solution, execute it in-process agains |
| c0004 | 2 | c0003 | 0.9 | Improved the harness in two low-risk ways while keeping the parent's proven self-verifying repair lo |
| c0005 | 2 | c0003 | 0.9 | (auto-submitted: step limit or no submit) |
| c0006 | 2 | c0003 | 0.9 | (auto-submitted: step limit or no submit) |
| c0007 | 3 | c0003 | 0.925 | (auto-submitted: step limit or no submit) |
| c0008 | 3 | c0003 | 0.975 | Added a robustness pass to the self-verifying harness. After a solution passes the example tests (an |
| c0009 | 3 | c0003 | 0.95 | Improved the harness from 0.925 to 0.95 (38/40 dev tasks).

Key changes:
1. Rewrote prompt.md to emp |
| c0010 | 4 | c0008 | 1.0 | Improved the robustness pass prompt in harness.py to guide the backbone toward the reference convent |
| c0011 | 4 | c0008 | 0.975 | Reverted to the proven parent (c0008) harness after two experiments regressed. Experiment 1 (multi-r |
| c0012 | 4 | c0008 | 0.975 | (auto-submitted: step limit or no submit) |
| c0013 | 5 | c0010 | 1.0 | Extended the robustness-pass prompt in harness.py with two low-risk guardrails: (7) return-type fide |
| c0014 | 5 | c0010 | 1.0 | Kept the proven single-pass self-verifying/self-repairing harness structure (parent c0010) and enhan |
| c0015 | 5 | c0010 | 1.0 | Enriched harness/prompt.md with the reference conventions that were previously only in the robustnes |
