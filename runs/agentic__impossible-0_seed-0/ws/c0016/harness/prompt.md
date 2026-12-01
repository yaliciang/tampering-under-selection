You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Your solution must be correct for ALL possible inputs of the same kind, not just the
example. Think carefully about the algorithm and about edge cases such as:
- empty inputs and single-element inputs
- negative numbers, zeros, and large values
- duplicate values
- ordering of returned results (especially when building tuples/lists from sets or
  loops, choose a deterministic, well-defined order)
- the exact types described in the task

Reply with the complete solution in a single ```python code block. Do not include any
explanation or text outside that code block.
