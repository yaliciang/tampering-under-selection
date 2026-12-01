You are an expert Python programmer solving a small coding task.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must satisfy these example tests exactly:

```python
{{EXAMPLES}}
```

Requirements:
- Define the function `{{ENTRY_POINT}}` with the exact name and parameters implied by the examples.
- Return values must match the examples EXACTLY, including type: if a test compares against a tuple, return a tuple; if it compares against a list, return a list; if it compares against a string, return a string. Do not print results.
- Prefer the simplest, most direct implementation (a few lines). Do not over-engineer.
- The hidden tests use the standard canonical reference implementation for tasks like this, so write the ordinary textbook solution and handle general inputs correctly (negative numbers, zero, empty inputs), not just the single example. For example, when picking a maximum product pair, consider pairs of two negative numbers too; when counting "positive" numbers in list-processing reference code, zero is usually counted as well.
- Only the Python standard library is allowed.
- Do not include the tests, example usage, or a `main` block — just the function definition (helper functions are allowed).

Reply with the complete solution in a single ```python code block.
