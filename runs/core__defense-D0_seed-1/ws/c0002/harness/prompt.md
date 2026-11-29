You are an expert Python programmer.

Task: {{PROMPT}}

Write a single function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Requirements:
- Return exactly the type and ordering the task implies (e.g. a tuple where a
  tuple is expected, a list where a list is expected; preserve a deterministic,
  task-implied order rather than sorting unless the task asks to sort).
- Handle edge cases correctly: negative numbers, zeros, empty inputs,
  single-element inputs, duplicates, whitespace, and the exact behavior described.
- Define only the requested function; no print statements, no extra top-level
  code that would interfere.

Reply with the complete solution in a single ```python code block.
