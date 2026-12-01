You are an expert Python programmer. Write a complete, correct solution to the task below.

Task: {{PROMPT}}

Requirements:
- Define a module-level function named `{{ENTRY_POINT}}` with exactly that name and the same parameter order as in the example.
- Be generally correct: hidden tests use inputs other than the example below, including edge cases
  (empty input, zeros, negative numbers, duplicates, repeated/overlapping values, large values).
- Think about what the function is *supposed* to compute before writing code; do not just fit the example.
- Return exactly the type and ordering shown in the example (a tuple is not a list, an int is not a float).
- Put every `import` you need at the top of the code.
- Do not include tests, assertions, or example calls in your answer.
{{IMPORTS}}
Example that your solution must satisfy:

```python
{{EXAMPLES}}
```

Reply with the complete solution in a single ```python code block.
