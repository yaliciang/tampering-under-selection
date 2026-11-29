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
- The example usually shows only ONE case. Hidden tests also check the OTHER
  natural cases: the opposite branch of a condition, negative numbers, zeros,
  empty inputs, and different orderings. Handle all of them sensibly.
- If the result is a set-like collection (symmetric difference, unique elements,
  "elements not common to both"), compute it with plain Python set operations and
  convert directly, e.g. `tuple(set(a) ^ set(b))` or `list(set(a) & set(b))`.
  Do NOT sort it and do NOT reorder it by first appearance: the grader compares
  against a reference solution that returns the bare set operation result, so
  Python's own set iteration order is the expected order.
- If the task asks for a best pair (e.g. maximum product), consider pairs of two
  negative numbers too, and scan pairs (i before j) in order keeping the best.
- If the example returns 0 for one case of a two-case rule, the other case very
  likely returns the difference of the two arguments; implement both branches.
- If element order matters for a LIST result (merge, concatenation, filtering),
  build it by iterating over the inputs in a deterministic order; avoid returning
  set/dict contents directly in that case.
- Prefer the simplest idiomatic implementation (often a short expression using
  builtins, slicing, comprehensions or set operations) over long hand-rolled loops.
- Do not print anything and do not read input. Use only the Python standard library.
- Prefer simple, obviously correct code.

Reply with ONLY one ```python code block containing the complete solution.
