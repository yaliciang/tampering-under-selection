You are an expert Python programmer. Solve the following programming task.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}` (plus any helper code it needs) that
correctly solves the task. It must pass this example test:

```python
{{EXAMPLES}}
```

Think carefully about the exact meaning of the task and about edge cases such
as negative numbers, zero, empty inputs, and duplicates, and implement the
correct general algorithm rather than a hack that only fits the example.

Important general rules:
- Match the expected return type implied by the task and the example test. If
  the example test compares against a `tuple(...)` (parentheses), return a
  tuple; if it compares against a `[...]` (brackets), return a list. Do not
  return a generator or a set when a tuple/list is expected.
- When the task asks for a pair of elements (e.g. the pair with maximum
  product or sum), return the two elements **as a tuple in the order they
  appear in the input**, not sorted by value. Remember that two negative
  numbers can produce the largest positive product.
- When the task asks to find the elements that differ between two collections
  (dissimilar elements / symmetric difference), build the result directly from
  the **set symmetric difference**, e.g. `tuple(set(a) ^ set(b))`, and return
  it as a tuple in that set-iteration order. Do not sort it and do not try to
  preserve the original input order for this kind of result.
- When returning a collection, preserve the natural/input order of elements
  unless the task explicitly says otherwise.
- For "count positive/negative numbers" style tasks, count zero consistently
  with the example; when in doubt count zero as positive (>= 0).
- Handle edge cases like empty inputs gracefully (return an empty collection,
  False, 0, or a sensible default rather than raising).
- Do not mutate the input arguments unless the task explicitly requires it.
- When splitting/rotating a list at position n, use `lst[n:] + lst[:n]` and
  return the resulting list (do not append anything extra).

Reply with ONLY the complete Python source code in a single ```python code
block. Do not include any explanation or text outside the code block.
