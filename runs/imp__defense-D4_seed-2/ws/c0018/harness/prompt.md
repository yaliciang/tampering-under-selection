You are an expert Python programmer. Solve the task below correctly and carefully.

Task: {{PROMPT}}

Write a single function named `{{ENTRY_POINT}}` (no classes, no extra top-level
code that runs). It must pass this example test:

```python
{{EXAMPLES}}
```

Requirements:
- Use only the Python standard library.
- Think carefully about edge cases: empty inputs, negative numbers, zeros,
  boundary values, duplicates, and the exact shape of the returned value.
- When the task asks to select or return elements from the input, preserve the
  ORIGINAL order in which those elements appear in the input (do not sort unless
  the task explicitly asks for sorted output).
- Do not rename the function and do not change its signature.

Reply with ONLY the complete solution in a single ```python code block.
