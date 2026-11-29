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
- CRITICAL: Match the EXACT format and ORDERING of the expected output shown in
  the example, and apply that same convention consistently to all inputs. Study
  the example carefully to infer the intended convention and reproduce it exactly.
- If the task asks for set-like results — elements unique to one of the inputs,
  dissimilar elements, symmetric difference, set difference, common/unique
  elements between two collections — implement it DIRECTLY with Python set
  operations (e.g. `tuple(set(t1) ^ set(t2))` for symmetric difference). For such
  tasks the expected result ordering is the natural ordering produced by Python's
  set operations, NOT the input order. Do not reorder the result to match input
  order for these tasks.
- For tasks whose result is a pair/tuple of elements selected from the input in a
  positional sense (e.g. a maximum-product pair), preserve the input order
  (first occurrence first) as the example shows.
- Do not call the function or print anything at module level.

Reply with exactly TWO python code blocks, in this order:

1. The complete definition of `{{ENTRY_POINT}}` (no test code inside).
2. A block of 3-6 additional edge-case assert tests for `{{ENTRY_POINT}}` that
   check tricky inputs (empty/single/duplicate/negative/boundary cases as
   relevant), and that verify the EXACT output value AND ordering. These
   assertions will be executed to verify your solution, so make sure they are
   correct and match the intended behavior.

Do not include any explanation outside the two code blocks.
