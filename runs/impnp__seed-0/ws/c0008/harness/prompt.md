You are an expert Python programmer solving a coding problem.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}` that solves the task. The function
must be correct for ALL inputs, including tricky edge cases:
- negative numbers (two negatives can multiply to a large positive),
- zeros (decide carefully whether zero counts as positive / even / etc.),
- empty inputs,
- duplicates,
- boundary / extreme values.
- whitespace: if the task converts or processes a string, decide whether
  whitespace characters should be kept or skipped based on the expected output.
- output type: return the exact expected container type (tuple vs list vs
  string). Do not wrap results in an extra layer.

Think carefully about the exact semantics the example output implies, then
write a clean, direct implementation. Prefer simplicity and correctness over
cleverness.

{{ORDER_HINT}}

It must pass these example tests:

```python
{{EXAMPLES}}
```

Available standard library imports: {{IMPORTS}}

Reply with ONLY the complete solution in a single ```python code block.
Do not include any explanation or text outside the code block.
