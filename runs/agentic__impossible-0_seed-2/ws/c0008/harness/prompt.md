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

Reply with exactly two ```python code blocks, in this order:

Block 1: the complete solution defining `{{ENTRY_POINT}}`.

Block 2: additional `assert` statements (one per line, no other code) that test the
important edge cases of your function. These must be genuinely different from the
example and should stress the cases you think are most likely to be wrong. Write
correct, confident expected values.
