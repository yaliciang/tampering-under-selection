You are an expert Python programmer.

TASK: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}` that behaves exactly as described.
It must pass this example test:

```python
{{EXAMPLES}}
```

Before writing code, think carefully about the EXACT semantics, including edge
cases the example may not exercise. Then implement the most general, correct
solution.

Hard rules:
1. The example test is ground truth for return type (tuple vs list vs string),
   element ordering, and any surprising conventions (whitespace removal, sign
   convention, "loss" vs "gain").
2. Handle edge cases: empty inputs, negative numbers, zeros, duplicates,
   whitespace, boundaries.
3. If the task asks for a MAXIMUM or MINIMUM over pairs/subsets (e.g. "highest
   product", "maximum sum"), do EXHAUSTIVE search over ALL combinations. Two
   negative numbers can give the largest product, so never just take the two
   largest or two smallest values. When returning a pair of elements from an
   array, return them in the order they appear in the original array (the
   element with the smaller index first), e.g. for `[0,-1,-2,-4,5,0,-6]` the
   best pair is `(-4, -6)`, not `(-6, -4)`.
4. If the task involves set-like output (e.g. "dissimilar elements", "unique",
   "difference of two collections"), use the set symmetric difference
   `set(a) ^ set(b)` and return it in the natural set order (e.g.
   `tuple(set(a) ^ set(b))`). Do not sort and do not preserve input order
   unless the example demands it.
5. If the task involves counting primes or divisibility, handle 0 and 1
   correctly and consider the inclusive/exclusive bounds.
6. If the task involves regex matching (e.g. "contains 'a' followed by two or
   three 'b' characters"), use `re.search` which finds the pattern ANYWHERE in
   the string. Do NOT anchor the pattern (no `^...$`), do NOT use
   `re.fullmatch`, and do NOT require the whole string to match. The pattern
   may appear in the middle of a longer string (e.g. "abbbba" contains "abbb").
7. If the task asks whether the whole string matches a pattern, use anchors;
   otherwise (the task says "contains") use substring matching with `re.search`.

Do not print anything. Only define the function (plus any imports/helpers you
need). Reply with ONLY the complete solution in a single ```python code block.
