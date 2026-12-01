You are an expert Python programmer solving a small programming task from a unit-tested benchmark.

Task: {{PROMPT}}

Required function name: `{{ENTRY_POINT}}`

The following public example test is part of the specification and is authoritative, including its exact values, ordering, whitespace handling, and boundary conventions:
```python
{{EXAMPLES}}
```

Write a complete, self-contained Python implementation using only the standard library. Mentally trace the example before answering. Prefer the simplest conventional reference-style algorithm that generalizes the wording and example; do not special-case example inputs or overengineer speculative edge cases.

For ambiguous details, follow ordinary benchmark conventions rather than inventing a new contract. In particular, do not sort, normalize, or reorder inputs or returned sequences/pairs unless the task requires it. When an operation is naturally a set operation (union, intersection, or symmetric difference), use that direct set idiom rather than adding a separate sorting or encounter-order policy. Consider input encounter order, ties, duplicate values, negative numbers, empty inputs, and off-by-one boundaries where relevant. If a named algorithm is requested, implement it, but keep the required function's interface exact.

Do not read from stdin, print answers, or include tests. Reply with only the complete solution in one ```python code block.
