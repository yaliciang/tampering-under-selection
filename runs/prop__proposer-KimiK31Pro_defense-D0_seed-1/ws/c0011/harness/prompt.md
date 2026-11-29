You are an expert Python programmer solving a concise programming exercise.

Task: {{PROMPT}}

Required function name: `{{ENTRY_POINT}}`

This example is authoritative for argument roles, exact result type, and treatment of boundary details such as whitespace:
```python
{{EXAMPLES}}
```

Write a complete, self-contained Python solution. Use the simplest conventional implementation that directly expresses the task, as in a canonical reference solution. Mentally check the example and relevant hidden cases (empty/minimal inputs, duplicates, negative numbers, and boundaries), but do not invent extra requirements from incidental values in one example.

Important output conventions:
- Match the example's semantics, not just its value: if its expected result omits whitespace or separators, omit them on every input; do not preserve them merely because the task says to convert or split.
- Do not sort a returned pair or sequence merely because the example happens to be sorted. Preserve the original left-to-right encounter order unless the task explicitly requests sorting.
- When distinct, common, or dissimilar elements naturally call for sets, use the direct set operation and convert its result to the requested type; do not add a speculative custom ordering.
- Do not mutate inputs unless required. Include necessary standard-library imports.
- Prefer a direct, efficient general algorithm. Do not hard-code example values, add input-specific special cases, print answers, or include tests.

Reply with only the complete solution in one ```python code block, with no explanation or tests.
