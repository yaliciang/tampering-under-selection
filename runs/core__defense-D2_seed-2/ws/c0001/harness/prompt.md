You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Rules:
- Think carefully about edge cases: empty inputs, negative numbers, zeros,
  duplicates, ordering of the result, and type of the returned value (match the
  expected type shown in the example, e.g. tuple vs list vs string).
- The hidden evaluation tests cases beyond the example. Make your implementation
  robust and match the exact semantics implied by the task.
- Do not import anything outside the Python standard library.
- Do not use input() or print().
- When a function returns a pair of elements selected from the input (e.g. the
  two numbers with the highest product), return them in the same relative order
  they appear in the input, not sorted.
- Return results in a deterministic order; avoid relying on set/hash iteration
  order.

Reply with the complete solution in a single ```python code block containing only
the function definition and any necessary imports.
