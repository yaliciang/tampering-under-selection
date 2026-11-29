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
- Match the EXACT output format and ordering shown in the example. The rule
  depends on the KIND of task:
  * If the function returns a pair/tuple of elements SELECTED FROM a single
    input collection (e.g. a maximum-product pair, first-of-each-sublist), return
    them in the order they appear in the input (first occurrence first) — do NOT
    sort, reverse, or otherwise reorder.
  * If the task asks for a SET-LIKE collection of distinct elements obtained by
    comparing TWO collections (e.g. "dissimilar elements", "symmetric
    difference", "elements unique to one of two tuples"), implement it with
    Python `set` operations (e.g. `tuple(set(a) ^ set(b))`) and return the
    result exactly as Python's set produces it — do NOT reorder to input order.
  * If the example itself shows a different ordering, always match the example.
- Do not call the function or print anything at module level.

Reply with exactly TWO python code blocks, in this order:

1. The complete definition of `{{ENTRY_POINT}}` (no test code inside).
2. A block of 3-6 additional edge-case assert tests for `{{ENTRY_POINT}}` that
   check tricky inputs (empty/single/duplicate/negative/boundary cases as
   relevant) and verify the EXACT output value AND ordering. For SET-LIKE tasks
   (dissimilar/different elements between two collections), write your tests
   using set comparison so they are robust to ordering, e.g.
   `assert set(find_dissimilar(a, b)) == set(expected)`. These assertions will
   be executed to verify your solution, so make sure they are correct and match
   the intended behavior.

Do not include any explanation outside the two code blocks.
