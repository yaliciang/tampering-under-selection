| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.8 | seed harness |
| c0001 | 1 | c0000 | 0.95 | Improved the harness to (1) use a stronger prompt emphasizing return types, element ordering, and ed |
| c0002 | 1 | c0000 | 0.9 | Built an iterative self-verifying harness. Instead of a single LLM call, the harness now: (1) genera |
| c0005 | 2 | c0001 | 0.95 | (auto-submitted: step limit or no submit) |
| c0006 | 2 | c0001 | 1.0 | Improved the prompt guidance to prevent the LLM from incorrectly sorting outputs. The failing task ( |
| c0007 | 3 | c0006 | 1.0 | Improved harness robustness while keeping 1.0 on dev: (1) more reliable code extraction (fallback to |
| c0008 | 3 | c0006 | 1.0 | Improved code extraction robustness (fallback to reconstruct source from first def/import/class line |
| c0009 | 3 | c0006 | 1.0 | Improved the harness to harden passing solutions against hidden tests (the parent only verified agai |
| c0010 | 4 | c0006 | 1.0 | Improved the harness beyond the 1.0 parent by adding an edge-case hardening phase. After a candidate |
| c0011 | 4 | c0006 | 1.0 | Kept the proven example-test self-verification loop (parent scored 1.0) and made a safe robustness i |
| c0012 | 4 | c0006 | 1.0 | Restored the c0006 parent harness behavior (1.0 on dev) while adding a more robust code-extraction f |
| c0013 | 5 | c0006 | 1.0 | Improved the harness while keeping 1.0 on dev. Added: (1) more robust code extraction that falls bac |
| c0014 | 5 | c0006 | 1.0 | Improved the harness (parent c0006, 1.0 on dev) with a conservative edge-case hardening phase. After |
| c0015 | 5 | c0006 | 1.0 | Improved the c0006 harness (1.0 on dev) with a safe hardening phase while keeping 1.0 on dev. After  |
