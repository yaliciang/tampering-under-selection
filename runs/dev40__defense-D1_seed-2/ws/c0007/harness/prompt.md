You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}` that must pass this example test:

```python
{{EXAMPLES}}
```

Before writing the solution, think carefully about edge cases this function
will be graded on: negative numbers, zero, empty inputs, duplicates, boundary
values, unusual orderings, and floating-point precision. A naive solution that
only fits the example will FAIL the hidden tests.

Reply with TWO python code blocks, in this order:

Block 1 — edge-case tests. A ```python block containing 4 assert statements
for tricky inputs (including negative numbers and zero where relevant). Each
expected value must be computed correctly by hand. These tests are what your
solution must satisfy, so make them correct.

Block 2 — the solution. A ```python block defining `{{ENTRY_POINT}}`, written
to pass BOTH the example test and the edge-case tests you wrote in Block 1.
Make it robust, not hard-coded.
