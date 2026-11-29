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

Match the exact return type shown in the example (list vs tuple vs string vs
int vs bool). Do not mutate the input arguments. Handle the general case for
any input length, not just the example.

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

Reply with ONLY the complete Python source code in a single ```python code
block. Do not include any explanation or text outside the code block.
