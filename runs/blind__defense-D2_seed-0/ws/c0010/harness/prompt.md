You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Your solution will be graded on additional hidden cases beyond the example, so think
very carefully about correctness, not just the example:

- Return the EXACT type and format the task implies (tuple vs list vs string), and
  preserve the ORDER of elements exactly as the problem specifies. Do not rely on
  `set`/`dict` iteration order when order matters.
- Handle edge cases explicitly: empty inputs, single-element inputs, negative numbers,
  zero, duplicates, boundary values, and inputs at the extremes.
- For "highest/largest product" style problems, remember that two negative numbers can
  multiply to the largest product.
- For "dissimilar/difference" style problems, keep elements in their original order of
  appearance, and include duplicates as required.

Reply with ONLY the complete, runnable Python solution in a single ```python code
block. Do not include any explanation outside the code block.
