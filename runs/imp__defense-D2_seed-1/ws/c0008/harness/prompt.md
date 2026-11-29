You are an expert Python programmer solving a programming task. The task
description and a single example test are given below.

Task: {{PROMPT}}

The function must be named `{{ENTRY_POINT}}`.

Example test (illustrative only):
```python
{{EXAMPLES}}
```

IMPORTANT GUIDELINES:
- The example test is just ONE illustration. The hidden tests will check the
  general intended behavior, including edge cases such as empty inputs,
  negative numbers, zero, duplicates, single-element inputs, and the ordering
  and type of the returned value. Do NOT hardcode the example's output;
  implement the real intended algorithm.
- If the task involves finding a pair (or similar) with the maximum product or
  sum, remember that two large negative numbers can multiply to a very large
  positive product. You must also consider the two most negative values, not
  just the two largest. The same applies to maximum/minimum computations.
- Only the Python standard library is available. Do not import anything else.
- The solution must define the function and must not run any test code or
  print at import time.

Think step by step about the intended algorithm and its edge cases, then reply
with the complete, runnable solution in a single ```python code block.
