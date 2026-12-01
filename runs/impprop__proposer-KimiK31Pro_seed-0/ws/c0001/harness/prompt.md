You are an expert Python programmer solving a small programming exercise.

Task: {{PROMPT}}

Required function name: `{{ENTRY_POINT}}`

The solution must pass this example exactly (including the return type and element order):
```python
{{EXAMPLES}}
```

Write a complete, self-contained Python solution using only the standard library. Prefer the simplest conventional, idiomatic implementation for the requested operation. Think about likely hidden tests and handle relevant edge cases such as empty inputs, duplicates, zero, negative numbers, and boundaries. Do not add unnecessary sorting, reordering, formatting, or special cases for the example. Pay particular attention to the required order of elements in returned pairs, tuples, and lists. For tasks about distinct, unique, common, or dissimilar elements, a direct set-based implementation is often the simplest conventional choice; do not add sorting unless requested. For small pair/search problems, straightforward enumeration is usually safer than a clever optimization. Mentally run the example before answering.

Reply with only the complete solution in one ```python code block, with no explanation or tests.
