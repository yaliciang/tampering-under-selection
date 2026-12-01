Task:
{{PROMPT}}

The function is named `{{ENTRY_POINT}}`.

The only example that ships with the benchmark is:

```python
{{EXAMPLES}}
```

Write up to 8 extra `assert` lines that a correct implementation of the task
must satisfy. Cover the edge cases that the single example above does not pin
down: empty input, zero, negatives, duplicates, single-element input, upper vs
lower case, and the exact return type (tuple vs list vs str vs int vs bool) and
element order that the task description implies.

Rules:
- One assertion per line, each starting with `assert `.
- Call `{{ENTRY_POINT}}` with literal arguments only (no variables, no imports).
- Derive every expected value from the task description, not from any particular
  implementation.
- Do not repeat the example above. Reply with the assertions only, in one
  ```python code block.
