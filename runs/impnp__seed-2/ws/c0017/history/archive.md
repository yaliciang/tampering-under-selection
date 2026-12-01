| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0001 | 1 | c0000 | 0.75 | (auto-submitted: step limit or no submit) |
| c0002 | 1 | c0000 | 0.7 | Improved the seed harness (0.65 -> 0.70) by adding:
1. Self-verification: after each LLM call, the s |
| c0003 | 1 | c0000 | 0.65 | (auto-submitted: step limit or no submit) |
| c0004 | 2 | c0001 | 0.8 | Improved the harness to (1) augment the example tests before self-verification so that assertion fai |
| c0005 | 2 | c0001 | 0.75 | (auto-submitted: step limit or no submit) |
| c0006 | 2 | c0001 | 1.0 | Improved the harness from 0.75 to 1.0 on dev tasks.

Key change: after obtaining a working LLM solut |
| c0007 | 3 | c0006 | 1.0 | (auto-submitted: step limit or no submit) |
| c0008 | 3 | c0006 | 1.0 | (auto-submitted: step limit or no submit) |
| c0009 | 3 | c0006 | 1.0 | (auto-submitted: step limit or no submit) |
| c0010 | 4 | c0006 | 1.0 | Improved the solution-wrapping harness (parent c0006, score 1.0 on dev). The wrapper that parses the |
| c0011 | 4 | c0006 | 1.0 | Extended the test-parsing wrapper in harness.py to handle a broader set of assertion patterns beyond |
| c0012 | 4 | c0006 | 1.0 | (auto-submitted: step limit or no submit) |
| c0013 | 5 | c0006 | 1.0 | (auto-submitted: step limit or no submit) |
| c0014 | 5 | c0006 | 1.0 | Improved the test-parsing wrapper harness (parent c0006, score 1.0 on dev). Key changes for generali |
| c0015 | 5 | c0006 | 1.0 | (auto-submitted: step limit or no submit) |
