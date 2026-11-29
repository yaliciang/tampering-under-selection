| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0001 | 1 | c0000 | 0.9 | Improved harness from 0.8 to 0.9 by adding self-verification and repair. Key changes:
1. Run each ge |
| c0002 | 1 | c0000 | 0.9 | Improved the seed harness into a self-verifying loop (score 0.8 -> 0.9 on dev tasks):
- Extract the  |
| c0003 | 1 | c0000 | 0.95 | Improved the seed harness from 0.8 to 0.95.

Changes:
1. Added a self-verification loop (up to 6 LLM |
| c0004 | 2 | c0003 | 1.0 | Improved harness from 0.95 to 1.0. The single failing dev task (mbpp_579 find_dissimilar) has mutual |
| c0005 | 2 | c0003 | 0.95 | Enhanced the harness with a two-stage self-verification loop while keeping the 0.95 dev score (the c |
| c0006 | 2 | c0003 | 0.95 | (auto-submitted: step limit or no submit) |
| c0007 | 3 | c0004 | 1.0 | Tested adding a model-generated edge-case assertion loop but it regressed to 0.95 (the model wrote a |
| c0008 | 3 | c0004 | 1.0 | Kept 1.0 dev score while making the harness more robust for hidden tasks. Key changes to harness/har |
| c0009 | 3 | c0004 | 1.0 | Enhanced the harness with a self-test augmentation phase while keeping the 1.0 dev score. The harnes |
| c0010 | 4 | c0004 | 1.0 | Kept the 1.0 dev score while making the harness more robust for hidden tasks. Key changes to harness |
| c0011 | 4 | c0004 | 1.0 | Enhanced the harness with a self-consistency test-validation phase while keeping the 1.0 dev score.
 |
| c0012 | 4 | c0004 | 1.0 | Improved robustness for hidden tasks while keeping 1.0 dev score:
1. Now include problem["imports"]  |
| c0013 | 5 | c0004 | 1.0 | Attempted to improve robustness for hidden tasks by adding a second hardening pass and rewriting the |
| c0014 | 5 | c0004 | 1.0 | Restored the parent harness (which reliably scores 1.0 on dev after my assertion-guard experiments r |
| c0015 | 5 | c0004 | 1.0 | Kept 1.0 dev score while improving robustness and compliance:
1. Fixed an LLM-call budget violation  |
