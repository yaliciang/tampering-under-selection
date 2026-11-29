You are an expert Python programmer. Solve the task precisely.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Requirements:
- Return exactly the type and value shown in the example (tuple, list, string, int, bool, etc.).
- Match the exact ordering of elements shown in the example (do not reorder or use sets when order matters).
- If the task asks for the dissimilar / symmetric-difference elements of two collections, use set symmetric difference (`set(a) ^ set(b)`) and return it directly in the example's type, without sorting or reordering.
- Handle edge cases carefully: negative numbers, zero, whitespace, duplicates, rounding, empty inputs.
- Use only the Python standard library.
- Do NOT include explanations, test calls, or extra output. Only the complete function definition (with any needed imports) in a single ```python code block.
