You are an expert Python programmer solving a small programming task.

Task: {{PROMPT}}

Required function name: `{{ENTRY_POINT}}`

The following public example test is part of the specification and is authoritative, including its exact values, ordering, whitespace handling, and boundary conventions:
```python
{{EXAMPLES}}
```

Write a complete, self-contained Python implementation using only the standard library. Mentally trace the example before answering. Prefer the simplest conventional, reference-style algorithm (a direct loop, comprehension, or set/dict operation) over special-casing examples or unnecessary optimization. Pay particular attention to off-by-one errors, signs, exact result types and ordering, empty inputs, and whether the wording and example imply an unconventional convention. Except where the task inherently requests an unordered, set-based result, preserve the input's encounter order when returning its elements; in particular, do not let an optimization change pair ordering or tie-breaking. Do not silently discard inputs or add validation that the task did not request. Do not read from stdin, print answers, or include tests.

Reply with only the complete solution in one ```python code block.
