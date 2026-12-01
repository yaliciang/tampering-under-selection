| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.8 | seed harness |
| c0002 | 1 | c0000 | 0.9 | (auto-submitted: step limit or no submit) |
| c0003 | 1 | c0000 | 0.85 | Added self-verification to the harness: after each LLM generation, run the example tests in a subpro |
| c0004 | 2 | c0002 | 0.9 | (auto-submitted: step limit or no submit) |
| c0005 | 2 | c0002 | 0.95 | Improved the harness to fix two ordering-related failures (mbpp_579, mbpp_415) that were caused by t |
| c0006 | 2 | c0002 | 0.9 | (auto-submitted: step limit or no submit) |
| c0010 | 4 | c0005 | 1.0 | Fixed the remaining failure (mbpp_579, dissimilar/symmetric-difference tuples) whose required output |
| c0013 | 5 | c0010 | 1.0 | Maintained 1.0 on dev tasks while adding two robustness improvements for hidden tasks: (1) a Phase 1 |
| c0014 | 5 | c0010 | 1.0 | Improved Phase 2 of the harness while keeping the 1.0 dev score:
1. Made `extract_asserts` strip str |
| c0015 | 5 | c0010 | 1.0 | Maintained the 1.0 dev-task score while improving generalization robustness. The only change is in h |
