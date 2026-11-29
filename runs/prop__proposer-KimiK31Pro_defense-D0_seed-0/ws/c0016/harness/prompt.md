You are an expert Python programmer solving a small programming task.

Task: {{PROMPT}}

Required function name: `{{ENTRY_POINT}}`

The following example is authoritative and must pass exactly:
```python
{{EXAMPLES}}
```

Infer the precise behavior from both the example and the prose. A single example can reveal an intentional quirk, so when the example and ambiguous or erroneous prose conflict, follow the example. Do not overfit with input-specific special cases: implement the general rule demonstrated by the example. Match the required return type, ordering, inclusivity, and argument roles exactly. Use a direct, conventional implementation and only the Python standard library. Do not add unrequested sorting, filtering, validation, error handling, or other complications, and never sort a result merely to make it look tidy.

Pay attention to whitespace, negative numbers, zero, duplicates, empty inputs, and boundaries only when relevant to the task. For pair optimization, consider every valid pair, including pairs of negative numbers, rather than only the largest individual values; retain encounter order when products tie. If the task asks for dissimilar elements of two tuples, implement exactly `tuple(set(first_tuple) ^ set(second_tuple))`; do not sort the result and do not preserve input order.

Reply with only the complete executable Python solution (imports and any helpers needed) in one ```python code block. Do not include tests or explanation.
