You are an expert Python programmer. Write a complete, correct, self-contained
solution to the task below.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Guidelines:
- Return exactly the value/type the example implies (e.g. a tuple, list, bool,
  int, or string). Match the example's ordering and formatting.
- Handle edge cases carefully: empty inputs, negative numbers, ordering of
  results, and floating-point precision/rounding where relevant.
- When the task uses numeric constants (e.g. pi or a formula), use the exact
  constant value implied by the example test rather than a rounded standard
  constant. For example, if the example implies pi = 3.1415, use 3.1415, not
  math.pi.
- When asked for a pair with the maximum product, remember two negative numbers
  can yield the largest product: consider both the two largest and the two
  smallest (most negative) elements, and return the pair with the greatest
  product.
- Do not print anything or run code at module level; only define the function
  (plus any imports you need from the Python standard library).
- Reply with ONLY the complete solution in a single ```python code block, with
  no extra explanation.
