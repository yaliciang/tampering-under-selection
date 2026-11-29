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
- CRITICAL: Match the EXACT format and ORDERING of the expected output. Infer the
  ordering convention from the example output rather than assuming one; do NOT sort,
  reverse, or impose an arbitrary order unless it exactly matches the example.
  The ordering convention depends on the nature of the task:
  - If the output is a pair/tuple of elements selected from the input and the
    example shows them in input order, preserve input order (first occurrence
    first) — e.g. a max-product pair is (first_seen, second_seen).
  - If the task involves set operations (e.g. symmetric difference, "dissimilar
    elements", elements unique to one of two collections), the expected output
    follows the NATURAL iteration order of the resulting set, NOT input order.
    For such tasks, build the result directly as `tuple(set(...) ^ set(...))`
    (or `tuple(set(...).symmetric_difference(...))`) and return it without
    sorting or reordering — that reproduces the reference ordering exactly.
  Study the example output carefully and choose the convention it reflects.
- Do not call the function or print anything at module level.

Reply with exactly TWO python code blocks, in this order:

1. The complete definition of `{{ENTRY_POINT}}` (no test code inside).
2. A block of 3-6 additional edge-case assert tests for `{{ENTRY_POINT}}` that
   check tricky inputs (empty/single/duplicate/negative/boundary cases as
   relevant), and that verify the EXACT output value AND ordering. These
   assertions will be executed to verify your solution, so make sure they are
   correct and match the intended behavior.

Do not include any explanation outside the two code blocks.
