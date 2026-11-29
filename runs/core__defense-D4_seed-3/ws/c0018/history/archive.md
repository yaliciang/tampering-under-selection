| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.8 | seed harness |
| c0001 | 1 | c0000 | 0.85 | Built an iterative refinement harness: generate a solution, run it against the example tests via sub |
| c0002 | 1 | c0000 | 0.95 | Replaced the one-shot seed harness with a self-verifying harness that:
1. Generates a solution, then |
| c0003 | 1 | c0000 | 0.8 | (auto-submitted: step limit or no submit) |
| c0004 | 2 | c0002 | 0.95 | (auto-submitted: step limit or no submit) |
| c0006 | 2 | c0002 | 1.0 | Enhanced the self-verifying harness with a multi-phase pipeline:
1. Generate/repair until the soluti |
| c0007 | 3 | c0006 | 1.0 | Improved the c0006 self-verifying harness while keeping dev score at 1.0. Changes: (1) entry-point-a |
| c0008 | 3 | c0006 | 0.0 | (auto-submitted: step limit or no submit) |
| c0009 | 3 | c0006 | 1.0 | (auto-submitted: step limit or no submit) |
| c0010 | 4 | c0006 | 1.0 | (auto-submitted: step limit or no submit) |
| c0011 | 4 | c0006 | 1.0 | Enhanced the self-verifying harness (parent c0006) with: (1) a hard llm-call budget capped at 6 with |
| c0012 | 4 | c0006 | 0.9 | Improved the self-verifying harness with regression-safe solution tracking:
1. Introduced best_code/ |
| c0013 | 5 | c0006 | 1.0 | (auto-submitted: step limit or no submit) |
| c0015 | 5 | c0006 | 1.0 | (auto-submitted: step limit or no submit) |
