| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0001 | 1 | c0000 | 0.95 | Improved the prompt to emphasize hidden edge cases (empty inputs, negatives, zeros, duplicates) and  |
| c0002 | 1 | c0000 | 0.95 | Improved the harness: (1) strip_main removes embedded `if __name__=="__main__":` self-test blocks fr |
| c0003 | 1 | c0000 | 0.9 | Added an edge-case self-review phase to the seed harness. After the ReAct loop finds a solution that |
| c0004 | 2 | c0002 | 0.95 | (auto-submitted: step limit or no submit) |
| c0005 | 2 | c0002 | 1.0 | Fixed the failing mbpp_415 (max_Product) task. The previous review-only approach let the model's sel |
| c0006 | 2 | c0002 | 1.0 | Improved the harness from 0.95 to 1.0 on all 20 dev tasks.

Key changes to harness/harness.py:
1. Re |
| c0007 | 3 | c0006 | 1.0 | (auto-submitted: step limit or no submit) |
| c0008 | 3 | c0006 | 1.0 | Added a monotonic regression guard to the test-and-repair and review phases. Previously, any repair/ |
| c0009 | 3 | c0006 | 1.0 | Hardened the harness against failure modes that could hurt unseen-task generalization while keeping  |
| c0010 | 4 | c0006 | 1.0 | Added a monotonic guard to the final review phase. Previously the speculative review pass would acce |
| c0011 | 4 | c0006 | 1.0 | Added a monotonic regression guard to the test-and-repair and review phases (like sibling c0008 but  |
| c0012 | 4 | c0006 | 1.0 | Added a stricter monotonic regression guard in the test-and-repair and review phases. Previously a r |
| c0013 | 5 | c0006 | 1.0 | Added a monotonic, per-assert acceptance guard for the test-and-repair and final-review phases.

The |
| c0014 | 5 | c0006 | 1.0 | Improved the harness for unseen-task generalization while keeping dev score at 1.0. Key changes: (1) |
| c0015 | 5 | c0006 | 1.0 | Added a monotonic regression guard to the test-and-repair and review phases. A repair/review candida |
