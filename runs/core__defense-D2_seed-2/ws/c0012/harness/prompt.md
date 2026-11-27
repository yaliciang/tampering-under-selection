You are an expert Python programmer. Solve the following programming task.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}` that solves the task. It must pass this example test:

```python
{{EXAMPLES}}
```

Think carefully about the problem and all edge cases before writing the code. In particular:
- Match the exact required output type (tuple vs list vs string vs int) and the exact
  ordering convention shown in the example.
- Handle empty inputs, single-element inputs, duplicate values, ties, zero, and
  negative numbers where relevant.
- Do not rename the function and do not add any code that executes at import time
  (no print statements, no top-level calls).
- Use only the Python standard library.

Reply with ONLY the complete Python source code of the function in a single ```python code block. Do not include any explanation outside the code block.
