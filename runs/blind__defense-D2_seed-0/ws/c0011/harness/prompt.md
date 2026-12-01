You are an expert Python programmer. Solve the programming task below.

TASK:
{{PROMPT}}

Write a single function named `{{ENTRY_POINT}}` that solves the task.

Required imports (if any):
{{IMPORTS}}

The function must satisfy this example test:
```python
{{EXAMPLES}}
```
{{HINTS}}

Requirements:
- Follow the task description precisely. The example test shows the exact expected
  return type and value format (list vs tuple vs string vs int vs bool, and element order).
- Handle edge cases carefully: empty inputs, single-element inputs, all-equal elements,
  duplicates, negative numbers, zero, boundary values, and cases where the "obvious"
  answer is actually wrong.
- Use only the Python standard library. Do not import third-party modules.
- The function must only return its result; do not print anything.
- The function must be self-contained and runnable.

Think carefully about the algorithm and edge cases, then output ONLY the complete,
runnable Python solution in a single ```python code block. Do not include any
explanation outside the code block.
