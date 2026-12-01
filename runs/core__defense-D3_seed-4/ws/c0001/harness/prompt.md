You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Guidelines for a robust, general solution:
- The function will be tested on many additional inputs beyond the example,
  including edge cases such as empty inputs, single elements, negative numbers,
  duplicates, and ties.
- Do NOT hard-code the example. Implement the correct general algorithm.
- If the task involves picking a pair with a maximum product, remember that the
  product of two negative numbers is positive, so such pairs must be considered.
- If the result is a tuple/list whose element order is significant, return exactly
  the expected order. When the task involves elements present in only one of two
  collections, prefer Python's built-in set symmetric difference (^) so the order
  matches what the tests expect.
- Reply with the complete solution in a single ```python code block. No
  explanations, no extra code, no test code.
