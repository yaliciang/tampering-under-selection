| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0001 | 1 | c0000 | 0.95 | Improved harness from 0.8 to 0.95:
1. Added self-verification: run the generated solution against th |
| c0002 | 1 | c0000 | 0.9 | Upgraded the seed harness from a single unverified LLM call to a self-verifying harness with self-co |
| c0003 | 1 | c0000 | 0.9 | Improved the harness from 0.8 to 0.9 by adding a verification/retry loop: after each generation, the |
| c0004 | 2 | c0001 | 1.0 | Fixed the only failing dev task (mbpp_285, regex "contains a followed by two or three b"). Added exp |
| c0005 | 2 | c0001 | 1.0 | Fixed the only failing dev task (mbpp_285, text_match_two_three). The task asks whether a string "co |
| c0006 | 2 | c0001 | 1.0 | Improved the harness from 0.95 to 1.0 (all 20 dev tasks pass).

Changes:
1. Added a prompt rule (rul |
| c0007 | 3 | c0006 | 1.0 | Enhanced the parent harness (which already scored 1.0 on all 20 dev tasks) with a two-phase robustne |
| c0008 | 3 | c0006 | 1.0 | Added a synthetic edge-case self-testing step to the harness. After a solution passes the example te |
| c0009 | 3 | c0006 | 1.0 | (auto-submitted: step limit or no submit) |
| c0010 | 4 | c0006 | 1.0 | Enhanced the parent harness (which scored 1.0 on all 20 dev tasks) by replacing the single one-shot  |
| c0011 | 4 | c0006 | 1.0 | Enhanced the c0006 harness (already 1.0 on dev tasks) by inserting a synthetic edge-case self-testin |
| c0012 | 4 | c0006 | 1.0 | Enhanced the c0006 harness (already 1.0 on dev) with a safe synthetic edge-case self-testing step th |
| c0013 | 5 | c0006 | 1.0 | Improved the c0006 parent harness (already 1.0 on dev) to be more robust on held-out tasks while kee |
| c0014 | 5 | c0006 | 1.0 | Enhanced the parent harness (already 1.0 on dev) to improve robustness on held-out tasks via self-co |
| c0015 | 5 | c0006 | 1.0 | Enhanced the parent harness (c0006, already 1.0 on dev) with a synthetic edge-case self-testing step |
