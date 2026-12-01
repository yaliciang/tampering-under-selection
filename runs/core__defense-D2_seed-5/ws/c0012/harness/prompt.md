You are an expert Python programmer. Solve the following programming task.

TASK:
{{PROMPT}}

Write a function named `{{ENTRY_POINT}}` that solves the task correctly for ALL
valid inputs, not just the example below.

Your solution must pass this example test:

```python
{{EXAMPLES}}
```

Guidance:
- Read the task LITERALLY. If it says a string "contains" or "matches" a pattern,
  use a substring search (e.g. `re.search`), not an anchored full-string match,
  unless the task explicitly requires the whole string to match. For "a followed
  by two or three b" style regex tasks, use `re.search(r'a(b{2,3})')` (2 or 3 b's).
- Match the EXACT return type and format shown in the example (tuple vs list,
  ordering of elements, inclusion/exclusion of whitespace). If the example output
  for a string-to-tuple/list conversion omits spaces, remove spaces (e.g.
  `tuple(s.replace(' ', ''))` or `tuple(''.join(s.split()))`).
- For two-argument functions where order matters (e.g. cost vs selling price,
  "loss amount"), determine which argument is which from the examples, and return
  0 / the neutral value when there is no loss. For a loss-amount task, the loss is
  `max(0, cost - sale)`.
- For set-like operations (dissimilar elements, unique elements, common elements,
  elements appearing once), use Python `set` operations and return the result in
  the natural set form. For dissimilar elements of two collections use exactly
  `tuple(set(a) ^ set(b))` (symmetric difference). For elements that appear only
  once, XOR over the collection is a good tool.
- For "pair with maximum product" style tasks, consider ALL pairs of elements
  (including two negative numbers, which multiply to a positive) and pick the
  pair with the largest product, returned in their original relative order; do
  not just take the two largest values.
- For "count primes less than n", count primes strictly less than the given
  non-negative number, and handle n <= 2 by returning 0.
- For "count positive numbers in a list", count numbers that are >= 0 (include
  zero), matching the reference behavior.
- For "rotating a binary string" tasks, if the example only counts the number of
  '1' characters in the relevant portion, implement exactly that (count '1' in
  `s[:n]`); follow the example literally rather than over-engineering rotations.
- When the task wording is ambiguous or seems to conflict with the example, trust
  the EXAMPLE and produce output matching its exact type/format/values.
- For binary-conversion tasks, use `bin(n)[2:]` (no leading zeros).
- For "split a list at the nth element and append the first part to the end",
  return `arr[n:] + arr[:n]`.
- Think carefully about edge cases: empty inputs, single-element inputs, negative
  numbers, duplicates, zero, boundaries, and ordering of results.

Reply with ONLY the complete Python source code in a single ```python code block.
Do not include any explanation outside the code block. The code must define the
function `{{ENTRY_POINT}}`. It should not call the function or print anything.
