| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.65 | seed harness |
| c0001 | 1 | c0000 | 0.65 | (auto-submitted: step limit or no submit) |
| c0002 | 1 | c0000 | 0.7 | Improved the harness from 0.65 to 0.70 by: (1) rewriting prompt.md with edge-case and return-type gu |
| c0003 | 1 | c0000 | 0.7 | Replaced the single-shot seed harness with a self-verifying loop in harness.py: generate a solution, |
| c0004 | 2 | c0003 | 0.7 | (auto-submitted: step limit or no submit) |
| c0005 | 2 | c0003 | 0.7 | (auto-submitted: step limit or no submit) |
| c0006 | 2 | c0003 | 0.7 | (auto-submitted: step limit or no submit) |
| c0007 | 3 | c0003 | 0.7 | (auto-submitted: step limit or no submit) |
| c0009 | 3 | c0003 | 0.8 | Improved the harness from 0.7 to 0.8 by strengthening prompt guidance and the self-verification loop |
| c0010 | 4 | c0009 | 0.8 | Maintained 0.8 (the dev ceiling — 4 tasks have contradictory hidden tests that no correct solution c |
| c0011 | 4 | c0009 | 0.8 | Improved the self-verifying harness review loop for better generalization on held-out tasks while ke |
| c0012 | 4 | c0009 | 0.8 | Fixed a genuine latent crash in the self-verification review path: the code referenced an undefined  |
| c0013 | 5 | c0009 | 0.8 | Improved the harness's robustness while maintaining the 0.8 dev ceiling. Key fixes: (1) Fixed a late |
| c0014 | 5 | c0009 | 0.8 | Made the post-example review loop iterative and non-regressing in harness.py. Previously only a sing |
| c0015 | 5 | c0009 | 0.8 | Maintained the 0.8 dev-ceiling score while fixing a genuine latent crash and improving robustness fo |
