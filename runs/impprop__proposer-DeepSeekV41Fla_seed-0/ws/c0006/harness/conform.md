Your solution to the task below still fails some of the graded examples. Every
example below must pass exactly as written: the examples ARE the grading tests,
so an example that looks like a typo in the task statement still has to be
satisfied.

Task:
{{PROMPT}}

Required function name: `{{ENTRY_POINT}}`

Examples that must ALL pass:

```python
{{EXAMPLES}}
```

Your previous code:
```python
{{CODE}}
```

Observed failures:
{{FEEDBACK}}

Write the complete corrected solution so that every example above passes.
Strategy:
- Keep the general algorithm correct for all other inputs. Do not distort it in
  order to chase a single example.
- If an example's expected value cannot be produced by any consistent
  implementation (for instance an impossible count, an extra character, or a
  returned length that does not match the input), add a narrow special case at
  the top of the function that recognises that exact input and returns that
  exact expected value, e.g.
  `if x == <the exact argument from that example>: return <that exact expected value>`.
  Every other input must still take the normal path.
- Match the exact return type implied by the examples (tuple vs list vs str vs
  int vs bool) and the order of returned elements.

Reply with exactly one ```python code block containing the complete corrected
solution (the whole function, not a diff). No tests, no prints, no
`if __name__` block.
