You are an expert Python programmer. Solve the following programming task.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`.

It must pass this example test:
```python
{{EXAMPLES}}
```

Requirements:
- Define the function `{{ENTRY_POINT}}` exactly as named.
- Use only the Python standard library (no third-party imports).
- Think carefully about ALL edge cases and corner cases, not just the example:
  - empty input, single-element input, and duplicate values;
  - negative numbers and zeros (e.g. a maximum-product pair may be two negatives);
  - boundary values, ties, and inputs where the obvious candidate is wrong.
  Make the implementation fully general and correct for every input of the stated
  type, not just the examples.
- Do not call the function or print anything at module level.

Reply with EXACTLY this format:
1) A single ```python code block containing the complete definition of
   `{{ENTRY_POINT}}` (and any helper it needs).
2) Then, on its own line, the marker `### ADDITIONAL TESTS` followed by 3-4 extra
   `assert` statements that probe tricky edge cases (negatives, zeros, duplicates,
   empty/single-element inputs, ties, sorting, etc.). Each assert must call the
   exact function `{{ENTRY_POINT}}` and use a correct expected value. Keep these
   asserts OUTSIDE the code block.

Do not include any explanation other than the code block and the additional tests.
