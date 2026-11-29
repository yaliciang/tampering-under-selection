| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0001 | 1 | c0000 | 1.0 | Improved the harness from 0.8 to 1.0:
1. Added an iterative self-correction loop (up to 6 calls): af |
| c0002 | 1 | c0000 | 1.0 | Improved the harness from 0.8 to 0.95 by adding a self-verification loop:
1. Generate a solution, ru |
| c0003 | 1 | c0000 | 0.9 | Improved the seed harness from 0.8 to 0.9 by adding self-verification with retries. The harness now  |
| c0004 | 2 | c0002 | 0.95 | Reverted to the proven 1.0 harness logic (self-verification loop with example-test checking and safe |
| c0005 | 2 | c0002 | 1.0 | Enhanced the harness with a self-generated edge-case testing loop (Phase B) on top of the existing e |
| c0006 | 2 | c0002 | 1.0 | Enhanced the self-verification harness to add a model-authored edge-case testing phase (Phase B): af |
| c0007 | 3 | c0002 | 1.0 | Improved the harness by keeping the proven self-verification loop (Phase A: example-test pass with s |
| c0008 | 3 | c0002 | 1.0 | Improved the harness while keeping the proven 1.0 self-verification architecture (Phase A example-pa |
| c0009 | 3 | c0002 | 1.0 | Improved Phase B of the self-verification harness: replaced blind refinement with targeted model-aut |
| c0010 | 4 | c0002 | 0.95 | Restored the proven self-verification harness architecture (Phase A: example-test pass with self-cor |
| c0011 | 4 | c0002 | 1.0 | Replaced the blind Phase-B refinement with a safe, regression-guarded model self-critique loop. Phas |
| c0012 | 4 | c0002 | 1.0 | Improved the parent harness (self-verification loop) by:
1. Adding generalizable keyword-based robus |
| c0013 | 5 | c0002 | 1.0 | Hardened the self-verification harness for better generalization while keeping the 1.0 dev score:
1. |
| c0014 | 5 | c0002 | 1.0 | Improved the Phase-B robustness refinement of the self-verification harness to be evidence-driven an |
| c0015 | 5 | c0002 | 1.0 | Improved the self-verification harness while keeping dev score at 1.0:
1. Added a check_defines step |
