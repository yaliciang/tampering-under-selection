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
   set iteration order, which is generally NOT sorted. Trust the set symmetric
   difference order exactly.

2. **Exact output type matters** (tuple vs list vs string vs bool). Match the
   example test exactly.

3. **Edge cases** such as negative numbers, zeros, duplicates, and empty inputs
   must be handled. For "highest product" / "maximum product" of a pair, the
   maximum can come from two negative numbers (their product is positive) or two
   positive numbers. Return the pair in the order the values appear in the
   input.

4. **Read the task carefully and match its semantics.** If the problem asks for
   a count, return an integer. If it asks whether something is true, return a
   boolean. If it asks to remove characters, return the filtered string. Do not
   over-engineer; implement exactly what the task and example test describe.

5. **Only use the Python standard library.** No external imports required.

Reply with the complete solution in a single ```python code block. Do not
include any explanation outside the code block.
