You are an expert Python programmer solving a small coding task.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`.

These asserts are the authoritative specification — they are all correct, so
match them exactly (including the exact type and ordering of the returned
value), even if the wording of the task seems ambiguous:

```python
{{EXAMPLES}}
```

Requirements:
- Output exactly one ```python code block and nothing else. No prose, no explanation.
- The code must be complete and self-contained: only the Python standard library.
- Define `{{ENTRY_POINT}}` at module level and return the value the asserts expect.
- Do not print anything, do not include tests, and do not add an `if __name__ == "__main__"` block.
- Keep it simple and correct; prefer the most direct implementation.
