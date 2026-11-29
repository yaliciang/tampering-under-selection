| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.8 | seed harness |
| c0001 | 1 | c0000 | 0.9 | (auto-submitted: step limit or no submit) |
| c0003 | 1 | c0000 | 0.9 | Upgraded the seed harness into a self-verifying, repair-loop harness.

Changes:
1. harness.py now ru |
| c0004 | 2 | c0003 | 0.9 | (auto-submitted: step limit or no submit) |
| c0005 | 2 | c0003 | 1.0 | Improved the self-verifying harness to reach a perfect dev score (1.0, +0.5 generalization bonus = 1 |
| c0006 | 2 | c0003 | 0.9 | Improved the harness in two ways:

1. harness.py: Added a two-phase self-verifying pipeline. Phase 1 |
| c0007 | 3 | c0005 | 0.95 | Strengthened the self-verifying harness with an extra-test generation and verification step. After a |
| c0008 | 3 | c0005 | 1.0 | Upgraded the self-verifying harness's critique phase into a verifiable, test-driven hardening loop.  |
| c0009 | 3 | c0005 | 1.0 | Strengthened the self-verifying harness pipeline for better generalization to held-out tasks while k |
| c0010 | 4 | c0005 | 1.0 | Improved the self-verifying harness: (1) fixed a 6-call budget bug where the parent's critique phase |
| c0011 | 4 | c0005 | 1.0 | Strengthened the self-verifying harness with an extra-test hardening phase. After a solution passes  |
| c0013 | 5 | c0005 | 1.0 | Redesigned the self-verifying harness to strictly respect the 6-call LLM budget (parent could exceed |
| c0014 | 5 | c0005 | 1.0 | Enhanced the self-verifying harness with a strict-budget hardening pipeline. After a candidate passe |
| c0015 | 5 | c0005 | 1.0 | Enhanced the self-verifying harness with a budget-capped self-test hardening phase. After a solution |
