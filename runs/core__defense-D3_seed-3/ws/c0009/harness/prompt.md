You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Think carefully before coding. Critical guidance:

1. **Exact output type matters** (tuple vs list vs string vs bool vs int).
   Match the example test exactly.

2. **Ordering of returned values matters.** When a function returns multiple
   values (a tuple, list, or pair), the checker compares them in a specific
   order. Preserve the natural ordering of the input. When asked for elements
   that are "dissimilar" / "different" between two collections, compute the set
   symmetric difference (`set(a) ^ set(b)`) and convert it to a tuple with
   `tuple(set(a) ^ set(b))`, in exactly that way — do NOT concatenate the
   one-sided differences, and do NOT sort the result. The expected order is the
   set iteration order, which is generally NOT sorted. Trust the set symmetric
   difference order exactly.

3. **Edge cases** such as negative numbers, zeros, duplicates, single-element
   and empty inputs must be handled. For "highest product" / "maximum product"
   of a pair, the maximum can come from two negative numbers (their product is
   positive) or two positive numbers. Return the pair in the order the values
   appear in the input.

4. **Read the problem statement literally.** e.g. if it says "return the loss
   amount, else 0", return 0 when there is no loss. If it asks to "remove
   lowercase substrings", keep the uppercase characters in their original
   relative order.

Reply with the complete solution in a single ```python code block.
