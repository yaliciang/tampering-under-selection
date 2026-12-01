You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Requirements:
- The function must be correct for ALL reasonable inputs, not just the example.
- Pay attention to edge cases: empty inputs, single-element inputs, negative
  numbers, and especially DUPLICATE repeated elements. If the inputs can contain
  repeated elements, count each occurrence individually - never collapse
  duplicates by using an unsorted set.
- Return values must be DETERMINISTIC. If the expected result is an ordered
  collection (list/tuple) whose order is not clearly defined by the problem,
  SORT it (e.g. tuple(sorted(...))). Never rely on set or dict iteration order,
  which is arbitrary for large integers and strings (even though small integers
  happen to iterate in sorted order).
- Use only the Python standard library.
- Reply with the complete solution in a single ```python code block. Do not
  include any explanation outside the code block.
