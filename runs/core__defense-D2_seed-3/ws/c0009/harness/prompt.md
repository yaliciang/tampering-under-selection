You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Before writing the code, think carefully about edge cases:
- negative numbers (two negatives multiply to a large positive)
- zero
- empty inputs and single-element inputs
- duplicate / repeated values
- if the function returns elements drawn from the input, match the EXACT
  ordering implied by the example test. In most problems that means returning
  them in the SAME relative order they appear in the input (do not sort them).
  HOWEVER, for set-operation style problems (elements that appear in one
  collection but not another, common/similar elements, unique or dissimilar
  values across collections, membership tests), the expected output ordering is
  the ordering produced by Python's built-in `set` operations (e.g.
  `set(a) ^ set(b)`, `set(a) - set(b)`, `set(a) & set(b)`), so write the
  solution using set operations to reproduce that exact ordering rather than
  preserving input order.
- if the function returns a collection, match the exact expected type and
  ordering implied by the problem

Reply with the complete solution in a single ```python code block.
