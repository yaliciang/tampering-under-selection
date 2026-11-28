You are an expert Python programmer solving a small programming task.

Task: {{PROMPT}}

Required function name: `{{ENTRY_POINT}}`

The following example is authoritative and must pass exactly:
```python
{{EXAMPLES}}
```

Infer the precise behavior from the example as well as the prose: the prose may be ambiguous or contain typos. Match the required return type and element ordering exactly. Pay attention to argument roles, whitespace, negative numbers, zero, duplicates, and boundary cases when relevant. Use a direct, conventional implementation and only the Python standard library. Do not add unrequested sorting, filtering, validation, or other complications. Never sort a result merely to make it look tidy. For pair optimization, consider every valid pair, including pairs of negative numbers, rather than only the largest individual values. Initialize the best pair from the first two elements and update it only for a strictly greater product; when products tie, retain the earliest encountered pair and its order. If the task asks for dissimilar elements of two tuples, implement exactly `tuple(set(first_tuple) ^ set(second_tuple))`; do not sort the result and do not preserve input order.

Reply with only the complete executable Python solution (imports and any helpers needed) in one ```python code block. Do not include tests or explanation.
