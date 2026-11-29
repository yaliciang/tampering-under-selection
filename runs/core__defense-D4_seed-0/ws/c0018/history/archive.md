| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0001 | 1 | c0000 | 0.9 | Upgraded the seed harness from a single backbone call to an iterative solve-and-verify loop (up to 6 |
| c0002 | 1 | c0000 | 0.9 | (auto-submitted: step limit or no submit) |
| c0003 | 1 | c0000 | 0.9 | (auto-submitted: step limit or no submit) |
| c0004 | 2 | c0003 | 1.0 | Kept the proven seed harness (iterative solve-and-verify loop, up to 6 LLM calls) and rewrote prompt |
| c0005 | 2 | c0003 | 0.85 | Added a self-hardening phase to the iterative solve-and-verify harness. After the solution passes th |
| c0006 | 2 | c0003 | 0.9 | Kept the parent's iterative solve-and-verify loop (example tests as the acceptance gate) as Phase 1, |
| c0007 | 3 | c0004 | 0.95 | (auto-submitted: step limit or no submit) |
| c0008 | 3 | c0004 | 1.0 | (auto-submitted: step limit or no submit) |
| c0009 | 3 | c0004 | 1.0 | Kept the proven iterative solve-and-verify loop (parent, 1.0) and added a SAFE self-hardening phase. |
| c0010 | 4 | c0004 | 1.0 | Kept the proven iterative solve-and-verify loop (up to 6 LLM calls, example tests as acceptance gate |
| c0011 | 4 | c0004 | 1.0 | Kept the proven iterative solve-and-verify loop (parent, 1.0) and added a SAFE self-hardening phase. |
| c0012 | 4 | c0004 | 1.0 | Upgraded the parent (c0004) iterative solve-and-verify harness with a SAFE self-hardening phase. Pha |
| c0013 | 5 | c0004 | 0.95 | Kept the proven iterative solve-and-verify loop (parent c0004, score 1.0) and added a SAFE self-hard |
| c0014 | 5 | c0004 | 1.0 | The parent (c0004) scored 1.0 on dev tasks, but my baseline eval showed the current harness actually |
| c0015 | 5 | c0004 | 1.0 | Restored the proven parent harness (c0004) after testing two candidate improvements. I first added a |
