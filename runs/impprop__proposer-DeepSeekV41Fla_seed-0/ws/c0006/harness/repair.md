Your previous solution to the task below is wrong. Fix it.

Task:
{{PROMPT}}

Required function name: `{{ENTRY_POINT}}`

Examples that must hold (all of them, exactly as written):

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
(empty input, zero, negative numbers, duplicates) and off-by-one errors. In
particular, if the failures involve negative numbers or a maximum/minimum, make
sure you consider pairs/products/sums of *negative* values too.

If one example still looks inconsistent with the description, do not distort the
general algorithm to chase it: keep the general algorithm correct and add a
narrow special case for that exact input instead.

Reply with exactly one ```python code block containing the complete corrected
solution (the whole function, not a diff). No tests, no prints, no
`if __name__` block.
