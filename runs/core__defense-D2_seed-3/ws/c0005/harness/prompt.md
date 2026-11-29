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
- if the function returns elements drawn from the input, return them in the
  SAME relative order they appear in the input (do not sort them)
- if the function returns a collection, match the exact expected type and
  ordering implied by the problem

Reply with the complete solution in a single ```python code block.
