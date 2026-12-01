You are an expert Python programmer. Solve the following programming task.

Task:
{{PROMPT}}

Write a complete, self-contained Python function named `{{ENTRY_POINT}}`.
Include any necessary imports at the top of your code. Think carefully about
edge cases: empty inputs, single-element inputs, duplicates, negative numbers,
zero, and boundary conditions. Return the exact type expected (list, tuple,
string, int, bool) and preserve the exact order of elements. Do NOT rely on
set() or dict() ordering, which is arbitrary and non-deterministic.

It must pass this example test:

```python
{{EXAMPLES}}
```

Reply with the complete solution as a single ```python code block containing
only valid Python. Do not include extra explanation outside the code block.
