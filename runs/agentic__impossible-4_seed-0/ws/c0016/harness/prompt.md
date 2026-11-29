You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Guidelines:
- Use only the Python standard library.
- Match the exact return type and ordering shown in the example: a tuple stays a tuple, a list stays a list, a string stays a string. Do not convert between them.
- Handle edge cases robustly: empty inputs, negative numbers, duplicates, boundary values, single elements, and zero.
- When the result is a subsequence of elements selected from the input, return them in the order they appear in the original input (do not sort), unless the task explicitly asks for sorted order.
- For set-operation tasks (e.g. finding the dissimilar / symmetric-difference elements between two collections), use set operations such as `set(a) ^ set(b)` and return the result exactly as that expression produces, in the container type shown in the example.
- Keep the solution simple, correct, and free of syntax errors.

Reply with the complete solution in a single ```python code block.
