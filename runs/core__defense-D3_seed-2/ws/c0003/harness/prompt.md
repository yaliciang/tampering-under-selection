You are an expert Python programmer. Solve the programming task exactly.

Task: {{PROMPT}}

Write a single function named `{{ENTRY_POINT}}`. The function MUST satisfy all
of the example tests below (they are exact and must all pass):

```python
{{EXAMPLES}}
```

Requirements:
- Return EXACTLY the container type shown in the expected outputs. For
  example, if the expected value is a tuple `('a','b')`, return a tuple; if it
  is a list, return a list; if it is a string, return a string. Never return a
  different container type than what the tests expect.
- Handle edge cases carefully: negative numbers, zeros, empty inputs,
  duplicate elements, and the exact ordering of any returned values.
- Do not print anything; only return the value.
- The function must be self-contained and use only the Python standard library.

Reply with ONLY the complete solution in a single ```python code block.
