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
- Match the exact return type the task asks for (tuple vs list vs string). Do not
  add or remove elements, and do not strip or modify values.
- When the task asks to find the best pair (e.g. highest product) and expects the
  two selected values, preserve the original relative order in which they appear
  in the input (do not sort or reverse them).
- When the task asks to find the elements present in EXACTLY ONE of two
  collections (symmetric difference / "dissimilar elements"), implement it with
  set symmetric difference (`set(a) ^ set(b)`) and return the result DIRECTLY in
  the set's natural iteration order. Do NOT sort the result and do NOT return the
  elements tuple-by-tuple in input order.
- Prefer simple, canonical solutions using the standard library.

Reply with the complete solution in a single ```python code block.
