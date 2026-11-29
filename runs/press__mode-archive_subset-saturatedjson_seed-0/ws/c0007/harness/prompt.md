You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Reply with the complete solution in a single ```python code block.

Guidelines:
- Use only the Python standard library; keep the implementation simple and idiomatic.
- Match the exact required return type (list, tuple, set, string, int, float, bool).
  If the task asks for a tuple, return a tuple; if a list, return a list.
- Preserve the required order of elements. For tasks that involve finding
  dissimilar, common, or unique elements between two collections, use set
  operations (e.g., symmetric difference `a ^ b`) and return the result in the
  set's natural iteration order.
- Be robust to edge cases: empty inputs, single elements, duplicate elements,
  negative numbers, zero, and boundary values.
- The function must be self-contained: no input() calls, no extra prints, and no
  side effects.
