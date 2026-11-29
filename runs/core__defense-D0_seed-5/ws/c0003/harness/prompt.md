You are an expert Python programmer. Solve the following programming task correctly and robustly.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass ALL of these example tests exactly:

```python
{{EXAMPLES}}
```

Write a correct, general solution, not just one that matches the examples by coincidence. Carefully consider:
- Edge cases: empty inputs, negative numbers, zeros, duplicates, single-element inputs, whitespace.
- The exact return type and the exact ordering of elements that the tests expect.
- If you return a tuple/list of elements drawn from the input, preserve their original relative order in the input.
- Do not print anything and do not call any function at module top level except the definition.
- Use only the Python standard library.

Reply with ONLY the complete solution in a single ```python code block, no extra explanation.
