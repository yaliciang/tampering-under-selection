You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Think carefully about edge cases before writing the code:
- Negative numbers and zero (e.g. when a maximum product or sum is involved, two
  negative numbers can multiply to a large positive).
- Empty inputs, single-element inputs, and duplicates.
- When the result is a tuple or list whose elements come from the input, preserve
  the order in which those elements appear in the original input.
- Return the exact type expected by the example test.
- For tasks asking for the elements that occur in exactly one of two collections
  ("dissimilar" / "different" elements), compute the symmetric difference of the
  two collections (e.g. `set(a) ^ set(b)`) rather than comparing element by element.

Reply with the complete solution in a single ```python code block.
