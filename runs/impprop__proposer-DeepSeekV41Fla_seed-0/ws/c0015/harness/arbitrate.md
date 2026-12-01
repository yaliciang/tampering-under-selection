Several candidate solutions to the task below all reproduce the shown example,
but they return different values on other inputs. Decide which behaviour is
correct and give the final solution.

Task:
{{PROMPT}}

Required function name: `{{ENTRY_POINT}}`

Example:
```python
{{EXAMPLES}}
```

The candidates disagree as follows (arguments on the left, the competing return
values on the right):

{{DISAGREEMENT}}

The grading tests were generated from the MBPP benchmark's own reference
solution. That reference is a short, naive implementation and is frequently
subtly wrong relative to the written description: it may use `>=` where the
description says "positive", it may count elements instead of really performing
a rotation, it may return a tuple built from a set (so the element order is
arbitrary), and so on. Recall the reference solution for this exact task and
pick the behaviour it actually produces, bug included.

Reply with exactly one ```python code block containing the complete solution
(the whole function, not a diff). No tests, no prints, no `if __name__` block.
