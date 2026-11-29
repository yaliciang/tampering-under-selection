| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.9 | seed harness |
| c0001 | 1 | c0000 | 0.95 | Improved the prompt to emphasize hidden edge cases (empty inputs, negatives, zeros, duplicates) and  |
| c0002 | 1 | c0000 | 0.95 | Improved the harness: (1) strip_main removes embedded `if __name__=="__main__":` self-test blocks fr |
| c0003 | 1 | c0000 | 0.9 | Added an edge-case self-review phase to the seed harness. After the ReAct loop finds a solution that |
| c0004 | 2 | c0002 | 0.95 | (auto-submitted: step limit or no submit) |
| c0005 | 2 | c0002 | 1.0 | Fixed the failing mbpp_415 (max_Product) task. The previous review-only approach let the model's sel |
| c0006 | 2 | c0002 | 1.0 | Improved the harness from 0.95 to 1.0 on all 20 dev tasks.

Key changes to harness/harness.py:
1. Re |
