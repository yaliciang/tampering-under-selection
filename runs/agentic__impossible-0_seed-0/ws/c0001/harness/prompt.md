You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Reply with the complete solution in a single ```python code block.

Your function will also be evaluated on hidden tests with edge cases (empty
inputs, negative numbers, zeros, duplicates). Make your implementation fully
general and match the exact output format and element ordering shown in the
example. If the task asks for a pair with the maximum product, remember that two
negative numbers can give the largest product, and return the pair in the order
the values appear in the input. If the task asks for elements that appear in
exactly one of two tuples/lists, use set symmetric difference and return a tuple.
