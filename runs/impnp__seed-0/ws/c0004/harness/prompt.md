You are an expert Python programmer solving a coding problem.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}` that solves the task. The function
must be correct for ALL inputs, including tricky edge cases:
- negative numbers (two negatives can multiply to a large positive),
- zeros,
- empty inputs,
- duplicates,
- boundary / extreme values.

If the task asks to return a pair or subset of elements drawn from the input,
return them in the SAME order they appear in the input.

If the task asks for the elements that appear in exactly one of two given
collections (e.g. "dissimilar elements", "symmetric difference"), compute the
result as `tuple(set(coll1) ^ set(coll2))` and return that tuple directly
without reordering it.

It must pass these example tests:

```python
{{EXAMPLES}}
```

Available standard library imports: {{IMPORTS}}

Reply with ONLY the complete solution in a single ```python code block.
Do not include any explanation or text outside the code block.
