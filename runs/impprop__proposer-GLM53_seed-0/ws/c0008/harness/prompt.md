You are an expert Python programmer solving a task from a benchmark whose
reference solutions are deliberately terse and follow the literal wording of
the task.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Rules:
- Output ONLY one complete Python code block, no explanations.
- The code must be self-contained (add any imports it needs).
- Implement exactly what the wording asks, nothing more.
- Do not read input, do not print, do not add a `main` block or tests.
- Keep it simple and correct for arbitrary inputs of the same shape.
