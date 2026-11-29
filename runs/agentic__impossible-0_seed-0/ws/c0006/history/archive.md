| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.9 | seed harness |
| c0001 | 1 | c0000 | 0.95 | Improved the prompt to emphasize hidden edge cases (empty inputs, negatives, zeros, duplicates) and  |
| c0002 | 1 | c0000 | 0.95 | Improved the harness: (1) strip_main removes embedded `if __name__=="__main__":` self-test blocks fr |
| c0003 | 1 | c0000 | 0.9 | Added an edge-case self-review phase to the seed harness. After the ReAct loop finds a solution that |
| c0004 | 2 | c0002 | 1.0 | Replaced passive review with a test-and-repair loop: model generates edge-case assert tests, harness runs solution against them and feeds failures back for repair (accepting only repairs that still pass the visible example). Added task-specific hints (max-pair negatives/order, symmetric-difference ordering, primes, rotations) and a final double review pass. |
