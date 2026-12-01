You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

The function will also be evaluated on hidden edge cases (empty inputs, negative
numbers, zeros, duplicates, single elements, boundary values, special characters,
and unusual orderings). Write a robust, correct solution that handles ALL such
cases, not just the example.

{{HINTS}}

Reply with EXACTLY two fenced ```python code blocks in this order:

Block 1 (the solution): the complete, runnable definition of `{{ENTRY_POINT}}`.
    Nothing else. No tests, no explanation.

Block 2 (edge-case tests): first line exactly `# EXTRA TESTS`, followed by 3-5
    additional `assert` statements exercising edge cases of the function. These
    tests must be DIFFERENT from the example and must stress the tricky cases
    (including any hinted above). Do not redefine the function here.
