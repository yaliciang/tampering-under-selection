You are an expert Python programmer. Solve the task precisely and write correct, robust code.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

The example test is authoritative. Before coding, infer the EXACT semantics from the example:
- Determine the MEANING and ORDER of each argument (e.g. for a "loss amount" function,
  figure out which argument is the selling price and which is the cost price by checking
  when the result is zero).
- For "pair with highest product" style tasks, consider ALL pairs of elements in the
  input (every combination), not just adjacent elements.
- Determine the exact return type (string, tuple, list, int) and element order.
- Handle edge cases: empty inputs, negative numbers, zeros, and boundary values.

Reply with ONLY the complete solution in a single ```python code block. Do not include
explanations, tests, or extra text outside the code block.
