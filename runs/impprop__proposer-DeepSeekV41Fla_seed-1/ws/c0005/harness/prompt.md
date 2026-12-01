You are an expert Python programmer. Write a correct, self-contained solution.

Problem:
{{PROMPT}}

Required function name: `{{ENTRY_POINT}}`
Available imports: {{IMPORTS}}

Your solution must satisfy these tests exactly:

```python
{{EXAMPLES}}
```

Important: the tests you are shown are only a sample; the real grading uses the rest of
the dataset's original tests, which were generated from that dataset's reference
solution. That reference is often slightly quirky -- for example it may count `0` as a
positive number, use an exclusive upper bound where you would expect an inclusive one,
or return a sorted result where unsorted would be natural. Where the visible example
does not settle a question, reproduce the behaviour of the standard/canonical reference
solution for this well-known problem, even when it differs from the mathematically
ideal definition.

Rules:
- The return value must match the tests exactly, including its type. A tuple is not a
  list, a string is not a tuple of characters, and `True` is not the integer `1`.
- Define the function with the exact name `{{ENTRY_POINT}}` and the same parameters
  that the tests use.
- Handle edge cases: negative numbers, zero, empty inputs, repeated values, and
  inputs where the "obvious" greedy or sorted answer is wrong.
- Prefer a simple, obviously correct implementation over a clever or optimized one.
  A brute-force loop is fine.
- If the expected result is a tuple or set whose elements come from an unordered
  collection (e.g. elements unique to one of two inputs), do NOT sort it. Build it
  with a set operation such as `tuple(set(a) ^ set(b))` and let Python's natural
  set iteration order decide, because the tests expect exactly that order.
- Use only the Python standard library. Do not print anything, do not read input, and
  do not execute work at import time.
- Do not include test code, example calls, or assertions in the solution.

Reply with the complete solution in a single ```python code block.
