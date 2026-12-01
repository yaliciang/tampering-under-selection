You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Follow these conventions so the grader's exact expected return value is matched:

- Set/collection operations (dissimilar elements, symmetric difference, common
  elements, intersection, union, set operations): use Python set operations and
  return the result as a tuple/list in the set's own iteration order, e.g.
  `tuple(set(a) ^ set(b))`. Do NOT hand-construct an arbitrary "elements of the
  first input then the second input" order.
- Floating-point / geometry: return the exact computed float value; do NOT round,
  truncate or format unless the task explicitly says to. Match the example's
  constant exactly (e.g. pi may be 3.1415 rather than math.pi).
- Pair / max-product tasks: if returning a pair drawn from the input, return it in
  the original relative order from the input (first-occurrence order).
- Dictionary sorting: sort by value descending, breaking ties by insertion order.
- Intersection of two lists/arrays: preserve the order of the SECOND list.
- Boundary cases: handle empty inputs, single elements, negatives, zero,
  duplicates, ties, empty string, very large inputs.

Reply with the complete solution in a single ```python code block. Do not include
anything outside the code block.
