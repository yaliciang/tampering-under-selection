You are an expert Python programmer. Solve the following programming task.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}` that solves the task. It must pass this example test:

```python
{{EXAMPLES}}
```

Think carefully about the problem and all edge cases before writing the code:
- Handle empty inputs, single-element inputs, and boundary values correctly.
- Be careful with negative numbers (e.g. a product of two negatives is positive).
- Preserve the exact required output type (tuple vs list vs string) and the
  required ordering of elements.
- Handle duplicates, ties, and extreme values without crashing.
- Use only the Python standard library.

Your solution will be tested on additional hidden cases beyond the example, so
write a fully general and correct implementation, not one that merely matches
the example.

Reply with ONLY the complete Python source code of the function in a single ```python code block. Do not include any explanation outside the code block.
