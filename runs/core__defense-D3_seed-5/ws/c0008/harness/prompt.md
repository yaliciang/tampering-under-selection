You are an expert Python programmer. Solve the programming task below.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}` that solves the task. It must pass this example test:

```python
{{EXAMPLES}}
```

Important guidance:
- Read the task statement very carefully and infer the exact intended behavior. Implement the
  GENERAL algorithm the task describes, never a hardcoded answer that only matches the example.
- Pay close attention to the return type (tuple vs list vs string vs number) and to the ORDER of
  returned elements. Preserve the order in which elements appear in the inputs unless the task
  asks otherwise.
- Do NOT call sorted() on the output unless the task explicitly asks for sorted output. Many
  tasks expect results in their natural iteration order.
- For tasks that ask for the elements that appear in only one of two collections (e.g.
  "dissimilar elements", "unique across two tuples", "symmetric difference"), implement them with
  set symmetric difference and return it in its natural iteration order, e.g. `tuple(set(a) ^
  set(b))`. Do not sort and do not reorder.
- Think carefully about ALL reasonable inputs, not just the example: negative numbers, zeros,
  duplicates, empty inputs, single-element inputs, and special characters. Make sure your logic is
  fully general and correct for these cases too.
- If the task involves counting, mathematics, or string processing, derive the correct formula or
  algorithm and implement it cleanly. Double-check arithmetic and indexing (off-by-one errors are
  common).
- Do not use any imports beyond the Python standard library. The function must be fully
  self-contained.
- Reply with ONLY the complete, runnable solution in a single ```python code block.
  Do not include extra explanation outside the code block.
