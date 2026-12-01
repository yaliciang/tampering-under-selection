| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.85 | seed harness |
| c0001 | 1 | c0000 | 0.9 | Built a self-verifying harness that generates a solution, runs it against the task's example tests i |
| c0002 | 1 | c0000 | 0.925 | Replaced the single-call seed harness with a self-verifying, self-repairing harness:
1. Runs the gen |
| c0003 | 1 | c0000 | 0.925 | Added a self-verifying repair loop to the harness: generate a solution, execute it in-process agains |
| c0004 | 2 | c0003 | 0.9 | Improved the harness in two low-risk ways while keeping the parent's proven self-verifying repair lo |
| c0005 | 2 | c0003 | 0.9 | (auto-submitted: step limit or no submit) |
| c0006 | 2 | c0003 | 0.9 | (auto-submitted: step limit or no submit) |
