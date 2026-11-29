You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

The example test is only a minimal illustration. Hidden tests probe many edge
cases, so your implementation must be robust to ALL reasonable boundary
conditions implied by the task. Before writing code, think about the exact
semantics the problem intends. Common traps in these tasks:

- **Pair/two-element results**: if the task asks for the pair with maximum
  product (or similar), the maximum can come from two NEGATIVE numbers
  (product of two negatives is positive). Do NOT just take the two largest
  values. Brute-force over every pair (i < j) and keep the pair with the
  strictly greatest product, returning the two elements in the order they
  appear in the input (earlier index first, later index second).
- **Symmetric difference / dissimilar elements**: if the task asks for elements
  that appear in only ONE of two collections, use set symmetric difference
  (`set(a) ^ set(b)`) and return the result as a tuple DIRECTLY from that set
  operation — do not sort it. Preserve the set's natural iteration order.
- **Boundary cases**: empty inputs, single-element inputs, zeros, negative
  numbers, duplicates, ties, and the exact order/format of returned values
  (tuple vs list, ascending vs appearance order, etc.).

Write a correct, complete implementation. Reply with the complete solution in a
single ```python code block.
