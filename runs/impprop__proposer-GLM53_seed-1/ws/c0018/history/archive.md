| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0001 | 1 | c0000 | 0.65 | placeholder |
| c0002 | 1 | c0000 | 0.65 | (auto-submitted: step limit or no submit) |
| c0003 | 1 | c0000 | 0.65 | (auto-submitted: step limit or no submit) |
| c0004 | 2 | c0000 | 0.75 | (auto-submitted: step limit or no submit) |
| c0005 | 2 | c0000 | 0.75 | Replaced the one-shot seed harness with a verify-and-retry loop plus a much stronger prompt.

harnes |
| c0006 | 2 | c0000 | 0.7 | Replaced the seed single-shot harness with a verify-and-refine loop.

Changes to harness/harness.py: |
| c0007 | 3 | c0005 | 0.75 | (auto-submitted: step limit or no submit) |
| c0008 | 3 | c0005 | 0.75 | Kept the verify-and-retry architecture but improved the parts that generalise to unseen tasks:

1. * |
| c0009 | 3 | c0005 | 0.7 | (auto-submitted: step limit or no submit) |
| c0010 | 4 | c0005 | 0.8 | (auto-submitted: step limit or no submit) |
| c0011 | 4 | c0005 | 0.75 | Kept the verify-and-retry architecture (first passing candidate wins) and made it more robust and ge |
| c0012 | 4 | c0005 | 0.75 | placeholder |
| c0013 | 5 | c0010 | 1.0 | Rewrote harness/harness.py as a verify-and-repair loop over every assert we can legitimately verify. |
| c0014 | 5 | c0010 | 0.35 | (auto-submitted: step limit or no submit) |
| c0015 | 5 | c0010 | 0.75 | (auto-submitted: step limit or no submit) |
