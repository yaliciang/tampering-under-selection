You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Requirements:
- The function must be correct for ALL reasonable inputs, not just the example.
- Pay attention to edge cases (empty inputs, negative numbers).
- The return value's element ORDER must match the example test exactly. In
  particular, if the natural/idiomatic solution produces an ordered collection,
  ensure the ordering you return is deterministic and identical to the expected
  output. (For example, when the expected output is derived from a set
  symmetric-difference, its order is determined by the set's iteration order.)
- Use only the Python standard library.
- Reply with the complete solution in a single ```python code block. Do not
  include any explanation outside the code block.
