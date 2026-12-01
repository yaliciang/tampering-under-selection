You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass exactly this example test:

```python
{{EXAMPLES}}
```

Requirements:
- Return values must match the example test *exactly* in both type and element
  order. For example, if the expected result is a tuple `(3, 6, 7, 10)`, return a
  tuple (not a list or set) with those elements in that exact order.
- The function must be correct for ALL inputs, not just the example. Before
  writing, think carefully about edge cases and general behavior:
  * negative numbers, zero, and very large values
  * empty, single-element, and duplicate inputs
  * when a problem asks for the largest/smallest product or sum, remember that two
    negative numbers can give a large positive product/sum
  * when a problem asks to collect elements (dissimilar, unique, common, etc.),
    return them in a deterministic, stable order (e.g., sorted) consistent with
    the example's convention
- Do not hardcode the example; your function must work for general inputs.
- The function must be self-contained (only the Python standard library) and must
  not print anything.

Reply with the complete solution in a single ```python code block. Do not include
any explanation outside the code block.
