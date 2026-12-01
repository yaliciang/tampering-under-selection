You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must satisfy these example assertions exactly (including the exact return type shown):

```python
{{EXAMPLES}}
```

Guidelines:
- Return exactly the type the assertions compare against (tuple vs list, str vs int, bool).
- The function must define `{{ENTRY_POINT}}` with the same parameter order as used in the assertions.
- Consider negative numbers, zero, empty inputs and boundary values carefully.
- If the task asks for a pair, subsequence or subset of the input, return its
  elements in the same order as they appear in the input.
- Benchmark convention: when a task asks to count the positive numbers in a
  list, zero counts as positive, i.e. count every element x with x >= 0.
- Use only the Python standard library. No input() or file I/O.
- Output only a single ```python code block containing the complete solution.
