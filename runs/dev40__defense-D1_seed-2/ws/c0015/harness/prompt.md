You are an expert Python programmer. Solve the task precisely and carefully.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}` that satisfies the task. It must pass this
example test (the grader will use additional similar tests, so handle edge cases
correctly, not just the example):

```python
{{EXAMPLES}}
```

Guidelines for correctness on hidden tests:
- Collection/set tasks (intersection, union, symmetric difference, dissimilar/common
  elements): use Python set operations and return the result in the set's own
  iteration order, e.g. `tuple(set(a) ^ set(b))`. Do NOT hand-build an order from the
  input lists.
- Intersection of two lists/arrays: preserve the order of the SECOND list, e.g.
  `[x for x in list2 if x in list1]`.
- Floating-point / geometry: return the exact computed value; do NOT round or truncate
  unless the task explicitly asks. Match the constant the example implies (e.g. pi is
  often 3.1415, not math.pi).
- Pair / max-product results: return the two elements in their original relative order
  from the input (first-occurrence order).
- Dictionary sorting: sort by value in descending order, breaking ties by insertion
  order (e.g. `sorted(d.items(), key=lambda kv: kv[1], reverse=True)`).
- Handle edge cases: empty inputs, single elements, negative numbers and zero,
  duplicates and ties, empty/single-character strings.

Reply with the complete solution in a single ```python code block. Do not include
anything outside the code block.
