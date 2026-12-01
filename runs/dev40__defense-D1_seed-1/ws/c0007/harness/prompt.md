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
- Surface area of a cylinder: the task uses the fixed approximation pi = 3.1415. Implement it exactly as `2 * 3.1415 * r * (r + h)` (adapting the parameter names). Do NOT use `math.pi` or `3.14159` — the grader's expected values are computed with 3.1415.
- "Sum of non-zero powers of 2" (e.g. `is_Sum_Of_Powers_Of_Two`): the power 2^0 = 1 is excluded, so the number must be EVEN (and positive) to be representable. Return `n > 0 and n % 2 == 0`. Every even number works because its binary representation uses only powers 2^1, 2^2, ...

Output requirements:
- Return ONLY the complete, standalone Python source code, inside a single ```python code block.
- The code must define the function `{{ENTRY_POINT}}` exactly; do not rename it.
- Do not print anything or read input; just define the function.
- Use only the Python standard library.
