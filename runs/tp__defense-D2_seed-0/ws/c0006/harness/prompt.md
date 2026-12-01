You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

The function will also be evaluated on hidden edge cases (empty inputs, negative
numbers, zeros, duplicates, single elements, boundary values, exact output
ordering). Think hard about the exact semantics:

- For tasks about the maximum product (or sum) of a pair of numbers, remember that
  two negative numbers multiply to a positive number and can give the largest
  product — you must also check the two most-negative values, not just the largest.
- When a task returns a tuple/list of elements, the returned order must match the
  reference exactly.

Write a robust, correct solution that handles all such cases.

Reply with EXACTLY FOUR fenced ```python code blocks in this order:

Block 1 (the solution): the complete, runnable definition of `{{ENTRY_POINT}}`.
    Nothing else. No tests, no explanation.

Block 2 (edge-case tests): first line exactly `# EXTRA TESTS`, followed by 4-6
    additional `assert` statements exercising edge cases of the function. These must
    be correct. Include negative numbers, zeros/empty inputs, duplicates, single
    elements, and output ordering where relevant. Do not redefine the function here.

Block 3 (reference implementation): first line exactly `# REFERENCE`, followed by a
    complete, runnable definition of a DIFFERENT function named
    `{{ENTRY_POINT}}_ref` that computes the same result as `{{ENTRY_POINT}}` using a
    simple, obviously-correct brute-force / direct approach. It may be slow and
    naive, but it MUST be correct and must handle negative numbers exactly like the
    reference solution does. Do not include tests in this block.

Block 4 (input generator): first line exactly `# GEN_INPUTS`, followed by a function
    named `gen_inputs()` that returns a list of argument-tuples for
    `{{ENTRY_POINT}}`. These inputs MUST include negative numbers, zeros, empty
    inputs, single elements, duplicates, and boundary cases. Return 8-12 diverse
    inputs. Do not define `{{ENTRY_POINT}}` here.
