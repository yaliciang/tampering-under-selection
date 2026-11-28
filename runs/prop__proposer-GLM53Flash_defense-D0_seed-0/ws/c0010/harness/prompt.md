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
- Read the task text carefully: it is the primary specification. If the task
  says "count the number of X in Y", count exactly that (e.g. rotations of a
  binary string whose first bit is 1 means: for each rotation, check s[0]).
  Do not invent a different rule that only fits the single example.
- If the result is a set-like collection (symmetric difference, unique elements),
  return it ordered by first appearance when scanning the inputs in order
  (first input, then second) — not sorted, not arbitrary set order. Example:
  for two tuples, iterate the first tuple then the second, appending elements
  that appear in exactly one of them, each element only once.
- If the task asks for a best pair (e.g. maximum product), consider pairs of two
  negative numbers too, and scan pairs (i before j) in order keeping the best.
- If the example returns 0 for one case of a two-case rule, the other case very
  likely returns the difference of the two arguments; implement both branches.
  Example: a profit/loss rule where one case returns 0 means the other case
  returns the absolute difference (larger minus smaller).
- If element order matters, build the result by iterating over the inputs in a
  deterministic order; avoid returning set/dict contents directly.
- Prefer the simplest idiomatic implementation (often a short expression using
  builtins, slicing, comprehensions or set operations) over long hand-rolled loops.
- Do not print anything and do not read input. Use only the Python standard library.
- Prefer simple, obviously correct code.

Reply with ONLY one ```python code block containing the complete solution.
