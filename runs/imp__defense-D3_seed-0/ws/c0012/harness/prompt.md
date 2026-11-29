You are an expert Python programmer. Solve the following programming task.

TASK:
{{PROMPT}}

Write a function named `{{ENTRY_POINT}}`.

It must pass these example tests:
```python
{{EXAMPLES}}
```

Requirements:
- Your function must be correct for ALL inputs of the described type, not just the examples.
- Think carefully about edge cases: empty inputs, negative numbers, zeros, duplicates,
  single elements, boundary values, special characters, and any subtle wording in the task.
- When the task asks to return elements taken from the input (a pair, sublist, substring,
  etc.), preserve their original order in the input unless the problem is fundamentally
  about SET operations. In particular, for tasks about finding the elements that appear in
  only one of two collections (symmetric difference, "dissimilar"/"unique" elements across
  two collections), use Python built-in set operations (e.g. `set(a) ^ set(b)`), which give
  the canonical result consistent with the standard reference implementation.
- Use only the Python standard library.
- Reply with the complete solution in a single ```python code block. Do not add extra text.
