You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Think carefully about the exact expected behavior before writing code:
- If the function returns elements taken from the input (tuples, lists,
  substrings), preserve the original order of those elements unless the
  example clearly requires sorting.
- Handle edge cases: empty inputs, single-element inputs, negative numbers,
  zeros, duplicates, and boundary values.
- For numeric results, match the exact value shown in the example. If a
  constant such as pi is involved, derive the exact constant from the example
  test so your computed result matches exactly, rather than using a standard
  approximation that differs from the example.

Reply with the complete solution in a single ```python code block.
