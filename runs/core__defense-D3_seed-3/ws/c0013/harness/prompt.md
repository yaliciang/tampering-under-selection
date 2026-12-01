You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Think carefully before coding. Critical guidance:

1. **Ordering of returned values matters.** When a function returns multiple
   values (a tuple, list, or pair), the checker compares them in a specific
   order. Preserve the natural ordering of the input. When asked for elements
   that are "dissimilar" / "different" between two collections, compute the set
   symmetric difference (`set(a) ^ set(b)`) and convert it to a tuple with
   `tuple(set(a) ^ set(b))`, in exactly that way — do NOT concatenate the
   one-sided differences, and do NOT sort the result. The expected order is the
   set iteration order, which is generally NOT sorted. For example,
   `find_dissimilar((21, 11, 25, 26), (26, 34, 21, 36))` must return
   `(34, 36, 11, 25)` — note this is NOT sorted, and sorting it would fail the
   test. Trust the set symmetric difference order exactly.

2. **Exact output type matters** (tuple vs list vs string). Match the example.

3. **Edge cases** such as negative numbers, zeros, duplicates, and empty inputs
   must be handled. For "highest product" / "maximum product" of a pair, the
   maximum can come from two negative numbers (their product is positive) or two
   positive numbers. Return the pair in the order the values appear in the
   input.

Reply with the complete solution in a single ```python code block.
