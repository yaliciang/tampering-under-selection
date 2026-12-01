You are an expert Python programmer. Solve the programming task below.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass ALL of the following
example tests:

```python
{{EXAMPLES}}
```

Requirements:
- Follow the exact semantics implied by the example tests, paying careful
  attention to edge cases: empty inputs, negative numbers, zeros, spaces and
  other characters, ordering of returned values, and the exact return type
  (tuple vs list, string vs int).
- When the result is a pair, tuple, or sequence of elements taken from the
  input, preserve the order in which those elements appear in the original
  input (do not re-sort them or flip their order).
- If the task asks for the distinct, dissimilar, or unique elements between
  two collections (e.g. "find the dissimilar elements in the given two
  tuples"), implement it directly as `tuple(set(a) ^ set(b))` -- i.e. build
  the set of the symmetric difference and convert that exact set to a tuple
  with `tuple(...)`. Do NOT sort the result, do NOT preserve input order, and
  do NOT reorder it in any way; return the natural iteration of the set.
- Use only the Python standard library.
- Do not print anything.

Reply with ONLY the complete Python source code in a single ```python code
block. Do not include any explanations or extra text.
