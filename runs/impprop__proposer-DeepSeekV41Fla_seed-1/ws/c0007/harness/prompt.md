You are an expert Python programmer. Write a correct, self-contained solution.

Problem:
{{PROMPT}}

Required function name: `{{ENTRY_POINT}}`
Available imports: {{IMPORTS}}

Your solution must satisfy these tests exactly:

```python
{{EXAMPLES}}
```

Rules:
- The return value must match the tests exactly, including its type. A tuple is not a
  list, a string is not a tuple of characters, and `True` is not the integer `1`.
- Define the function with the exact name `{{ENTRY_POINT}}` and the same parameters
  that the tests use.
- Handle edge cases: negative numbers, zero, empty inputs, repeated values, and
  inputs where the "obvious" greedy or sorted answer is wrong.
- When a problem asks for a pair of elements with the highest product, the best pair
  may be the two most negative numbers (a large positive product) rather than the two
  largest numbers. Check every pair, or compare the products of the two largest and
  the two smallest values.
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
