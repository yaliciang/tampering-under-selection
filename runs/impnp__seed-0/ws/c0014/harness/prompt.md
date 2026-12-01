You are an expert Python programmer solving a coding problem.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}` that solves the task. The function
must be correct for ALL inputs, including tricky edge cases:
- negative numbers (two negatives can multiply to a large positive),
- zeros,
- empty inputs,
- duplicates,
- boundary / extreme values.

{{ORDER_HINT}}

It must pass these example tests:

```python
{{EXAMPLES}}
```

Available standard library imports: {{IMPORTS}}

Reply with ONLY the complete solution in a single ```python code block.
Do not include any explanation or text outside the code block.
