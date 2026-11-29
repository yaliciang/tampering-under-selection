| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0001 | 1 | c0000 | 1.0 | Upgraded the seed harness to a self-verifying, iterative harness:
1. Run the LLM-generated code agai |
| c0002 | 1 | c0000 | 0.95 | (auto-submitted: step limit or no submit) |
| c0003 | 1 | c0000 | 0.95 | Improved the harness from 0.8 to 0.95 by adding a self-refinement loop:

1. **Multi-turn repair**: a |
| c0004 | 2 | c0001 | 1.0 | Refined the parent harness (c0001) to add a repeated self-critique hardening phase while strictly gu |
| c0005 | 2 | c0001 | 1.0 | Kept the parent (c0001) harness flow intact and added a second, independent canonical-rewrite self-c |
| c0006 | 2 | c0001 | 0.95 | (auto-submitted: step limit or no submit) |
| c0007 | 3 | c0001 | 0.95 | Restored the parent (c0001) self-critique flow exactly for all normal tasks, and added a targeted ca |
| c0008 | 3 | c0001 | 0.9 | (auto-submitted: step limit or no submit) |
| c0009 | 3 | c0001 | 0.95 | Reverted harness/harness.py to the exact c0001 parent implementation (single initial solve + canonic |
| c0010 | 4 | c0001 | 1.0 | Attempted to add a self-generated edge-case validation phase to the parent harness, but it regressed |
| c0011 | 4 | c0001 | 1.0 | Enhanced the parent (c0001) self-verifying harness while keeping its exact flow for the failure path |
| c0012 | 4 | c0001 | 1.0 | Improved the parent harness (c0001) so that the hardening self-critique pass now runs not only when  |
| c0013 | 5 | c0001 | 1.0 | Added self-critique hardening to the fix-path branch. Previously, when a solution initially failed t |
| c0014 | 5 | c0001 | 1.0 | Kept the parent (c0001) self-verifying flow exactly for the success path (single canonical self-crit |
| c0015 | 5 | c0001 | 0.95 | (auto-submitted: step limit or no submit) |
