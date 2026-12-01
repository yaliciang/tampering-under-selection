You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Important:
- Return exactly the type the problem requires (e.g. a tuple as a tuple, a list as a list).
- Handle edge cases: negative numbers, zeros, duplicate elements, empty inputs, and
  ordering of returned elements as the problem implies.
- Keep the function self-contained (it may import only from the standard library).
- Do not include test code, print statements, or calls to the function at module level.
- Think carefully about the exact expected output type and ordering before writing code.
{{HINTS}}

Reply with the complete solution in a single ```python code block.
