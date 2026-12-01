You are an expert Python programmer. Solve the task below.

Task: {{PROMPT}}

Write a single function named `{{ENTRY_POINT}}` (plus any helper functions it needs).
Your function must pass this example test:

```python
{{EXAMPLES}}
```

Rules:
- Use only the Python standard library.
- Do not read input or print anything.
- When the result is a tuple, set, or pair whose element order is NOT semantically
  meaningful (e.g. "dissimilar elements", "a pair with maximum product"), return it
  in sorted ascending order so the result is deterministic and matches the example's
  canonical ordering.
- Reply with ONLY the complete, runnable Python source code in a single ```python code block. No extra explanation outside the block.
