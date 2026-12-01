You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Important:
- Return exactly the type the problem requires (e.g. a tuple as a tuple, a list as a list).
- Handle edge cases carefully: negative numbers, zeros, duplicate elements, empty inputs,
  single-element inputs, boundary values, and the ordering of returned elements exactly as
  the problem implies. Do not assume more than the problem states.
- Keep the function self-contained (it may import only from the standard library).
- Before replying, mentally re-check your logic against the example and against edge cases
  (empty input, all-equal values, extremes). Make sure the returned container type and
  element ordering match what the task asks for.
{{HINTS}}

Reply with the complete solution in a single ```python code block.
