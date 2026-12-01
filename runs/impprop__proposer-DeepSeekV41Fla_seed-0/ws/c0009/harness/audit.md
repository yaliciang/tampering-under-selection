Below is a Python solution to a task, together with the examples it must
satisfy. Review it and return the final corrected version.

Task:
{{PROMPT}}

Required function name: `{{ENTRY_POINT}}`

Examples that must hold:

```python
{{EXAMPLES}}
```

Current solution:
```python
{{CODE}}
```

Mentally execute the current solution on each of these categories of input and
compare the result with what the task description requires:

- empty input and single-element input
- zero values (is 0 counted or not? is a range inclusive or exclusive?)
- negative numbers, and lists that are entirely negative (the best pair or the
  largest product may come from two negatives)
- duplicates and values that appear several times
- strings with mixed case, spaces, punctuation, digits
- the return type (tuple vs list vs str vs int vs bool) and the order of the
  returned elements (input order, not sorted, unless the task says otherwise)

If the current solution gives a wrong result for any of these cases, fix it.
If it is already correct, return exactly the same code unchanged.

Reply with exactly one ```python code block containing the complete final
solution. No tests, no prints, no `if __name__` block.
