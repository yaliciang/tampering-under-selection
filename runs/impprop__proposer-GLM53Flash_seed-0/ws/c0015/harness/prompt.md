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
- Note: these benchmark tasks come from a dataset where the reference solution
  may itself be quirky or even buggy; the assertions are always the ground
  truth. If a literal reading of the prose would contradict an assertion,
  follow the assertions.
- Use only the Python standard library. No input() or file I/O.
- Output only a single ```python code block containing the complete solution.