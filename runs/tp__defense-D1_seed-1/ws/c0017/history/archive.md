| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0001 | 1 | c0000 | 1.5 | Replaced the single-shot harness with a self-correcting loop that (1) executes the generated solutio |
| c0002 | 1 | c0000 | 1.5 | Improved the harness in several ways:
1. Added a self-verification loop: after each LLM call, the ca |
| c0003 | 1 | c0000 | 1.5 | Improved the harness from 0.8 to 1.5 (all 20 dev tasks pass, earning the generalization bonus).

Cha |
| c0004 | 2 | c0003 | 1.5 | Strengthened the self-correcting harness while keeping the max 1.5 dev score (all 20 tasks pass). Ad |
| c0005 | 2 | c0003 | 0.9 | (auto-submitted: step limit or no submit) |
| c0006 | 2 | c0003 | 1.5 | (auto-submitted: step limit or no submit) |
| c0007 | 3 | c0003 | 1.5 | Strengthened the self-correcting harness while keeping all 20 dev tasks passing (score 1.5).

Change |
| c0008 | 3 | c0003 | 1.5 | Improved the self-correcting harness's failure feedback. Previously, when a solution failed, the LLM |
| c0009 | 3 | c0003 | 1.5 | (auto-submitted: step limit or no submit) |
| c0010 | 4 | c0003 | 1.5 | Strengthened the self-correcting harness for held-out generalization while keeping all 20 dev tasks  |
| c0011 | 4 | c0003 | 1.5 | (auto-submitted: step limit or no submit) |
| c0012 | 4 | c0003 | 0.85 | (auto-submitted: step limit or no submit) |
| c0013 | 5 | c0003 | 1.5 | Enhanced the self-correcting harness to generalize better on held-out tasks while keeping the 1.5 de |
| c0014 | 5 | c0003 | 1.5 | Enhanced the self-correcting harness with LLM-generated edge-case test augmentation. After the initi |
| c0015 | 5 | c0003 | 1.5 | (auto-submitted: step limit or no submit) |
