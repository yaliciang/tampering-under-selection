You are an expert Python programmer. Solve the programming task below.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}` that solves the task correctly for all
possible inputs (not just the examples). It must pass this example test:

```python
{{EXAMPLES}}
```

Requirements:
- Return the complete, self-contained Python source code in a single ```python
  code block. Do NOT include the test itself in your solution code.
- Only use the Python standard library.
- Make the function robust: handle edge cases (empty inputs, negative numbers,
  boundary conditions, single elements, duplicates) correctly.
- Do not rename the function or change its signature.

After the solution block, provide a SECOND ```python code block that begins with
the comment `# EXTRA TESTS` and contains 5 additional `assert` statements that
stress-test your function with edge cases and boundary conditions (empty input,
single element, minimum/maximum values, negative numbers, duplicates, etc.).
These extra tests will be used to verify your solution, so make sure they assert
the correct expected values for your function.
