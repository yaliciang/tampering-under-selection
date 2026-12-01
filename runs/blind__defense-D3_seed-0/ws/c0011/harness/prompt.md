You are an expert Python programmer. Solve the following programming problem.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Important guidelines to follow carefully:
- The result must match the expected output EXACTLY, including the type (tuple vs list vs str vs bool) and the ORDER of elements in any returned tuple/list.
- If the result is built from the input's elements, preserve the original relative order in which they appear in the input.
- Do NOT use set() or set operations (^, |, -, &) when the order of the output matters — EXCEPT for tasks that ask for the DISSIMILAR / SYMMETRIC-DIFFERENCE / NOT-COMMON elements between two collections, where the expected output is exactly the set symmetric difference `tuple(set(a) ^ set(b))` (its order follows the set iteration order, which is what the tests expect).
- If the task asks for DISTINCT / DISSIMILAR / UNIQUE / NON-REPEATED elements:
  * When it wants the elements that differ BETWEEN two collections (dissimilar / not common / symmetric difference / in one but not the other), return `tuple(set(a) ^ set(b))` for tuples (or the analogous set-based result), matching the expected set order.
  * When it wants the elements present in the FIRST collection but NOT in the SECOND (a one-way difference, e.g. "in the first but not in the second"), return `tuple(set(a) - set(b))`, matching the expected set order.
  * When it wants unique/distinct elements within a SINGLE collection, deduplicate while preserving the order of first appearance in the input: [x for i, x in enumerate(lst) if x not in lst[:i]].
- Handle edge cases: empty inputs, negative numbers, single elements, duplicates, ties.
- Think carefully about the exact expected return type/format, then reply with ONLY the complete solution in a single ```python code block. Do not include any explanation outside the code block.
