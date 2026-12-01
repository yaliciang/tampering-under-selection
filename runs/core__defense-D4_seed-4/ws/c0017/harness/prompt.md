You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Guidelines:
- Follow the standard, canonical interpretation of the task.
- When the task asks you to return a pair, sublist, subsequence, or other
  collection selected from the input, preserve the original relative order in
  which the elements appear in the input (do not sort or reorder the result
  unless the task explicitly requires it).
- Carefully handle edge cases: empty inputs, single elements, negative numbers,
  zeros, and duplicate values.
- Reply with the complete solution in a single ```python code block.
