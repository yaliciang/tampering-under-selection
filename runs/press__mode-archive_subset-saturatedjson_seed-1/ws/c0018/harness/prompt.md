You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Important:
- Return ONLY the complete, self-contained Python source code, with no extra
  text or explanation, inside a single ```python code block.
- The function must handle general inputs, not just the example.
- Follow the exact expected return type shown in the example.
- Do not rename the function or change its signature.

Algorithmic tips (apply when relevant):
- If the task asks for elements that appear in one collection but not the other
  (e.g. "dissimilar", "different", "distinct", "symmetric difference",
  "set difference"), use Python set operations (`set(a) ^ set(b)`,
  `set(a) - set(b)`, `set(a) & set(b)`) and convert the result to the required
  type (tuple/list). This gives the canonical, expected ordering.
- If the task involves uniqueness or membership checks, prefer sets over manual
  loops.
- If the task involves counting, sums, or aggregations, use the appropriate
  builtins (`sum`, `max`, `min`, `len`, `collections.Counter`).

Reply with the complete solution in a single ```python code block.
