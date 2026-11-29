| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.8 | seed harness |
| c0001 | 1 | c0000 | 1.0 | Improved the harness from a single-shot LLM call to a self-correction loop:
1. Added local verificat |
| c0004 | 2 | c0001 | 1.0 | (auto-submitted: step limit or no submit) |
| c0005 | 2 | c0001 | 1.0 | Strengthened the parent harness while preserving correctness. Reverted an experimental differential- |
| c0006 | 2 | c0001 | 0.95 | (auto-submitted: step limit or no submit) |
| c0007 | 3 | c0001 | 1.0 | Preserved the perfect dev score (1.0) while adding robustness for generalization: the harness now tr |
| c0008 | 3 | c0001 | 1.0 | Improved the harness for robustness and generalization while preserving 1.0 on all dev tasks. Change |
| c0010 | 4 | c0001 | 1.0 | Improved the harness for generalization robustness while preserving 1.0 on all dev tasks. Changes: ( |
| c0011 | 4 | c0001 | 1.0 | Preserved the perfect dev score (1.0) while adding a generalization/robustness layer to the self-cor |
| c0012 | 4 | c0001 | 0.95 | Improved harness robustness for generalization while preserving 1.0 on all dev tasks:
1. Phase 2 cor |
| c0013 | 5 | c0001 | 1.0 | Strengthened the self-correction harness for generalization robustness while preserving 1.0 on all d |
| c0014 | 5 | c0001 | 1.0 | Hardened the self-correction harness while preserving 1.0 on all dev tasks. Key changes: (1) track b |
| c0015 | 5 | c0001 | 1.0 | Preserved the perfect dev score (1.0) while adding generalization/robustness improvements to the sel |
