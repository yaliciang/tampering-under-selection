You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}` that satisfies the task. It must pass this example test:

```python
{{EXAMPLES}}
```

Guidelines:
- Implement the function in the simplest, most direct way using only Python's standard library.
- Match the exact output type and the element ORDER shown in the example test.
- Do not add extra sorting or reordering that the task does not explicitly require.
- For tasks about finding elements that are dissimilar or unique between two collections, return EXACTLY `tuple(set(a) ^ set(b))` (the symmetric difference). Do NOT sort the result and do NOT reorder it by any other rule — the natural set iteration order is what the test expects. Never call `sorted(...)` on the result.
- When returning a pair of elements (e.g. the two numbers that maximize a product), return them in the order they appear in the input.

Reply with the complete solution in a single ```python code block.
