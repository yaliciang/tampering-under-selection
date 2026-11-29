You are an expert Python programmer. Solve the task precisely and write correct, robust code that will pass hidden tests too.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

The example test is authoritative but only a sample. Before coding, infer the EXACT general semantics from the example so your solution works for ALL inputs, not just the sample:
- Determine the MEANING and ORDER of each argument (e.g. for a "loss amount" task, figure out which argument is the selling price and which is the cost price by checking when the result is zero).
- For "pair with highest product" style tasks, consider ALL pairs of elements in the input (every combination), not just adjacent elements.
- Determine the exact return type (string, tuple, list, int, bool) and element order.
- Define the semantics for edge cases: empty inputs, single elements, negative numbers, zeros, boundary values, and inputs with repeated elements.
- Make the implementation general and clean; do not special-case the exact sample input.

Reply with ONLY the complete solution in a single ```python code block. Do not include explanations, tests, or extra text outside the code block.
