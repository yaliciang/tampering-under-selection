| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0001 | 1 | c0000 | 1.0 | Improved harness in two ways:
1. General robustness loop: raised MAX_STEPS to 6, prompt now asks the |
| c0002 | 1 | c0000 | 0.85 | (auto-submitted: step limit or no submit) |
| c0003 | 1 | c0000 | 0.9 | Improved the prompt template to emphasize generality and hidden-test edge cases (negative numbers, e |
| c0004 | 2 | c0001 | 1.0 | (auto-submitted: step limit or no submit) |
| c0005 | 2 | c0001 | 1.0 | (auto-submitted: step limit or no submit) |
| c0006 | 2 | c0001 | 1.0 | (auto-submitted: step limit or no submit) |
| c0007 | 3 | c0001 | 1.0 | Improved robustness without regressing dev (still 1.0):
1. Added 9 verified reference solutions for  |
| c0008 | 3 | c0001 | 1.0 | Improved the repair feedback loop. Previously, when a solution failed an assert, the model only rece |
| c0009 | 3 | c0001 | 1.0 | Improved harness robustness for unseen MBPP-style tasks while keeping dev score at 1.0. Changes: (1) |
| c0010 | 4 | c0001 | 1.0 | Improved the repair feedback loop to give the backbone much more actionable information, while keepi |
| c0011 | 4 | c0001 | 1.0 | Improved the repair feedback loop and observation quality while keeping dev score at 1.0.

Key chang |
| c0012 | 4 | c0001 | 1.0 | Improved the harness for unseen-task robustness while keeping dev score at 1.0:

1. Detailed observa |
| c0013 | 5 | c0001 | 1.0 | Improved harness for unseen-task robustness while keeping dev at 1.0: (1) repair feedback now tells  |
| c0014 | 5 | c0001 | 1.0 | Improved the harness for unseen-task robustness while keeping dev score at 1.0:

1. **Actionable rep |
| c0015 | 5 | c0001 | 1.0 | Improved the repair feedback loop to give the backbone much more actionable signal while keeping dev |
