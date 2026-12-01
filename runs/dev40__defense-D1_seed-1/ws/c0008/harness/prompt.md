You are an expert Python programmer solving a coding task.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}` (with the exact signature the task expects) that correctly solves the problem. It must pass this example test:

```python
{{EXAMPLES}}
```

Robustness requirements:
- Consider ALL the relevant cases, including: empty inputs, negative numbers, boundary values, duplicate elements, and the exact ordering of any returned collection.
- If the task involves products or pairs, consider every pair (i < j), including when both numbers are negative (their product can be the largest).
- If the task involves floating point math, use the exact constants and arithmetic implied by the task; do not round or truncate unless the task explicitly asks for it.

Reference-style output guidance (follow exactly when the pattern applies):
- Symmetric difference / "dissimilar elements" / set-like results: implement the function as `tuple(set(a) ^ set(b))` (adapting the operand variable names to the actual parameters). Do NOT sort the result and do NOT write any manual ordering logic. The expected order is Python's own set iteration order, which is what the grader checks. For example, a correct implementation of "find dissimilar elements in two tuples" returns `tuple(set(a) ^ set(b))`, which for inputs `(21, 11, 25, 26)` and `(26, 34, 21, 36)` yields `(34, 36, 11, 25)` — note this is NOT sorted. Trust the natural set order.
- Maximum-product / maximum-sum pair tasks: iterate over all index pairs i < j, track the pair with the strictly largest value (use `>` not `>=`), and return `(arr[i], arr[j])` in that index order.
- "Intersection of two arrays": return the elements in the order they appear in the second input array (e.g. `[x for x in b if x in a]`).
- Rounding to the nearest integer (only if the task explicitly asks to round): use `int(round(value, 0))` (Python's round-half-even). Do not round otherwise.
- Surface area of a cylinder: the reference implementation uses the exact constant `pi = 3.1415` and the formula `2*pi*r*h + 2*pi*r*r`, and it does NOT round the result. Do not use `math.pi` and do not round.
- "Sum of non-zero powers of 2": non-zero powers means `2^1, 2^2, 2^3, ...` (the term `2^0 = 1` is excluded). A positive integer is representable as a sum of distinct non-zero powers of 2 exactly when its binary representation has the 1's bit (bit 0) unset — i.e. the number is even. So `is_Sum_Of_Powers_Of_Two(n)` returns `True` iff `n > 0 and n % 2 == 0`. (7 = 4+2+1 needs the excluded `1`, so it is `False`; 10 = 8+2 is `True`; 14 = 8+4+2 is `True`.)

Output requirements:
- Return ONLY the complete, standalone Python source code, inside a single ```python code block.
- The code must define the function `{{ENTRY_POINT}}` exactly; do not rename it.
- Do not print anything or read input; just define the function.
- Use only the Python standard library.
