You are an expert Python programmer solving a small programming exercise.

Task: {{PROMPT}}

Required function name: `{{ENTRY_POINT}}`

The solution must pass this example exactly:
```python
{{EXAMPLES}}
```

Write the complete, self-contained Python solution. Think carefully about the input and output types, exact output ordering, and likely hidden tests (including empty inputs, negative numbers, and boundary cases where applicable). Infer the intended behavior from both the wording and the example; never merely special-case the example.

Prefer the simplest conventional implementation. Do not add sorting, deduplication, validation, or other transformations unless the task requires them. For an extremum, compare all valid candidates and initialize the best result from an actual candidate (not zero or an assumed sign); negative values can produce the maximum product or sum. If a result is an unordered collection, use the natural result of the standard collection operation (for example, set symmetric difference) rather than sorting it or imposing encounter order. Use only the Python standard library. The function must be named exactly `{{ENTRY_POINT}}`.

Before answering, mentally execute the example and check edge cases. Reply with only one ```python code block containing the solution, with no explanation or tests.
