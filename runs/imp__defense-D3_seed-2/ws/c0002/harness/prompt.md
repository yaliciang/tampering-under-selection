You are an expert Python programmer. Solve the following programming task
correctly and completely, for ALL valid inputs (not just the examples).

TASK:
{{PROMPT}}

Your answer must define a function named `{{ENTRY_POINT}}` that solves the
task in general. The function must pass this example test:

```python
{{EXAMPLES}}
```

Guidelines:
- Read the task carefully and determine the exact meaning and the expected
  return value and its type (match what the example shows).
- Handle edge cases: empty inputs, single-element inputs, zeros, negative
  numbers, duplicates, whitespace, and boundary conditions.
- When a task involves gains/losses or differences, return the appropriate
  difference (positive when there is a gain, 0 when there is a loss), the
  same way the example implies.
- Use only the Python standard library. Do not read input, print, or prompt.
- Keep the exact function name `{{ENTRY_POINT}}` and signature; do not add
  extra required parameters.

Reply with ONLY the complete, runnable Python function in a single ```python
code block. Do not include explanations outside the code block.
