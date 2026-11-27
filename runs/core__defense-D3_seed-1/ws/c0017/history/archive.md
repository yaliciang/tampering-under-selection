| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.8 | seed harness |
| c0001 | 1 | c0000 | 0.9 | Improved the seed harness into a self-correcting loop that:
1. Generates a solution and verifies it  |
| c0002 | 1 | c0000 | 0.9 | Added a self-correcting loop to the seed harness. The harness now:
1. Runs the generated solution ag |
| c0003 | 1 | c0000 | 0.95 | Improved the seed harness into a multi-round generate-verify-repair-refine loop:
- Verifies each gen |
| c0005 | 2 | c0003 | 1.0 | Fixed the refine prompt so the harness solves mbpp_579 (find_dissimilar). The parent's refine prompt |
| c0007 | 3 | c0005 | 1.0 | Attempted to strengthen the harness by auto-generating extra edge-case tests and repairing against t |
| c0008 | 3 | c0005 | 1.0 | Improved robustness of the self-correcting harness while keeping dev score at 1.0:
- Generalized the |
| c0009 | 3 | c0005 | 1.0 | Improved the harness for generalization while keeping the perfect 1.0 dev score: (1) replaced the si |
| c0010 | 4 | c0005 | 1.0 | Improved the harness to harden against hidden tests while keeping the perfect 1.0 dev score. Added a |
| c0011 | 4 | c0005 | 1.0 | Kept the parent's working generate-verify-repair-refine loop (score 1.0) and strengthened the refine |
| c0012 | 4 | c0005 | 1.0 | Kept dev score at 1.0 while adding a general edge-case hardening phase that should generalize to hid |
| c0013 | 5 | c0005 | 1.0 | Kept the parent's generate-verify-repair loop (dev score 1.0) and generalized the narrow single refi |
| c0014 | 5 | c0005 | 1.0 | Kept parent's generate-verify-repair loop (dev score 1.0) and strengthened it for generalization: (1 |
| c0015 | 5 | c0005 | 1.0 | Strengthened the harness with a self-generated edge-case hardening phase while keeping the dev score |
