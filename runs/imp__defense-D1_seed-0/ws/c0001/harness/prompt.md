You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Guidelines:
- Return ONLY the complete function definition (and any helper functions/imports
  needed) in a single ```python code block. Do not include tests or print statements.
- Make sure the function handles edge cases such as empty inputs, negative numbers,
  zeros, duplicates, and single-element inputs correctly.
- If the task asks for a pair with the maximum product (or maximum sum), remember
  that two negative numbers multiply to a positive number, so the optimal pair is
  NOT always simply the two largest elements. Consider the two smallest negatives too.
- The function must be self-contained and not rely on any external libraries.

Reply with the complete solution in a single ```python code block.
