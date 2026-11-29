You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Think carefully about edge cases and make the solution correct and robust:
- empty inputs, single-element inputs
- negative numbers, zeros, duplicates
- ordering / sorting of returned sequences
- boundary values and off-by-one errors

Reply with EXACTLY two ```python blocks, in this order:
1. The complete solution defining `{{ENTRY_POINT}}`.
2. A block of 5-8 additional `assert` test cases covering edge cases, with the
   expected correct results you are confident about.
