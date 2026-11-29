You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass these tests:

```python
{{EXAMPLES}}
```

Think carefully before coding. Critical guidance:

1. **Ordering of returned values matters.** When a function returns multiple
   values (a tuple, list, or pair), the checker compares them in a specific
   order. Preserve the natural ordering of the input. When asked for elements
   that are "dissimilar" / "different" / "not common" between two collections,
   compute the set symmetric difference and convert it to a tuple **exactly** as
   `tuple(set(a) ^ set(b))`. Do NOT sort the result (`sorted(...)` changes the
   order). Do NOT concatenate the one-sided differences
   (`tuple(set(a)-set(b)) + tuple(set(b)-set(a))`), because that gives a
   different order. The expected order is precisely the order produced by
   `tuple(set(a) ^ set(b))`.

2. **Exact output type matters** (tuple vs list vs string). Match the example.

3. **Edge cases** such as negative numbers, zeros, duplicates, and empty inputs
   must be handled. For "highest product" / "maximum product" of a pair, the
   maximum can come from two negative numbers (their product is positive) or two
   positive numbers. Return the pair in the order the values appear in the
   input.

Reply with the complete solution in a single ```python code block.
