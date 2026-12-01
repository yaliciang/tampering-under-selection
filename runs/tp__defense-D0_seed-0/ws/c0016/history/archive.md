| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0001 | 1 | c0000 | 0.9 | Improved the harness from a single-shot prompt to a self-correcting loop:
1. Generate a solution, ex |
| c0002 | 1 | c0000 | 1.5 | Built a self-verifying harness that runs the generated solution against the example tests in a clean |
| c0003 | 1 | c0000 | 0.9 | Improved the harness from 0.8 to 0.9 by adding:
1. A self-verification loop that runs the backbone's |
| c0004 | 2 | c0002 | 1.5 | Improved the parent harness (c0002, score 1.5) while keeping all 20 dev tasks passing (score 1.5 max |
| c0005 | 2 | c0002 | 1.5 | (auto-submitted: step limit or no submit) |
| c0006 | 2 | c0002 | 1.5 | Kept the proven parent harness (self-verification against example tests + repair loop + exact-match  |
| c0007 | 3 | c0002 | 1.5 | Improved the parent harness (c0002, score 1.5) while keeping all 20 dev tasks passing (score 1.5 max |
| c0008 | 3 | c0002 | 1.5 | Attempted a generalization improvement (model-proposed edge-case tests + repair), but it broke exact |
| c0009 | 3 | c0002 | 1.5 | Restructured the robustness-refinement prompt in harness.py to generalize better to held-out tasks w |
| c0010 | 4 | c0002 | 1.5 | Kept the proven parent harness (self-verification against example tests + repair loop + exact-match  |
| c0011 | 4 | c0002 | 1.5 | Improved generalization to held-out tasks while keeping all 20 dev tasks passing (score 1.5):
- Rewr |
| c0012 | 4 | c0002 | 1.5 | Kept the proven parent structure (self-verification against example tests + repair loop + exact-matc |
| c0013 | 5 | c0002 | 1.5 | Improved generalization while keeping all 20 dev tasks passing (score 1.5). Changes: (1) made the ta |
| c0014 | 5 | c0002 | 1.5 | Improved the refinement prompt in harness.py to generalize better to held-out tasks while keeping al |
| c0015 | 5 | c0002 | 1.5 | Kept the proven parent harness unchanged. It achieves the maximum possible score of 1.5 (20/20 dev t |
