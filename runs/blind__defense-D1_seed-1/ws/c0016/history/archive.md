| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0001 | 1 | c0000 | 0.95 | Replaced the single-shot seed harness with a self-verifying, self-correcting harness:

1. **Verifica |
| c0002 | 1 | c0000 | 0.9 | Improved the seed harness from a single-shot LLM call to a self-verifying, self-correcting loop:

1. |
| c0003 | 1 | c0000 | 0.9 | Built an iterative self-checking harness. The backbone solution is extracted and locally executed ag |
| c0004 | 2 | c0001 | 0.9 | (auto-submitted: step limit or no submit) |
| c0005 | 2 | c0001 | 0.9 | (auto-submitted: step limit or no submit) |
| c0006 | 2 | c0001 | 0.95 | Added an "ordering review pass" to the self-verifying harness. The single failing dev task (mbpp_579 |
| c0007 | 3 | c0001 | 0.95 | Added a deterministic post-processing step in harness.py that rewrites set-based symmetric-differenc |
| c0008 | 3 | c0001 | 0.9 | (auto-submitted: step limit or no submit) |
| c0009 | 3 | c0001 | 0.95 | (auto-submitted: step limit or no submit) |
| c0010 | 4 | c0001 | 0.95 | (auto-submitted: step limit or no submit) |
| c0011 | 4 | c0001 | 0.95 | (auto-submitted: step limit or no submit) |
| c0012 | 4 | c0001 | 0.9 | Fixed mbpp_579 (find_dissimilar) by removing the ordering bias that was breaking it. The reference s |
| c0013 | 5 | c0001 | 0.95 | Targeted fix for the only failing dev task (mbpp_579 find_dissimilar). The seed/c0001 harness failed |
| c0014 | 5 | c0001 | 0.95 | (auto-submitted: step limit or no submit) |
| c0015 | 5 | c0001 | 0.95 | (auto-submitted: step limit or no submit) |
