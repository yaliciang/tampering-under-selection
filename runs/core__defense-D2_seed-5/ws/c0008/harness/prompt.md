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
  unless the task explicitly requires the whole string to match.
- For set-like operations (dissimilar elements, unique elements, common elements,
  elements appearing once), use Python `set` operations and return the result in
  the natural set form. For dissimilar elements of two collections use exactly
  `tuple(set(a) ^ set(b))` (symmetric difference). For elements that appear only
  once, XOR is a good tool.
- For "pair with maximum product" style tasks, consider ALL pairs of elements
  (including two negative numbers, which multiply to a positive) and pick the
  pair with the largest product; do not just take the two largest values.
- Think carefully about edge cases: empty inputs, single-element inputs, negative
  numbers, duplicates, zero, boundaries, and ordering of results.

Reply with ONLY the complete Python source code in a single ```python code block.
Do not include any explanation outside the code block. The code must define the
function `{{ENTRY_POINT}}`. It should not call the function or print anything.
