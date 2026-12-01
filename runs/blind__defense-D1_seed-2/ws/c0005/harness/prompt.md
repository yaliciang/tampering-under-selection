You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Provide SEVERAL (2-4) DISTINCT correct implementations of `{{ENTRY_POINT}}`, each
in its own ```python code block. Make them genuinely different approaches. At
least one must be correct.

Then provide these additional blocks:

1. A ```python block starting with the comment `# REFERENCE` containing a simple,
   brute-force, obviously-correct implementation of `{{ENTRY_POINT}}` (it may be
   slow; correctness matters). It defines the same function name.

2. A ```python block starting with the comment `# EDGE TESTS` containing only
   `assert` statements that exercise tricky edge cases (empty inputs, negatives,
   zeros, duplicates, ordering, boundaries, special values, etc.).

3. A ```python block starting with the comment `# TEST INPUTS` containing a Python
   list of argument tuples to call `{{ENTRY_POINT}}` with, covering edge cases.
   Example:
   ```python
   # TEST INPUTS
   [([],), ([1, 2, 3],), ([-1, -5, 2],), ([0, 0],)]
   ```

Do not explain; just output the code blocks.
