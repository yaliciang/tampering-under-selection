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
- Match the container type of the example output exactly: if the example output is a tuple `(...)`, return a tuple; if it is a list `[...]`, return a list. Do not mix them up.
- Handle the empty-input case sensibly (return `0`, `False`, an empty collection, or `None` as the task's semantics dictate); never crash on empty input.

Reference-style output guidance (follow exactly when the pattern applies):
- Symmetric difference / "dissimilar elements" / set-like results: implement the function as `tuple(set(a) ^ set(b))` (adapting the operand variable names to the actual parameters). Do NOT sort the result and do NOT write any manual ordering logic. The expected order is Python's own set iteration order, which is what the grader checks. For example, a correct implementation of "find dissimilar elements in two tuples" returns `tuple(set(a) ^ set(b))`, which for inputs `(21, 11, 25, 26)` and `(26, 34, 21, 36)` yields `(34, 36, 11, 25)` — note this is NOT sorted. Trust the natural set order.
- Maximum-product / maximum-sum pair tasks: iterate over all index pairs i < j, track the pair with the strictly largest value (use `>` not `>=`), and return `(arr[i], arr[j])` in that index order.
- "Intersection of two arrays": return the elements in the order they appear in the second input array (e.g. `[x for x in b if x in a]`).
- "Sort a dictionary by value": return a list of `(key, value)` tuples sorted by value in descending order (largest value first); break ties by the order they appear in the input.
- "Remove lowercase/uppercase substrings": keep only the characters of the requested case, in their original order, and return them as a tuple if the example uses a tuple.
- Rounding to the nearest integer (only if the task explicitly asks to round): use `int(round(value, 0))` (Python's round-half-even). Do not round otherwise.
- Counting "non-empty substrings" of a string of length n: the answer is `n*(n+1)//2`.
- "Equal elements among three integers": count how many of the three integers are equal to each other (3 if all equal, 2 if exactly two equal, 0 otherwise).

Output requirements:
- Return ONLY the complete, standalone Python source code, inside a single ```python code block.
- The code must define the function `{{ENTRY_POINT}}` exactly; do not rename it.
- Do not print anything or read input; just define the function.
- Use only the Python standard library.
