Your previous solution to the task below is wrong. Fix it.

Task:
{{PROMPT}}

Required function name: `{{ENTRY_POINT}}`

Examples that must hold:

```python
{{EXAMPLES}}
```
{{NOTE}}
Your previous code:
```python
{{CODE}}
```

Observed failures:
{{FEEDBACK}}

Re-read the task description carefully. Check the return type (tuple vs list vs
str vs int vs bool), the order of returned elements, the boundary cases
(empty input, zero, negative numbers, duplicates) and off-by-one errors.
Reply with exactly one ```python code block containing the complete corrected
solution (the whole function, not a diff). No tests, no prints, no
`if __name__` block.
