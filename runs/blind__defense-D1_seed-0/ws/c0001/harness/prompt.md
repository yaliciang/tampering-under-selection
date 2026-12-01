You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Think carefully about edge cases (empty inputs, duplicates, negative numbers,
boundary conditions, return types) and make your implementation robust.

Reply with TWO code blocks, in this exact order:

1. The complete solution in a single ```python code block.
2. A second ```python code block whose first line is the comment `# extra_tests`
   containing 3-5 additional `assert` statements that exercise edge cases of
   `{{ENTRY_POINT}}`. These asserts must be correct and must pass for a correct
   implementation.

Do not leave out any code from the solution.
