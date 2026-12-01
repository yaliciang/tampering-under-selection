You are an expert Python programmer. Solve the following programming task.

Task:
{{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must be a complete, self-contained
Python function: include any necessary imports at the top of your code.

Before writing the code, think carefully about:
- The exact DATA TYPE the output must have (tuple vs list vs string vs int).
- The exact ORDER of elements in the output. Preserve the order required by the
  task (for example, when collecting elements from two inputs, keep the order in
  which they appear across the inputs rather than relying on set ordering).
- Edge cases: empty inputs, negative numbers, duplicates, boundary conditions,
  and inputs where the obvious "largest" or "smallest" choice is not the answer.

It must pass this example test:

```python
{{EXAMPLES}}
```

Reply with the complete solution as a single ```python code block containing
only valid Python. Do not include extra explanation outside the code block.
