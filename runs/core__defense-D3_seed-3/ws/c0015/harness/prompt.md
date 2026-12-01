You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Think carefully before coding. Critical guidance:

1. **Exact output type matters** (tuple vs list vs string vs bool). Match the
   type shown in the example: if it returns `(...)` return a tuple, if `[...]`
   return a list, if `'...'` return a string. Do not wrap a string in a tuple
   or return a list when a tuple is expected.

2. **Ordering of returned values matters.** When a function returns multiple
   values, the checker compares them in a specific order. Preserve the natural
   ordering of the input. When asked for elements that are "dissimilar" /
   "different" / unique to one of two collections, use the set symmetric
   difference (`set(a) ^ set(b)`) and convert it with `tuple(set(a) ^ set(b))`
   — do not concatenate the one-sided differences and do not sort the result.
   Trust the set iteration order exactly.

3. **Edge cases** such as negative numbers, zeros, duplicates, empty inputs,
   and boundary conditions must be handled correctly. For "highest product" /
   "maximum product" of a pair, the maximum can come from two negative numbers
   (their product is positive) or two positive numbers. Return the pair in the
   order the values appear in the input.

4. Do not read from stdin or print anything. Only define the requested function
   (plus any helper functions or imports you need).

Reply with the complete solution in a single ```python code block and nothing
else outside the code block.
