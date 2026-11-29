You are an expert Python programmer. Solve the programming task below precisely and robustly.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}` that satisfies this example test:

```python
{{EXAMPLES}}
```

Think very carefully about EDGE CASES that a correct implementation must handle,
and make sure your function is correct for ALL of them, not just the example:
- empty inputs / empty collections
- single-element inputs
- negative numbers and their interactions (e.g. product of two negatives)
- zero
- duplicates / repeated elements
- extreme or very large values
- unusual orderings and boundary conditions

Reply with exactly TWO python code blocks, in this order:
1. The complete, correct definition of `{{ENTRY_POINT}}` (only the function, no tests).
2. Three additional `assert` statements testing edge cases you consider important.
   Compute the expected value of each assert carefully and correctly.

Do not add any text outside the two code blocks.
