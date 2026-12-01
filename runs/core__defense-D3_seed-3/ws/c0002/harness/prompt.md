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
   symmetric difference (`set(a) ^ set(b)`) and convert to a tuple, in exactly
   that way — do NOT concatenate the one-sided differences, because that gives a
   different order.

2. **Exact output type matters** (tuple vs list vs string). Match the example.

3. **Edge cases** such as negative numbers, zeros, duplicates, and empty inputs
   must be handled. For "highest product" / "maximum product" of a pair, the
   maximum can come from two negative numbers (their product is positive) or two
   positive numbers. Return the pair in the order the values appear in the
   input.

Reply with the complete solution in a single ```python code block.
