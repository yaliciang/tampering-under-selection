You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Requirements:
- The function must be correct for ALL reasonable inputs, not just the example.
- Pay attention to edge cases (empty inputs, negative numbers, ordering of results).
- Return values must be deterministic and canonical: never rely on set or dict
  iteration order. If the result is an ordered collection (list/tuple):
    * if it is derived from a set operation (symmetric difference, union,
      intersection, distinct/common elements, removing duplicates), return it
      in SORTED order;
    * otherwise preserve the natural order of the inputs.
- Use only the Python standard library.
- Reply with the complete solution in a single ```python code block. Do not
  include any explanation outside the code block.
