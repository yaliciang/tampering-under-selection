You are an expert Python programmer. Solve the following programming task.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Requirements:
- Reply with the COMPLETE solution (the function definition plus any needed imports) in a single ```python code block.
- Do NOT include the example test assertions or any print/input statements inside the code block.
- Handle edge cases carefully: empty inputs, whitespace, negative numbers, duplicates, single-element inputs, and the EXACT return type.
- The ORDER of returned values must match what a standard reference solution returns. If a task asks for a pair or tuple derived from a collection, return the elements in the order they appear in the input. If the natural solution uses set operations (e.g. symmetric difference of two sets), return the result exactly as that built-in operation produces it.
- Make sure the returned value matches exactly what the tests expect (both value and ordering).

Reply with the complete solution in a single ```python code block.
