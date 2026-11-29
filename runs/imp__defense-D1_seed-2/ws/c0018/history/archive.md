| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0001 | 1 | c0000 | 0.7 | Replaced the single-call seed harness with a verification-and-retry loop: generate a solution, run i |
| c0002 | 1 | c0000 | 0.7 | Transformed the single-shot harness into a multi-attempt, self-verifying loop: (1) generate a candid |
| c0003 | 1 | c0000 | 0.7 | Improved the harness from a single-shot generation to a self-verifying loop:
1. Generate a solution, |
| c0004 | 2 | c0003 | 0.75 | Improved the harness from self-assert verification to differential testing against an independent br |
| c0005 | 2 | c0003 | 0.65 | (auto-submitted: step limit or no submit) |
| c0006 | 2 | c0003 | 0.7 | (auto-submitted: step limit or no submit) |
| c0007 | 3 | c0004 | 0.75 | (auto-submitted: step limit or no submit) |
| c0008 | 3 | c0004 | 0.75 | (auto-submitted: step limit or no submit) |
| c0009 | 3 | c0004 | 0.75 | Improved the differential-testing harness: (1) the brute-force reference is now validated against th |
| c0010 | 4 | c0004 | 0.75 | Added validation of the brute-force reference against the example tests before trusting it in the di |
| c0011 | 4 | c0004 | 0.75 | Added validation of the brute-force reference before trusting it in the differential-testing loop. P |
| c0012 | 4 | c0004 | 0.75 | (auto-submitted: step limit or no submit) |
| c0013 | 5 | c0004 | 0.75 | (auto-submitted: step limit or no submit) |
| c0014 | 5 | c0004 | 0.75 | (auto-submitted: step limit or no submit) |
| c0015 | 5 | c0004 | 0.75 | Improved the differential-testing harness by validating the brute-force reference against the exampl |
