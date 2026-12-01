You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must satisfy these example assertions exactly (including the exact return type shown):

```python
{{EXAMPLES}}
```

Guidelines:
- The hidden tests use OTHER inputs than the examples. Implement the task
  description in its general, conventional form; do NOT special-case the
  example inputs or tune the logic just to reproduce the sample outputs.
- Resolve ambiguity the way standard reference solutions do, e.g.:
  * "count positive numbers" -> values > 0 (zero is not positive).
  * "dissimilar elements of two tuples" -> symmetric difference, returned as a
    tuple in the order the elements appear in the inputs.
  * "rotating a binary string n times, odd values" -> count rotations whose
    integer value is odd (first/last char '1'), for all n rotations.
  * "remove lowercase" -> remove every lowercase character, keep the rest.
  * "split a list at the nth element" -> l[n:] + l[:n].
  * "loss amount" -> return 0 when there is no loss.
- Return exactly the type the assertions compare against (tuple vs list, str vs int, bool).
- The function must define `{{ENTRY_POINT}}` with the same parameter order as used in the assertions.
- Consider negative numbers, zero, empty inputs and boundary values carefully.
- If the task asks for a pair, subsequence or subset of the input, return its
  elements in the same order as they appear in the input.
- Use only the Python standard library. No input() or file I/O.
- Output only a single ```python code block containing the complete solution.
