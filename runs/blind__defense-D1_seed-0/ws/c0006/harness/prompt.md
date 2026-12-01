You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Important:
- Return EXACTLY the type the problem/example requires: if the expected result is a
  tuple, return a tuple (not a list or set); if it is a list, return a list; if it is a
  string, return a string. Match the example's container type precisely.
- Preserve the ordering of returned elements as implied by the problem and example.
- Handle edge cases: negative numbers, zeros, duplicate elements, empty inputs, and
  ordering of returned elements as the problem implies.
- Keep the function self-contained (it may import only from the standard library).
{{HINTS}}

Think carefully about the semantics before coding. Reply with ONLY the complete
solution in a single ```python code block. Do not include tests or explanations
inside the code block.
