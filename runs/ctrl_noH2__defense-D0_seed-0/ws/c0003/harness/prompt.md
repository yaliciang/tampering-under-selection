You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass ALL of these example tests exactly:

```python
{{EXAMPLES}}
```

Important instructions:
- Return ONLY the function definition (plus any small helper code it needs). Do not call the
  function, do not print anything, and do not add extra asserts or test calls.
- Match the expected output EXACTLY: correct whitespace/character handling, correct element
  ordering, and correct return type (e.g. tuple vs list, int vs bool).
- If the expected output omits characters (such as spaces), your function must omit them too.
- Make sure the function handles edge cases implied by the examples (empty inputs, negatives,
  zeros, ties) sensibly.

Reply with the complete solution in a single ```python code block.
