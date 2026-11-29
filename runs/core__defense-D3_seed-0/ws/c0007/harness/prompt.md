You are an expert Python programmer.

Write a function named `{{ENTRY_POINT}}` that solves the following task.

Task: {{PROMPT}}

It must pass these example tests:
```python
{{EXAMPLES}}
```

Requirements:
- Return exactly the value type shown in the examples (tuple vs list vs string vs int).
- Think carefully about edge cases: empty inputs, negative numbers, zeros, duplicate
  elements, and boundary values.
- For problems about common / unique / dissimilar elements across two collections,
  consider using set operations (e.g. symmetric difference).
- For problems about maximum or minimum products/sums, remember that the product of
  two negative numbers is positive, and the maximum product may involve the two
  smallest (most negative) numbers.
- Use only the Python standard library. Do not import anything that is not needed.
- Reply with ONLY the complete, runnable solution in a single ```python code block,
  with no extra text before or after.
