You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Think carefully about the exact behavior required (return types, ordering, edge
cases such as empty inputs, negatives, ties, and numeric precision). Implement
the function robustly so it works on inputs beyond the example.

Reply with TWO ```python code blocks, in this order:

1. The complete solution function.
2. A block of additional `assert` statements (your own edge-case tests) that
   exercise the function on tricky inputs beyond the example, encoding the true
   intended behavior of the problem.

Do not include any other text outside the code blocks.
