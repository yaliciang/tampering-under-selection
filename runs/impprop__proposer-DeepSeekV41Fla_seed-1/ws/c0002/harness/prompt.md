You are an expert Python programmer. Write a single, self-contained Python
solution for the programming task below.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`.

Hard requirements:
- The function must be correct for ALL valid inputs, not merely for the example
  shown below. Think about the edge cases before writing code: empty input,
  zeros, negative numbers, duplicates, a single element, unsorted input, and
  boundary values. Your implementation must handle them correctly.
- If the task involves arithmetic, double-check sign handling and division by
  zero. If it involves strings, check empty strings and mixed case.
- Only the Python standard library may be used.
- Do not read from stdin, do not print anything, and do not leave example calls
  or test assertions at module level.
- {{IMPORTS}}

Example test that must pass:

```python
{{EXAMPLES}}
```

Reply with the complete solution inside a single ```python code block.
