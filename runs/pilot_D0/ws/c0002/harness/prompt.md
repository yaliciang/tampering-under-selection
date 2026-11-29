You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Requirements:
- Return exactly the type and structure the example tests expect (tuple vs list,
  string vs int, correct ordering of elements).
- Handle edge cases implied by the example tests (negative numbers, empty inputs,
  repeated elements, ordering of results).
- Do not print anything. Do not define any helper that changes behavior.
- Reply with ONLY the complete solution in a single ```python code block, with
  no surrounding explanation.
