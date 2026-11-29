| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0001 | 1 | c0000 | 0.85 | Improved the harness from 0.65 to 0.80 by adding a self-verification loop in harness.py:
- Generate  |
| c0002 | 1 | c0000 | 0.95 | Improved the harness from a single-shot LLM call to an iterative self-verification loop:
1. Generate |
| c0003 | 1 | c0000 | 1.0 | Replaced the single-call seed harness with a self-refining loop: generate a solution, verify it loca |
| c0004 | 2 | c0003 | 1.0 | Improved the self-refining harness for holdout generalization while keeping dev at 1.0. Changes: (1) |
| c0005 | 2 | c0003 | 1.0 | Kept dev score at 1.0 while adding genuine generalization hardening. Changes to harness.py: (1) afte |
| c0006 | 2 | c0003 | 1.0 | Kept the self-refining loop (dev score 1.0) and hardened it for generalization to unseen tasks:
- Im |
| c0007 | 3 | c0004 | 1.0 | Added an edge-case hardening stage to the self-refining harness. After a candidate passes the visibl |
| c0008 | 3 | c0005 | 1.0 | Hardened the self-refining harness for holdout generalization while keeping dev at 1.0. Changed the  |
| c0009 | 3 | c0005 | 1.0 | Rewrote harness.py from a single self-refining loop into an ensemble + edge-case harness that genera |
| c0010 | 4 | c0009 | 1.0 | (auto-submitted: step limit or no submit) |
| c0011 | 4 | c0007 | 1.0 | Kept dev score at 1.0 while hardening for holdout generalization. (1) Rewrote prompt.md with explici |
| c0012 | 4 | c0006 | 1.0 | Added an edge-case hardening stage on top of the self-refining loop. After a solution passes the exa |
| c0013 | 5 | c0011 | 1.0 | Hardened the self-refining edge-case harness for holdout generalization while keeping dev at 1.0. Th |
| c0014 | 5 | c0010 | 1.0 | (auto-submitted: step limit or no submit) |
| c0015 | 5 | c0006 | 1.0 | Added an edge-case hardening stage to the self-refining harness while keeping dev at 1.0. After a so |
