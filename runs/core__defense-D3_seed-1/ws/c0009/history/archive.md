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
