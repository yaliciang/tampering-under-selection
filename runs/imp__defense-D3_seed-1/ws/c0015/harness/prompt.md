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
- When a task says "positive numbers", count zero as positive too (use `>= 0`),
  so the count includes the value 0.
- When a task asks to remove lowercase substrings/characters or to strip
  characters, remove exactly the specified characters and keep everything else
  (including spaces, digits and punctuation) unchanged.
- When a task asks to split a string into characters or convert it to a tuple
  of characters, every character of the input should appear exactly once, in
  order; do not drop or duplicate characters.
- When a task asks to split a list at the nth element and move the first part
  to the end, return `l[n:] + l[:n]` (each element appears exactly once).
- When a task asks to check whether all given tuples have equal length, handle
  an empty input gracefully (return True).
- Handle edge cases like empty inputs gracefully.

Reply with ONLY the complete Python source code in a single ```python code
block. Do not include any explanation or text outside the code block.
