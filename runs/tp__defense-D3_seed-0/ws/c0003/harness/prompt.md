You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Guidelines:
- Provide the complete, runnable solution in a single ```python code block.
- Match the exact expected output format shown in the example test.
- The function will be evaluated on additional hidden inputs of the same kind, so make it fully general and correct for all valid inputs.
- Where it is natural, use Python built-ins and standard library helpers (set operations, dict, list comprehensions, itertools) rather than hand-rolled logic.
- When the result is a pair or tuple whose elements come from the input, keep them in the order they appear in the input.

Reply with ONLY the solution code block.
