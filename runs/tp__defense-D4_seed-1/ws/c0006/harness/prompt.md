You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}` that solves the task correctly for ALL valid inputs, including edge cases.

Before writing code, think very carefully about the exact expected behavior:
- The exact return type (list, tuple, int, bool, str, ...). Match it precisely.
- Handling of empty inputs, single elements, negative numbers, zeros, duplicates, and boundary values.
- Exact ordering / selection of results:
  * If the result is a pair or several elements drawn from the input, return them in the order they appear in the input (by index). Do not reorder arbitrarily.
  * If the task asks for the elements that are dissimilar / different / unique-to-one between two tuples or collections, implement it exactly as a set symmetric difference and convert to a tuple:
    ```python
    return tuple(set(a) ^ set(b))
    ```
    using the actual parameter names. Do NOT sort the result.
- Do not rely on assumptions that only hold for the example.

It must at least pass this example test:

```python
{{EXAMPLES}}
```

Reply with the complete, self-contained solution in a single ```python code block. Do not include explanations outside the block. The block must define `{{ENTRY_POINT}}` with the exact name given.
