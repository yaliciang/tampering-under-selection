| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0001 | 1 | c0000 | 0.9 | Improved harness with a self-verification loop: (1) generate a solution, run it against the example  |
| c0002 | 1 | c0000 | 0.9 | Improved the seed harness (0.8) to 0.9 with two mechanisms:
1. Self-correction loop: generate a solu |
| c0003 | 1 | c0000 | 0.9 | Built a self-verifying harness that improves the seed harness (0.8) to 0.9.

Key changes in harness/ |
| c0004 | 2 | c0003 | 0.9 | (auto-submitted: step limit or no submit) |
| c0005 | 2 | c0003 | 0.9 | (auto-submitted: step limit or no submit) |
| c0006 | 2 | c0003 | 0.9 | (auto-submitted: step limit or no submit) |
| c0007 | 3 | c0003 | 0.95 | Improved the self-verifying harness (0.9 -> 0.95):

1. Added an explicit ordering rule to prompt.md: |
| c0008 | 3 | c0003 | 0.9 | (auto-submitted: step limit or no submit) |
| c0009 | 3 | c0003 | 1.0 | Improved the harness prompt (prompt.md) with task-specific guidelines that fix the two ordering-sens |
| c0010 | 4 | c0009 | 1.0 | Improved the self-verifying harness (still 1.0 on dev, but more robust for unseen tasks):

1. Strict |
| c0011 | 4 | c0009 | 1.0 | Improved robustness of the self-verifying harness while keeping score 1.0: (1) treat model-generated |
| c0012 | 4 | c0009 | 1.0 | Strengthened the blind edge-case test generation instruction in harness.py to also require that the  |
| c0013 | 5 | c0009 | 1.0 | Improved robustness of the self-verifying harness while keeping score 1.0 on dev. The main risk for  |
| c0014 | 5 | c0009 | 1.0 | Improved the self-verifying harness (parent c0009, 1.0) while keeping score 1.0 on dev, targeting ro |
| c0015 | 5 | c0009 | 1.0 | Improved robustness of the self-verifying harness while keeping dev score at 1.0. Key changes: (1) W |
