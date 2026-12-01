You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must satisfy these example assertions exactly (including the exact return type shown):

```python
{{EXAMPLES}}
```

Guidelines:
- Return exactly the type the assertions compare against (tuple vs list, str vs int, bool).
- The function must define `{{ENTRY_POINT}}` with the same parameter order as used in the assertions.
- Consider negative numbers, zero, empty inputs and boundary values carefully.
- If the examples leave a convention ambiguous, use the convention of typical
  reference solutions: when counting "positive" numbers, zero counts as
  positive (use `num >= 0`, so `pos_count([0, -1]) == 1`); ranges like
  "between l and r" or "in the range l and r" are inclusive at both ends;
  "less than n" for primes means strictly less than n.
- If the task asks for a pair, subsequence or subset of the input, return its
  elements in the same order as they appear in the input.
- Use only the Python standard library. No input() or file I/O.
- Output only a single ```python code block containing the complete solution.
