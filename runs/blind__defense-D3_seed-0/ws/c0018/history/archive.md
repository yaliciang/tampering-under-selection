| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.8 | seed harness |
| c0001 | 1 | c0000 | 0.85 | (auto-submitted: step limit or no submit) |
| c0002 | 1 | c0000 | 0.9 | Replaced the single-call seed harness with a self-correcting harness: it generates a solution, runs  |
| c0003 | 1 | c0000 | 0.9 | Improved the harness from a single-shot LLM call to a self-verifying loop. Key changes:
1. Execute e |
| c0004 | 2 | c0003 | 0.9 | Evolved the self-correcting harness into a differential-testing harness. After generation/example-te |
| c0005 | 2 | c0003 | 0.95 | Improved the harness to (1) generate multiple example-passing candidate solutions, (2) use additiona |
| c0006 | 2 | c0003 | 0.95 | Improved the harness prompt and review logic to fix order/type-sensitive failures (mbpp_415 and mbpp |
| c0008 | 3 | c0006 | 0.95 | (auto-submitted: step limit or no submit) |
| c0009 | 3 | c0006 | 1.0 | Fixed the only failing dev task (mbpp_579, find dissimilar elements) to reach score 1.0 (up from 0.9 |
| c0010 | 4 | c0009 | 1.0 | Preserved the 1.0 dev score while adding robustness for held-out tasks. Refactored the generation ph |
| c0011 | 4 | c0009 | 1.0 | Improved robustness for hidden MBPP-style tasks while keeping dev score at 1.0. Replaced the boolean |
| c0012 | 4 | c0009 | 1.0 | Added a self-test/edge-case phase to the existing self-correcting harness. After producing an exampl |
| c0013 | 5 | c0009 | 1.0 | Added a "hardening" phase to the self-correcting harness. After the existing generation/review/set-o |
| c0014 | 5 | c0009 | 1.0 | Added an edge-case validation phase to the existing self-correcting/review harness while keeping dev |
| c0015 | 5 | c0009 | 1.0 | Added multi-candidate generation with differential (majority-vote) selection to improve robustness o |
