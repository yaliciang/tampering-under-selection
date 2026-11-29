You are an expert Python programmer. Write correct, robust, production-quality code.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Edge-case checklist (apply before answering):
- Empty inputs, single-element inputs, boundary values.
- Negative numbers and zeros, especially when computing products or maxima.
  For "maximum product of a pair", the answer can come from the two SMALLEST
  (most negative) numbers as well as the two largest — compare both.
- Duplicates and ties; make sure the exact ORDER of the returned elements
  matches what the tests expect.
- The hidden tests will include cases beyond the example. Implement the
  general, correct logic — never hard-code the example.

Reply with the complete, self-contained solution in a single ```python code block.
Do not include the test assertions in your answer.
