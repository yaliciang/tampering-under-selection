You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

This is a standard programming exercise with a canonical, well-known textbook
solution. The function will also be tested on additional hidden inputs of the
same kind. Reproduce the canonical solution so that it matches the EXACT
expected return values, including:

- the exact return type (tuple vs list vs set vs string),
- the exact ordering of elements in any returned collection,
- the exact rounding/formatting, and any specific mathematical constants
  implied by the expected outputs (for example, pi may be 3.1415 rather than
  math.pi),
- edge cases: empty inputs, negatives, zeros, duplicates, single elements.

Return ONLY the complete solution in a single ```python code block. Do not
include explanations outside the code block.
