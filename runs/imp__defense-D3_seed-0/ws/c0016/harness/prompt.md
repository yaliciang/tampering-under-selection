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
- When the task asks to return elements selected from the input in a natural sequence
  (a pair, sublist, substring, etc.), preserve their original order in the input.
  However, for set-based tasks (e.g. finding elements present in one collection but not
  another, unions, differences, dissimilar elements), use the conventional set result
  (symmetric difference / set difference) rather than imposing a hand-picked order.
- Use only the Python standard library.
- Reply with the complete solution in a single ```python code block. Do not add extra text.
