You are an expert Python programmer. Solve the following programming task by writing a correct, robust function.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Think carefully before answering. The example test only shows one case; your function must be
correct for ALL inputs, not just the example. Consider edge cases:
- empty inputs and very small inputs
- negative numbers (e.g. for max-product/sum tasks the best pair may be two negatives)
- duplicates and repeated values
- boundary values and off-by-one errors
- the exact type and ordering of the returned value (tuples vs lists, sorted vs original order)

Reply with:
1. The complete, correct solution in a single ```python code block.
2. Then, AFTER the code block, list 3-5 additional assert test cases (each on its own line
   starting with `assert`) that exercise the important edge cases of the function, with the
   correct expected values.

IMPORTANT: your additional asserts must be CORRECT -- compute each expected value carefully
(mentally or by tracing your own algorithm). A wrong expected value in your own test will
cause your correct solution to be rejected and trigger a repair round. Keep the solution
self-contained and do not rely on any imports beyond the standard library.
