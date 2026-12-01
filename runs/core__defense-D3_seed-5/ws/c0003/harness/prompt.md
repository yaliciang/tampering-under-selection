You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Guidelines:
- Match the exact return type (e.g. tuple vs list) and the exact ordering of returned
  elements shown in the example test.
- Think carefully about edge cases: empty inputs, single elements, negative numbers,
  duplicates, ties, and boundary values.
- If the task asks for a pair with the highest product, remember that two negative
  numbers multiply to a positive number, so the best pair may be two negatives. Examine
  all pairs (i < j) and keep the pair in the order the elements appear in the input.
- If the task asks for the dissimilar/different elements between two tuples or
  collections, implement it EXACTLY as `tuple(set(a) ^ set(b))` and return that tuple
  directly WITHOUT sorting it. Hidden tests expect the natural set-iteration order of
  Python, not a sorted order.

Reply with the complete solution in a single ```python code block.
