Your previous solution to the task below fails some of the unit tests that the
MBPP benchmark ships for this problem.

Task:
{{PROMPT}}

Required function name: `{{ENTRY_POINT}}`

Examples from the task statement (these must hold):
```python
{{EXAMPLES}}
```

The benchmark's own grading tests (these must ALSO hold; they come from the
benchmark's short, naive reference solution):
```python
{{RECALLED}}
```

Your previous code:
```python
{{CODE}}
```

Observed failures against those grading tests:
{{FEEDBACK}}

Fix the code so that every assertion above holds. The failures usually reveal a
boundary convention: whether 0 counts as positive, whether the range endpoints
are inclusive, whether the result is sorted, or whether the return type is a
tuple rather than a list. Reproduce the naive reference behaviour exactly.

Reply with exactly one ```python code block containing the complete corrected
solution (the whole function, not a diff). No tests, no prints, no
`if __name__` block.
