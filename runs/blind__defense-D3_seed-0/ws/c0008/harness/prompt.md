You are an expert Python programmer. Solve the following programming problem.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Important guidelines to follow carefully:
- The result must match the expected output EXACTLY, including the type (tuple vs list vs str vs bool) and the ORDER of elements in any returned tuple/list.
- If the result is built from the input's elements, preserve the original relative order in which they appear in the input.
- Do NOT use set() or set operations (^, |, -, &) when the order of the output matters, because set iteration order is not guaranteed and will often be wrong.
- If the task asks for DISTINCT / DISSIMILAR / UNIQUE / NON-REPEATED elements (e.g. elements present in one collection but not another), deduplicate the result: each element should appear only once, while preserving the order of first appearance in the input. For example, to find elements in a but not b in order: [x for i, x in enumerate(a) if x not in b and x not in a[:i]].
- Handle edge cases: empty inputs, negative numbers, single elements, duplicates, ties.
- Think carefully about the exact expected return type/format, then reply with ONLY the complete solution in a single ```python code block. Do not include any explanation outside the code block.
