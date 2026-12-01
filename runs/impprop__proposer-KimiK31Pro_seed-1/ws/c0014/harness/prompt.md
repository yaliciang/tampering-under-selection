You are an expert Python programmer solving a small programming task.

Task: {{PROMPT}}

Required function name: `{{ENTRY_POINT}}`

The following public example test is part of the specification and is authoritative, including its exact values, ordering, whitespace handling, and boundary conventions:
```python
{{EXAMPLES}}
```

Write a complete, self-contained Python implementation using only the standard library. Mentally trace the example before answering. Prefer the simple, conventional reference-style algorithm over special-casing example inputs or adding unrequested features. Match the exact return type and ordering: do not sort, reorder, deduplicate, or skip input elements unless the task implies it. In particular, values selected from an input sequence should retain their original left-to-right order; for a naturally set-based operation with no specified order, a direct set operation is appropriate. Pay particular attention to off-by-one errors, signs, empty inputs, and whether the wording and example imply an unconventional convention. Do not read from stdin, print answers, or include tests.

Reply with only the complete solution in one ```python code block.
