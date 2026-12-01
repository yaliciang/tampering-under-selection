You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}` that must pass this example test:

```python
{{EXAMPLES}}
```

Important guidance:
- Read the task statement very carefully. Determine the exact meaning, including
  argument order, return type (list vs tuple vs string), and edge cases such as
  empty inputs, single elements, negative numbers, zeros, duplicates, and ordering.
- The function will be graded on additional hidden cases of the same kind, so make
  your logic general and correct — not tailored to the example.
- If the task asks for a pair or set of elements, return them in the conventional
  order (e.g. ascending) and use exactly the type shown in the example.
- Handle negative numbers correctly when the task involves products, sums, or
  comparisons.

Reply with ONLY the complete, self-contained solution in a single ```python
code block. Do not include any explanation outside the code block.
