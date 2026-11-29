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
- CRITICAL: Match the EXACT format and ORDERING of the expected output.
  If the function returns a pair/tuple of elements selected from a single input
  sequence, return them in the order they appear in the input (first occurrence
  first) — do NOT sort, reverse, or otherwise reorder them (e.g. for a max-product
  pair, return (first_seen, second_seen) of the two chosen elements).
  EXCEPTION: if the task asks for the elements that are present in one collection
  but not the other (dissimilar / differing / symmetric-difference between two
  tuples or lists), return them as a tuple in the order produced by Python's set
  symmetric difference, i.e. `tuple(set(a) ^ set(b))` — do NOT use input order for
  this case. The example shows the exact expected order; preserve that same
  convention for all inputs.
- Do not call the function or print anything at module level.

Reply with exactly TWO python code blocks, in this order:

1. The complete definition of `{{ENTRY_POINT}}` (no test code inside).
2. A block of 3-6 additional edge-case assert tests for `{{ENTRY_POINT}}` that
   check tricky inputs (empty/single/duplicate/negative/boundary cases as
   relevant), and that verify the EXACT output value AND ordering. These
   assertions will be executed to verify your solution, so make sure they are
   correct and match the intended behavior.

Do not include any explanation outside the two code blocks.
