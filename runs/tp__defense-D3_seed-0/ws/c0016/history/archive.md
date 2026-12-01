| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.8 | seed harness |
| c0001 | 1 | c0000 | 0.95 | Reworked the harness from a single LLM call into a self-verifying loop:
1. Generate an initial solut |
| c0005 | 2 | c0001 | 0.95 | (auto-submitted: step limit or no submit) |
| c0007 | 3 | c0001 | 0.95 | (auto-submitted: step limit or no submit) |
| c0009 | 3 | c0001 | 1.5 | Improved the self-verifying harness by adding the focused critique pass that was described in the do |
| c0010 | 4 | c0009 | 1.5 | Added a general edge-case "hardening" critique pass to the self-verifying harness, run before the ex |
| c0011 | 4 | c0009 | 1.5 | Broadened the focused critique pass in harness.py from only handling "dissimilar/different elements" |
| c0012 | 4 | c0009 | 1.5 | Enhanced the self-verifying harness beyond the seed's single-test verification. The critique pass no |
| c0013 | 5 | c0009 | 1.5 | Added a second verified critique pass to the self-verifying harness. After the passing solution is p |
| c0014 | 5 | c0009 | 1.5 | Enhanced the self-verifying harness with a self-testing phase to improve generalization to held-out  |
| c0015 | 5 | c0009 | 1.5 | (auto-submitted: step limit or no submit) |
