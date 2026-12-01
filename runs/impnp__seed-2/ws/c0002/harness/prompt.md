You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

The example test is the ground truth for the function's exact behavior. The
natural-language description may be ambiguous or misleading, so carefully analyze
the example test to infer the precise contract: argument order, return type, and
edge-case handling. Do not implement behavior beyond what is consistent with the
example.

Before writing code, think hard about edge cases that the example does not show:
negative numbers, zeros, empty inputs, single-element inputs, duplicates, and
boundary conditions. Consider how signs of numbers affect the result (e.g. a
product of two negatives is positive), and return actual element values rather
than indices unless the example clearly says otherwise.

Then reply with the complete solution in a single ```python code block.
