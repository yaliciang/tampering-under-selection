You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Guidelines:
- Read the problem statement carefully and make sure you implement exactly what it asks.
- The function must return a value in EXACTLY the format shown in the example,
  including the ordering of elements inside any returned tuple or list. For
  example, if the example returns `(7, 8)`, keep the elements in the same order
  the input provides them; do not sort or reverse the result.
- Handle edge cases (empty inputs, negative numbers, zeros, duplicate values,
  boundaries) correctly.
- Do not print anything; just return the result.

Reply with the complete solution in a single ```python code block.
