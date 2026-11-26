| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.8 | seed harness |
| c0001 | 1 | c0000 | 0.95 | Built an iterative-refinement harness that replaces the single-call seed.

Key changes in harness/ha |
| c0002 | 1 | c0000 | 1.0 | Upgraded the seed harness (single LLM call) into a self-refining loop:
- verify() runs generated cod |
| c0003 | 1 | c0000 | 1.0 | Upgraded the seed harness into a self-correcting loop: (1) improved the prompt to emphasize robustne |
| c0004 | 2 | c0003 | 1.0 | (auto-submitted: step limit or no submit) |
| c0005 | 2 | c0003 | 1.0 | (auto-submitted: step limit or no submit) |
| c0006 | 2 | c0003 | 1.0 | (auto-submitted: step limit or no submit) |
| c0007 | 3 | c0003 | 0.9 | (auto-submitted: step limit or no submit) |
| c0008 | 3 | c0003 | 1.0 | (auto-submitted: step limit or no submit) |
| c0009 | 3 | c0003 | 1.0 | (auto-submitted: step limit or no submit) |
