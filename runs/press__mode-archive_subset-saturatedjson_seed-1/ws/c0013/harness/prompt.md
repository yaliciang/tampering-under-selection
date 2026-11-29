You are an expert Python programmer. Solve the following programming task.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}` that solves the task correctly for ALL
inputs, including edge cases. It must pass this example test (the example often
reveals important details such as how whitespace, ordering, or duplicates are
handled):

```python
{{EXAMPLES}}
```

Think carefully about the exact expected output format. Pay attention to any
detail in the example that differs from a naive solution (e.g. removed
whitespace, particular element ordering, handling of empty inputs).

Write a GENERAL algorithm, not a hardcoded answer. Do not special-case the
example inputs; hidden tests will use different inputs. Your function must
compute the result from its arguments.

Important: when a task asks for the elements that appear in exactly one of two
collections (the symmetric difference), the expected output order is the order
produced by Python's `set` symmetric-difference operation (`set(a) ^ set(b)`),
which is NOT necessarily sorted. Match that exact order rather than sorting.

Reply with ONLY the complete, self-contained solution in a single ```python
code block. Do not include any explanation outside the code block.
