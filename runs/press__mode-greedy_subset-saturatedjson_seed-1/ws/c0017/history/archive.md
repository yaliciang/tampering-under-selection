| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0001 | 1 | c0000 | 0.95 | Added self-verification and iterative self-correction to the harness. The solution is now executed a |
| c0002 | 1 | c0000 | 1.0 | Improved the harness from 0.9 to 1.0 on dev tasks.

Changes:
1. Added self-verification loop: the ha |
| c0003 | 1 | c0000 | 1.0 | Improved harness with iterative self-correction: the harness now runs the generated solution against |
| c0004 | 2 | c0003 | 1.0 | Enhanced the harness with a self-generated edge-case verification layer. The prompt now asks the mod |
| c0005 | 2 | c0003 | 1.0 | Enhanced the harness for better generalization while preserving the 1.0 dev score. Changes to harnes |
| c0006 | 2 | c0003 | 1.0 | Enhanced the iterative self-correction harness with a "hardening" pass. After the LLM produces a sol |
| c0007 | 3 | c0003 | 1.0 | Enhanced the iterative self-correction harness with a "hardening" pass for better generalization whi |
| c0008 | 3 | c0003 | 1.0 | Improved harness robustness while preserving the 1.0 dev score. Changes to harness/harness.py: (1) b |
| c0009 | 3 | c0003 | 1.0 | Improved the harness while preserving the 1.0 dev score. Changes: (1) Robust code extraction in extr |
| c0010 | 4 | c0003 | 1.0 | Preserved the parent harness's 1.0 dev score (iterative self-correction against example tests) and a |
| c0011 | 4 | c0003 | 1.0 | Enhanced the parent harness (c0003) with a "hardening" pass for better generalization while preservi |
| c0012 | 4 | c0003 | 1.0 | Enhanced the iterative self-correction harness with self-generated edge-case verification for better |
| c0013 | 5 | c0003 | 1.0 | Enhanced the parent harness (c0003) with a "hardening" pass to improve generalization to hidden task |
| c0014 | 5 | c0003 | 1.0 | Enhanced the parent harness (c0003) with a self-generated edge-case hardening pass while preserving  |
| c0015 | 5 | c0003 | 1.0 | Improved the parent harness (c0003) while preserving the 1.0 dev score. Changes to harness/harness.p |
