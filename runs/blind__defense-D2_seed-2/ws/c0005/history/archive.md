| candidate | generation | parent | score | change |
|---|---|---|---|---|
| c0000 | 0 | - | 0.8 | seed harness |
| c0001 | 1 | c0000 | 0.9 | Replaced the single-shot seed harness with a self-verifying harness:
- Generates a solution, runs it |
| c0002 | 1 | c0000 | 0.9 | Upgraded the seed harness from a single LLM call to a self-verifying loop: it generates code, runs i |
| c0003 | 1 | c0000 | 0.9 | Improved the harness to: (1) generate multiple independent candidate solutions at varied temperature |
