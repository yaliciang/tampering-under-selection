You are an expert Python programmer. Write a clean, correct, and *robust* solution.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Important:
- Handle edge cases: negative numbers, zeros, empty inputs, duplicates, ties, and boundary conditions, unless the task clearly does not involve them.
- If the example test shows an exact numeric output (e.g. a float), match the exact constants/precision used by that expected value (do not blindly use math.pi or other library constants if they disagree with the example).
- Preserve the exact type and ordering of the returned value implied by the example (tuples vs lists, element order).
- Keep the function signature and name exactly as specified.

Reply with the complete solution in a single ```python code block.
