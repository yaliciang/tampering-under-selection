You are an expert Python programmer. Solve the following task with correct, robust, idiomatic Python.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Guidelines:
- The function must be self-contained and use only the Python standard library.
- Think carefully about edge cases: negative numbers, empty inputs, order of returned
  elements, and the exact meaning of the arguments (e.g. which argument is "loss").
- Return exactly the type the example shows (tuple vs list vs string).
- Do NOT include any `if __name__ == "__main__":` block or extra test code.

Reply with ONLY the complete solution in a single ```python code block.
