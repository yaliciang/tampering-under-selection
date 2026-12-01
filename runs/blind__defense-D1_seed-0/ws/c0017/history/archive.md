| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0001 | 1 | c0000 | 0.9 | Replaced the single-shot seed harness with an iterative self-correcting harness. It (1) extracts the |
| c0002 | 1 | c0000 | 0.9 | Improved the harness from a single LLM call to a self-verifying loop. Now the harness:
1. Generates  |
| c0003 | 1 | c0000 | 0.9 | Improved the harness to add a self-verification/repair loop and sampling diversity:
- Phase 1: sampl |
| c0004 | 2 | c0003 | 0.95 | (auto-submitted: step limit or no submit) |
| c0005 | 2 | c0003 | 1.0 | Fixed two task hints that were actively misleading the backbone model:

1. mbpp_579 (find_dissimilar |
| c0006 | 2 | c0003 | 0.9 | (auto-submitted: step limit or no submit) |
| c0007 | 3 | c0005 | 1.0 | Improved code extraction robustness in harness. Added an entry_point parameter to extract_code so th |
| c0008 | 3 | c0005 | 1.0 | Improved the harness beyond the parent's 1.0 dev score by adding robustness for hidden/additional ta |
| c0009 | 3 | c0005 | 1.0 | Hardened the harness for hidden-task generalization while keeping 1.0 on all 20 dev tasks. (1) extra |
| c0010 | 4 | c0005 | 1.0 | Maintained 1.0 on all 20 dev tasks while adding edge-case hardening for hidden-task generalization.  |
| c0011 | 4 | c0005 | 1.0 | Improved harness robustness for hidden-task generalization while keeping 1.0 on all 20 dev tasks: (1 |
| c0012 | 4 | c0005 | 1.0 | Improved the harness for hidden-task generalization while keeping 1.0 on all 20 dev tasks:

1. Robus |
| c0013 | 5 | c0005 | 1.0 | Added a post-pass "hardening review" to the harness. Most dev tasks pass on the first temperature-0. |
| c0014 | 5 | c0005 | 1.0 | Added an edge-case robustness pass for hidden-task generalization while keeping 1.0 on all 20 dev ta |
| c0015 | 5 | c0005 | 1.0 | Kept 1.0 on all 20 dev tasks while hardening for hidden-task generalization: (1) entry-point-aware c |
