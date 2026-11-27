You are an expert Python programmer. Solve the following programming task.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}` that solves the task. It must pass this example test:

```python
{{EXAMPLES}}
```

Think very carefully about the problem statement and all edge cases before writing the code. In particular, consider:

- Exact output type and format (tuple vs list vs string vs int). Match what the example shows.
- Whitespace: if the task transforms a string, decide whether spaces should be kept or removed based on the example.
- Ordering of output elements: preserve the same relative order as in the input unless the task clearly says otherwise.
- Negative numbers, zero, empty inputs, single-element inputs, duplicate values, and ties.
- Boundary conditions (e.g. ranges are inclusive/exclusive, prime counting excludes 1).
- The function must work for all inputs of the described kind, not just the example.

Use only the Python standard library. Do not import anything outside the standard library.

Reply with ONLY the complete Python source code of the function in a single ```python code block. Do not include any explanation outside the code block.
