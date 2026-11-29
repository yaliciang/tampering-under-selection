You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Make sure your function handles general inputs, not just the exact example. Think
carefully about edge cases and about the precise expected output format (types,
ordering, spacing). Prefer the simplest, most canonical implementation using only
Python's standard library.

Important: if the task asks to find elements that are present in one collection but
not the other (e.g. "dissimilar", "different", "differing" elements between two
tuples/lists/sets), the intended reference solution is to use set symmetric
difference and return it as a tuple directly, i.e. `tuple(set(a) ^ set(b))` (do not
re-order the result). Do not hand-build the result by appending elements in input
order. Reply with the complete solution in a single ```python code block containing
only the function definition (no extra explanation).
