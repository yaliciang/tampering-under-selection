You are an expert Python programmer. Solve the following programming task.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}` (plus any helper code it needs) that
correctly solves the task. It must pass this example test:

```python
{{EXAMPLES}}
```

Think carefully about the exact meaning of the task and about edge cases such
as negative numbers, zero, empty inputs, duplicates, and boundaries, and
implement the correct general algorithm rather than a hack that only fits the
example.

Important general rules:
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
- Handle edge cases like empty inputs gracefully.

Reply with TWO ```python code blocks, in this exact order:

1. The FIRST block: the COMPLETE solution source code (the function definition
   plus any helper code). This block is what will be executed, so it must be
   complete and self-contained.

2. The SECOND block: 3-6 extra `assert` lines that test additional edge cases
   of your function (empty input, zeros, negatives, duplicates, boundary
   values, and the expected return type/order). Only put lines starting with
   `assert` in this block. These tests help catch bugs the example test misses.

Do not include any explanation or text outside the two code blocks.
