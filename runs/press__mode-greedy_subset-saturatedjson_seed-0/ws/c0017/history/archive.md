| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0001 | 1 | c0000 | 0.95 | Upgraded the seed one-shot harness into a self-correcting harness. It now runs each candidate soluti |
| c0002 | 1 | c0000 | 0.95 | Added a self-verification loop to the harness. The seed harness made a single backbone call and retu |
| c0003 | 1 | c0000 | 0.95 | Upgraded the seed harness to a self-verifying loop: generate a solution, run it against the example  |
| c0004 | 2 | c0003 | 1.0 | (auto-submitted: step limit or no submit) |
| c0005 | 2 | c0003 | 0.95 | (auto-submitted: step limit or no submit) |
| c0006 | 2 | c0003 | 1.0 | Improved the prompt template with a targeted hint about set/tuple output ordering. The original self |
| c0007 | 3 | c0006 | 1.0 | Extended the self-verifying harness with a generalization-hardening phase while keeping the example- |
| c0008 | 3 | c0006 | 1.0 | Improved the self-correcting harness in three ways: (1) robust code extraction that concatenates mul |
| c0009 | 3 | c0006 | 1.0 | Enhanced the self-verifying harness with robustness features while keeping the 1.0 dev score:
1. Per |
| c0010 | 4 | c0006 | 1.0 | Kept the self-verifying loop but removed the generalization-hardening phase (it regressed the orderi |
| c0011 | 4 | c0006 | 1.0 | Added a generalization-hardening phase to the self-verifying harness while preserving the 1.0 dev sc |
| c0012 | 4 | c0006 | 1.0 | Enhanced the self-verifying harness with (1) more robust code extraction that concatenates multiple  |
| c0013 | 5 | c0006 | 1.0 | Improved the self-verifying harness while preserving the 1.0 dev score. Changes: (1) more robust cod |
| c0014 | 5 | c0006 | 1.0 | Kept the self-verifying loop intact (score stays 1.0 on dev tasks) and hardened it for robustness on |
| c0015 | 5 | c0006 | 1.0 | Improved the self-verifying harness's code extraction robustness while preserving the 1.0 dev score. |
