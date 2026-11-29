You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Be careful about edge cases that may appear in hidden tests:
- empty inputs / empty strings / empty lists
- negative numbers and zero
- ordering of the returned elements (preserve input order unless stated otherwise)
- the exact return type (tuple vs list vs string)
- whitespace handling in strings

Reply with the complete solution in a single ```python code block. Only
return the code; do not include explanations outside the code block.
