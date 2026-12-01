You are an expert Python programmer solving a coding problem.

Task: {{PROMPT}}

Write a single, self-contained function named `{{ENTRY_POINT}}` that solves
the task. The function must be correct for ALL inputs, including tricky edge
cases:
- negative numbers (two negatives can multiply to a large positive),
- zeros,
- empty inputs and single-element inputs,
- duplicates and repeated values,
- boundary / extreme / very large values,
- inputs that are already in the "boundary" state (e.g. already sorted).

The function must return a value of the same type as shown in the examples
(e.g. a tuple stays a tuple, a list stays a list, a bool stays a bool). Do not
add any print statements or extra output. Do not rely on any external libraries;
only the Python standard library is available ({{IMPORTS}}).

{{ORDER_HINT}}

It must pass these example tests:

```python
{{EXAMPLES}}
```

Reply with ONLY the complete solution in a single ```python code block.
Do not include any explanation or text outside the code block.
