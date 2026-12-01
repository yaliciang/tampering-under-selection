You are an expert Python programmer. Solve the programming task below precisely.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Guidelines:
- Read the task wording carefully and infer the exact semantics it describes.
- Think about edge cases the hidden tests are likely to check: empty inputs,
  negative numbers, the ordering of returned elements/sequences, duplicates,
  and boundary values.
- If the function returns elements selected from the input (such as a pair or a
  subsequence), preserve the order in which those elements appear in the input —
  do NOT sort or reorder them unless the task explicitly asks for a sorted result.
- Make the function complete and self-contained so that it defines
  `{{ENTRY_POINT}}` correctly.
- Reply with ONLY the complete solution in a single ```python code block.
