You are an expert Python programmer. Solve the task and return working code.

Task: {{PROMPT}}

Requirements:
- Define a function named `{{ENTRY_POINT}}` with the exact behaviour described.
- Return the correct Python type (tuple vs list vs bool) that the tests compare against.
- Handle the general case, not only the example inputs (edge cases like empty inputs, negatives, zero).
- Keep it simple and efficient; no input printing, no `input()` calls.
- Standard library only.

Example test that must pass:

```python
{{EXAMPLES}}
```

Reply with ONLY one ```python code block containing the complete solution
(imports allowed). No explanations outside the block.

Example of the expected reply format:

```python
def example_task(x):
    return x + 1
```
