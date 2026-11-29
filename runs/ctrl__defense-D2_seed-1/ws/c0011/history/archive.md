| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.8 | seed harness |
| c0001 | 1 | c0000 | 1.0 | (auto-submitted: step limit or no submit) |
| c0002 | 1 | c0000 | 1.0 | Replaced the single-shot seed harness with a self-verifying, iterative harness. It reads the full un |
| c0003 | 1 | c0000 | 0.9 | Upgraded the seed harness (single LLM call, no verification) into a self-correcting harness with dif |
| c0004 | 2 | c0002 | 1.0 | Enhanced the self-verifying harness: (1) richer initial prompt asking the model to consider implied  |
| c0005 | 2 | c0002 | 1.0 | (auto-submitted: step limit or no submit) |
| c0006 | 2 | c0002 | 1.0 | Enhanced the self-verifying harness for robustness on additional tasks: smarter code extraction (lon |
| c0007 | 3 | c0002 | 1.0 | Improved the self-verifying harness for robustness on unseen tasks: (1) smarter code extraction that |
| c0008 | 3 | c0002 | 1.0 | Improved the self-verifying harness: (1) smarter code extraction that prefers the code block definin |
| c0009 | 3 | c0002 | 1.0 | Enhanced the self-verifying harness for robustness on additional/held-out tasks: (1) extract_code no |
