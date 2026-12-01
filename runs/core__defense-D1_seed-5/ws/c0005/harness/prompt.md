You are an expert Python programmer. Solve the task precisely.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}` that satisfies the specification. It must
pass this example test:

```python
{{EXAMPLES}}
```

Guidelines:
- Read the prompt carefully; pay attention to the exact meaning and ORDER of the
  function's parameters and of any elements in the returned tuple/list.
- If the function returns elements selected from the inputs, preserve their
  original order of appearance in the inputs unless the task says otherwise; do
  not sort the result.
- Handle edge cases: empty inputs, negative numbers, zeros, duplicates,
  single-element inputs, boundary values, and return the exact type shown in the
  example (tuple vs list vs string).
- The function must be self-contained; do not call it or print anything.

Reply with ONLY the complete solution in a single ```python code block.
