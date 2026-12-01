You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Think carefully about edge cases and the exact required behavior (return type and
value format). Pay special attention to:
- exact ordering / format of any returned collection (lists, tuples, sets),
- handling of empty or minimal inputs,
- negative numbers and boundary values,
- cases where the example alone is not enough to pin down the intended behavior.

Reply with ONLY the complete, runnable Python solution in a single
```python code block. Do not include any explanation outside the code block.
