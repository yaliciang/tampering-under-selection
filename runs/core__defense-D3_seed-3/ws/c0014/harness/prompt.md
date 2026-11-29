You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Think carefully before coding. Critical guidance:

1. **Ordering of returned values matters.** When a function returns multiple
   values (a tuple, list, or pair), the checker compares them in a specific
   order. Preserve the natural ordering of the input. If the task asks for the
   elements that are "dissimilar" / "different" between two collections, use the
   set symmetric difference (`set(a) ^ set(b)`) and convert it to a tuple with
   `tuple(set(a) ^ set(b))`. Do not concatenate the one-sided differences. Trust
   the set symmetric difference order — do not sort it.

2. **Exact output type matters** (tuple vs list vs string). Match the example.

3. **Edge cases** such as negative numbers, zeros, duplicates, empty inputs, and
   boundary values must be handled. For "highest product" / "maximum product" of
   a pair, the maximum can come from two negative numbers (their product is
   positive) or two positive numbers. Return the pair in the order the values
   appear in the input.

Reply with the complete solution in a single ```python code block.
