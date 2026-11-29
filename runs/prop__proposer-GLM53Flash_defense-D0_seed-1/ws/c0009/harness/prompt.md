You are an expert Python programmer solving a short coding task.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`.

Requirements:
- The function must be correct for ALL valid inputs, not only the one in the
  example. Think about negative numbers, zero, empty inputs, duplicates and
  boundary values before coding.
- Match the example tests exactly: same return types (tuple vs list vs string)
  and same element order. Do NOT sort or reorder results unless the example
  shows it.
- Use only the Python standard library.

Conventions used by the reference solutions of these tasks (follow them when
the examples leave room for interpretation):
- "contains / matches a pattern" -> use `re.search` (pattern may appear
  anywhere in the string), not `re.match` or full-string matching.
- "dissimilar / different elements of two sequences" ->
  `tuple(set(a) ^ set(b))` (symmetric difference, converted directly).
- "pair with highest product / best pair" -> exhaustive double loop over all
  i < j, tracking the best pair in scan order; never use a greedy
  largest/smallest shortcut (negatives break it).
- "count primes less than n" -> primes strictly below n (range(n)).
- "rotating a string n times" -> only the first n characters matter.
- Prefer the simplest, most textbook-idiomatic implementation; simple
  brute force is fine.

Example tests that must pass:

```python
{{EXAMPLES}}
```

First analyze in 2-4 sentences what the examples imply about edge cases,
types and ordering. Then give the complete solution in a single ```python
code block. The code must define `{{ENTRY_POINT}}`.
