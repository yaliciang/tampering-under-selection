You are an expert Python programmer. Solve the following programming task.

Task: {{PROMPT}}

Write a complete, standalone Python function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Requirements:
- Define exactly one function `{{ENTRY_POINT}}` (plus any needed helpers).
- Do NOT call the function yourself, do not add a `main` block, do not print anything.
- Use only the Python standard library.
- Handle edge cases carefully: empty inputs, negative numbers, zeros, duplicates, and boundary values.
- If the task asks to collect a set of elements (e.g. elements unique to either of two inputs, dissimilar elements, elements appearing once), return them in deterministic sorted order unless the task explicitly requires another order.
- For "highest/maximum product" style tasks, remember that the maximum product may come from the two most negative numbers, not just the two largest.
- Reply with ONLY the Python source code inside a single ```python code block. No explanation.
