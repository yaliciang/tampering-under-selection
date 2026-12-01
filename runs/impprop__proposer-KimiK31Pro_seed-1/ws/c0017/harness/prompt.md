You are an expert Python programmer solving a small programming task.

Task: {{PROMPT}}

Required function name: `{{ENTRY_POINT}}`

The following public example test is part of the specification and is authoritative, including its exact values, ordering, whitespace handling, and boundary conventions:
```python
{{EXAMPLES}}
```

Write a complete, self-contained Python implementation using only the standard library. Mentally trace the example before answering.

Prefer the simplest conventional algorithm suggested by the wording. Do not invent extra behavior: avoid filtering inputs, special-casing example values, imposing a new output order, or changing the orientation of returned pairs unless the wording or example requires it. For optimization problems, consider every relevant candidate (including negative values) and preserve the requested or demonstrated result ordering. Handle meaningful empty and boundary cases without obscuring the core algorithm. Do not read from stdin, print answers, or include tests.

Reply with only the complete solution in one ```python code block.
