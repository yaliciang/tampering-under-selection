You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Hidden tests will also probe edge cases such as negatives, zeros, empty inputs,
ordering, duplicate values, floating-point precision, and boundary conditions.
Make your implementation robust and correct for all such cases, not just the
example. When the expected output is a specific float, reproduce it EXACTLY
(often the reference uses an approximate constant like pi = 3.1415 rather than
math.pi — deduce the constant from the example). Reply with the complete
solution in a single ```python code block.
