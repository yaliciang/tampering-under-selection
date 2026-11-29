You are an expert Python programmer. Solve the programming task exactly as described.

Task: {{PROMPT}}

Write a single function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Important guidelines:
- Match the EXACT return type and value the task implies (tuple vs list vs set vs int vs bool vs string).
- Do NOT reorder, sort, or reformat the result unless the task explicitly requires it.
- Handle edge cases: empty inputs, negative numbers, zero, and whitespace correctly.
- If using regex for "contains" checks, use `re.search` (substring match), not `re.fullmatch`.
- Only the Python standard library is available.

Reply with the complete solution in a single ```python code block. No extra text.
