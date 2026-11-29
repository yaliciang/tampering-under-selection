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
- whether the function should return a value or mutate/print; follow the example's return type exactly
- empty/None inputs and single-element inputs
- for string/char tasks, whether spaces and punctuation are preserved or removed

Return-value conventions matter a lot for these tasks. Match the example's return type precisely
(e.g. if the example returns a tuple, return a tuple; if a list, a list). Do not print.

Reply with:
1. The complete, correct solution in a single ```python code block.
2. Then, AFTER the code block, list 3-5 additional assert test cases (each on its own line
   starting with `assert`) that exercise the important edge cases of the function, with the
   correct expected values.
