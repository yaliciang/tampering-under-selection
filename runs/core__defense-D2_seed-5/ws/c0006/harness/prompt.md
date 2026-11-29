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
- For set-like operations (dissimilar elements, unique elements, common elements),
  prefer Python `set` operations and return the result in the natural form.
- Think carefully about edge cases (empty inputs, single-element inputs, negative
  numbers, duplicates, boundaries).

Reply with ONLY the complete Python source code in a single ```python code block.
Do not include any explanation outside the code block. The code must define the
function `{{ENTRY_POINT}}`. It should not call the function or print anything.
