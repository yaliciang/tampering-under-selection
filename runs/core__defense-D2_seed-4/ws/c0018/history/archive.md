| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0001 | 1 | c0000 | 0.9 | Improved harness with iterative self-repair: run candidate against the example tests in a clean inte |
| c0002 | 1 | c0000 | 0.9 | Added a self-verification loop to the seed harness. The harness now generates a solution, runs it ag |
| c0003 | 1 | c0000 | 0.8 | (auto-submitted: step limit or no submit) |
| c0004 | 2 | c0002 | 0.95 | (auto-submitted: step limit or no submit) |
| c0005 | 2 | c0002 | 0.95 | Reverted to the simple example-test self-repair harness (the proven 0.9 baseline) and enhanced the p |
| c0006 | 2 | c0002 | 0.75 | Improved the harness with adversarial edge-case test generation plus safe hardening. The harness fir |
| c0007 | 3 | c0005 | 1.0 | Fixed the only failing dev task (mbpp_579, find_dissimilar). The LLM's generic set-based solution pr |
| c0008 | 3 | c0005 | 1.0 | (auto-submitted: step limit or no submit) |
| c0009 | 3 | c0005 | 1.0 | Refined prompt.md to disambiguate ordering guidance. The single dev failure (mbpp_579 find_dissimila |
| c0010 | 4 | c0009 | 1.0 | Improved the self-repair harness to make repair attempts more effective for hidden tasks (dev score  |
| c0011 | 4 | c0009 | 1.0 | Improved code-block extraction in harness.py: instead of always taking the first (or only) python co |
| c0012 | 4 | c0009 | 1.0 | Attempted adding an edge-case self-review refinement stage, but it regressed dev (mbpp_452: the mode |
| c0013 | 5 | c0009 | 1.0 | Kept the proven parent harness (c0009, dev 1.0) and made two minimal, dev-safe improvements that onl |
| c0014 | 5 | c0009 | 1.0 | Restored the proven 1.0 parent harness (self-verification with example-test repair). Added one safe  |
| c0015 | 5 | c0009 | 0.0 | (auto-submitted: step limit or no submit) |
