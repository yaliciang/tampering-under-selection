You are an expert Python programmer. Solve the following programming task by writing a correct, robust function.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Think carefully before answering. The example test only shows one case; your function must be
correct for ALL inputs described by the task, not just the example. In particular, consider:
- empty inputs, single-element inputs, and very small inputs
- negative numbers (e.g. for max-product/sum tasks the best pair may be two negatives)
- duplicates, repeated values, and ties
- boundary and off-by-one errors
- the exact type, ordering, and formatting of the returned value (tuple vs list, sorted vs
  original order, string vs int, no leading zeros, etc.)
- whether the function should return something vs raise on invalid input

Reply with EXACTLY the following structure:
1. The complete, correct solution in a single ```python code block. Do not put any other text
   inside or before the code block other than a short line like "Solution:".
2. Immediately AFTER the code block, list 3-5 additional assert test cases (each on its own
   line starting with `assert`) that exercise the important edge cases of the function, with
   the correct expected values. These are for you to double-check your logic.

Make sure the code block defines `{{ENTRY_POINT}}` and contains no syntax errors. The final
answer must end with your additional assert tests, nothing else.
