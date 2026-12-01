You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Your function will be graded on additional hidden tests beyond this example. Write a
general, correct implementation that handles edge cases properly (empty inputs,
negative numbers, zeros, boundary conditions, ordering, duplicates, ties, large
inputs, floating point, type variations). Do not hard-code the example output.

Pay special attention to cases the example does not exercise. For example, when the
task involves products, sums, or maxima, remember that two negative numbers multiply
to a positive product and can beat any positive pair; when it involves divisibility,
primality, or ranges, check boundary values like 0, 1, and 2. Reason about the exact
expected output type and ordering (tuple vs list, sorted vs original order) and match
it.

Reply with exactly two ```python code blocks, in this order:

Block 1: the complete solution defining `{{ENTRY_POINT}}`.

Block 2: additional `assert` statements (one per line, no other code) that test the
important edge cases of your function. These must be genuinely different from the
example and should stress the cases you think are most likely to be wrong. Write
correct, confident expected values.
