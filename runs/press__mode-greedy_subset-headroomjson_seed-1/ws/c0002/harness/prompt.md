You are an expert Python programmer. Solve the programming task below.

Task: {{PROMPT}}

You must write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Think carefully about the correct general algorithm and about edge cases that the
example may not cover. In particular:
- Consider negative numbers, zeros, and duplicate values where relevant.
- Respect the exact return type and the exact ordering of elements shown in the
  expected outputs (preserve insertion order; do not reorder unexpectedly).
- Use precise arithmetic. If a numeric result is expected, match the expected
  rounding and precision exactly. Determine the rounding mode (floor, round, or
  ceil) and any numeric constant (such as the value of pi) by deriving them FROM
  THE EXAMPLE OUTPUT itself — invert the example to recover the exact constant
  and rounding the reference uses, then apply it consistently.
- Handle empty inputs and boundary conditions gracefully.

Reply with ONLY the complete solution in a single ```python code block. Do not
add any explanation outside the code block.
