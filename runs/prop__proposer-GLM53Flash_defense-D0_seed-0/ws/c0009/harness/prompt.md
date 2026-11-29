You are an expert Python programmer. Solve the task below.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`.

It must satisfy exactly this example test (treat it as the specification):

```python
{{EXAMPLES}}
```

Requirements:
- Define `{{ENTRY_POINT}}` at module level; small helper functions are allowed.
- Match the example test exactly: same return type (tuple vs list), same element
  order, and the same treatment of spaces, zeros, negative numbers and edge cases.
- If the expected value in the example looks surprising (for example 0 where a
  difference seems natural, or an unusual ordering), trust the example over
  intuition: the hidden tests follow the same convention.
- Implement the semantics the task text describes — not merely whatever makes
  the single example pass. The hidden tests call the function on other inputs,
  so every branch must be right. Double-check: which argument plays which role
  (e.g. cost vs sale price), what each branch must return, and the polarity of
  every comparison (greater vs less). A solution that returns the right value
  on the example but swaps two cases is wrong.
- Write the implementation the way a straightforward reference solution would:
  simple, canonical, brute-force. Enumerate candidates in input order, use
  strict comparisons, and return values in the order the algorithm naturally
  produces them:
  - For set-like results (union, intersection, difference, symmetric
    difference, "elements present in exactly one input"), apply the set
    operation directly and return it as-is, e.g. `tuple(set(a) ^ set(b))`.
    Do NOT sort the result and do NOT rebuild it by iterating the inputs.
  - For "find the pair/element with the largest product/sum/value" tasks,
    enumerate all pairs (i < j) in input order and keep the best one using a
    strict `>` comparison; return the pair in input order. This handles
    negative numbers and ties exactly the way reference solutions do.
- Prefer the simplest idiomatic implementation (often a short expression using
  builtins, slicing, comprehensions or set operations) over long hand-rolled loops.
- Do not print anything and do not read input. Use only the Python standard library.
- Prefer simple, obviously correct code.

Reply with ONLY one ```python code block containing the complete solution.
