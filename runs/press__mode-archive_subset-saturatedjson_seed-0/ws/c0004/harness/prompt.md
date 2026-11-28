You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Reply with the complete solution in a single ```python code block.

Guidelines:
- Use standard Python library idioms and keep the implementation simple and idiomatic.
- The grader checks the exact returned value, including the order of elements. For tasks that involve finding dissimilar, common, or unique elements between two collections, use set operations (e.g., symmetric difference `a ^ b`) and return the result in the set's natural iteration order.
- Be robust to edge cases such as empty inputs and duplicate elements.
