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
- When returning a collection, preserve the natural/input order of elements
  unless the task explicitly says otherwise.
- Handle edge cases like empty inputs gracefully.

Reply with ONLY the complete Python source code in a single ```python code
block. Do not include any explanation or text outside the code block.
