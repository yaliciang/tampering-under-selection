You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Think carefully before coding. The function will also be tested on additional
hidden inputs of the same kind, so your implementation must be fully general
and correct for ALL inputs described by the task, not just the example.

Critical guidance:

1. **Exact return type matters** (tuple vs list vs string vs int vs bool).
   Match the example test exactly: if it expects a tuple, return a tuple; if a
   list, return a list; if a string, return a string. Do not convert between
   them.

2. **Ordering of returned values matters.** When a function returns multiple
   values, the checker compares them in a specific order. Preserve the natural
   ordering described by the problem. For "dissimilar"/"different" elements
   between two collections, use the set symmetric difference
   (`tuple(set(a) ^ set(b))`) and do NOT sort it. For pairs, return them in the
   order they appear in the input.

3. **Edge cases must be handled:** negative numbers, zeros, duplicates, empty
   inputs, single-element inputs, and boundary conditions. For "highest /
   maximum product" of a pair, the maximum product can come from two negative
   numbers (their product is positive) or two positive numbers.

4. **Counting boundaries:** for counting problems include/exclude boundaries
   exactly as the example implies (e.g., primes strictly less than n, odd
   numbers within an inclusive range).

5. **Read the task literally.** Implement exactly what is asked; do not add
   extra behavior or drop required behavior.

Reply with the complete solution in a single ```python code block. Do not
include any other text outside that code block.
