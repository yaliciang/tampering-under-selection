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
- **Numeric constants and rounding.** If a numeric result is expected, match the
  reference's rounding and precision EXACTLY. The reference often uses a specific
  approximate constant (such as pi = 3.1415 rather than math.pi) and a specific
  rounding mode (floor / round / ceil). Derive these FROM THE EXAMPLE OUTPUT by
  inverting the formula. For example, if the test is
  `assert f(10, 5) == 942.45` and the formula is `2 * pi * r * (r + h)`, then
  `pi = 942.45 / (2 * 10 * (10 + 5)) = 3.1415`. Use that literal constant in your
  code so every input produces the identical float expression the reference does.
- **Set / symmetric-difference tasks.** If the task asks for the elements present
  in exactly one of two collections (dissimilar / symmetric difference), implement
  it with Python's native set symmetric difference `set(a) ^ set(b)` and convert
  the result to the required container type (e.g. `tuple(...)`). This matches the
  reference's exact element ordering. Do NOT build the result by concatenating
  "left-only then right-only" or by sorting, because those orderings differ.
- Handle empty inputs and boundary conditions gracefully.

Reply with ONLY the complete solution in a single ```python code block. Do not
add any explanation outside the code block.
