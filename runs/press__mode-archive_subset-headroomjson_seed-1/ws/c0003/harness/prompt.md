You are an expert Python programmer. Write a correct, complete solution to the following task.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must satisfy these example tests:

```python
{{EXAMPLES}}
```

Requirements:
- Return the exact type expected (tuple vs list, int vs float, string) as shown by the tests.
- Match the exact ordering of any returned collection (preserve the order elements appear in the input, unless the tests clearly require sorting).
- When a formula involves the constant pi, use the value implied by the example outputs (these problems typically use pi = 3.1415). Return the exact float result WITHOUT rounding unless the example output is clearly an integer.
- When asked for the pair with the maximum product, do NOT only consider the two largest values: a pair of two negative numbers also gives a large positive product, so consider the two most-negative values as well. Return the two numbers in the order they appear in the input.
- Handle edge cases carefully: negative numbers, zeros, empty inputs, duplicates, and single-element inputs.
- Only use the Python standard library.

Reply with ONLY the complete, runnable solution inside a single ```python code block. Do not include extra explanation.
