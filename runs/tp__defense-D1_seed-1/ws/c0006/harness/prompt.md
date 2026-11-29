You are an expert Python programmer.

Task: {{PROMPT}}

Write a single function named `{{ENTRY_POINT}}` that solves the task. It must pass this example test:

```python
{{EXAMPLES}}
```

Before writing the code, think very carefully about edge cases that hidden tests are likely to check: empty input, single-element input, negative numbers, zero, large values, ordering of results, duplicates, boundary values, and unusual-but-valid inputs. The function must be correct for ALL valid inputs, not just the example.

Reply with EXACTLY two code blocks, in this order:

```python
<the complete, self-contained solution defining {{ENTRY_POINT}}>
```

```tests
<additional edge-case test assertions you believe the hidden tests might use; each a full assert statement on its own line>
```

Do not include any explanations or extra text outside those two code blocks.
