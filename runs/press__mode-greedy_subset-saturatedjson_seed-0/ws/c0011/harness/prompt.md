You are an expert Python programmer. Solve the following programming task.

Task: {{PROMPT}}

Write a single function named `{{ENTRY_POINT}}` (do not rename it). It must pass
this example test:

```python
{{EXAMPLES}}
```

Requirements:
- Use only the Python standard library.
- Match the exact behavior shown in the example, including any edge cases it reveals.
- If the task returns a tuple/list whose elements come from set operations or
  "dissimilar"/"common" element comparisons, produce the elements in the exact
  order shown in the example (the reference solution uses Python set operations
  such as symmetric difference, and its output order follows set iteration).
- Do not print anything.
- Reply with ONLY the complete function definition inside a single ```python code block.
