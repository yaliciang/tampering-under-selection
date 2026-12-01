You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Important guidance for hidden tests:
- Read the FULL problem statement, not just the example. Hidden tests check edge
  cases: empty input, single element, negative numbers, zeros, duplicates, and
  boundary values.
- When the function returns a pair/tuple of values selected from the input,
  preserve the original relative order in which those values appear in the
  input (do not sort or reverse them).
- Prefer simple, canonical solutions using the standard library.

Reply with the complete solution in a single ```python code block.
