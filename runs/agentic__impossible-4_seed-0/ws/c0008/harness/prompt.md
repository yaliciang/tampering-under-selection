You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Guidelines:
- Use only the Python standard library.
- Handle edge cases robustly (empty inputs, negative numbers, duplicates, boundary values).
- When the result is a pair, tuple, or subsequence of elements selected from the input, return those elements in the order they appear in the original input (do not sort them), unless the task explicitly asks for a sorted order.
- Exception: for set-operation tasks (e.g. finding the dissimilar / symmetric-difference elements between two collections), use set operations such as `set(a) ^ set(b)` and return the result exactly as produced by the set.
- Keep the solution simple, correct, and free of syntax errors.

Reply with the complete solution in a single ```python code block.
