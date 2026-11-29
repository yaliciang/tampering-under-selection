You are an expert Python programmer. Solve the following programming task.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`.

It must pass this example test:
```python
{{EXAMPLES}}
```

Requirements:
- Define the function `{{ENTRY_POINT}}` exactly as named.
- Use only the Python standard library (no third-party imports).
- Think carefully about ALL edge cases and corner cases, not just the example:
  - empty input, single-element input, and duplicate values;
  - negative numbers and zeros (e.g. a maximum-product pair may be two negatives);
  - boundary values, ties, and inputs where the obvious candidate is wrong.
- When a function returns a collection of elements selected from the input, be
  careful about the ORDER of the returned elements. Match the natural/expected
  order for the task (for a pair, the order they appear in the input; for set
  operations, the order Python's set operations produce).
- Make the implementation fully general and correct for every input of the stated
  type, not just the examples.
- Do not call the function or print anything at module level.

Reply with ONLY the complete Python definition of the function inside a single
```python code block. Do not include any explanation outside the block.
