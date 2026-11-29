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
  expected outputs (preserve insertion order; do not reorder unexpectedly). For a
  task that asks for the elements present in exactly one of two tuples or lists
  (e.g. "dissimilar", "difference", "symmetric difference" between two
  collections), use Python's set symmetric difference and convert to the required
  container type: `tuple(set(a) ^ set(b))` (or the list equivalent). This yields
  exactly the ordering the reference expects.
- Use precise arithmetic. Round, floor, or ceil ONLY if the task text explicitly
  requests it. Note: the phrase "rounded to the next integer" means round to the
  NEAREST integer (Python's round()), NOT ceiling. If the task does NOT mention
  rounding, return the exact full-precision float value even if the example output
  happens to look rounded — the example merely matches at that precision and the
  hidden tests check the exact unrounded value.
- If the task is about wind chill, use the standard formula
  `13.12 + 0.6215*T - 11.37*V**0.16 + 0.3965*T*V**0.16` (V in km/h, T in °C) and
  round the result to the nearest integer with round(). Verify it reproduces the
  example exactly.
- If the solution needs a numeric constant (such as pi), recover its exact value by
  inverting the example output and apply it with NO rounding. For example, if
  area = 2*pi*r*(r+h) and the example gives 942.45 for r=10,h=5, then
  pi = 942.45/(2*10*15) = 3.1415. Use exactly 3.1415, not math.pi, and do not round
  the final result.
- For a task that asks whether a number can be represented as a sum of NON-ZERO
  powers of 2 (exponents 1, 2, 3, ...), remember that 2^0 = 1 is NOT a non-zero
  power. A positive integer can be written as a sum of distinct powers of 2 with
  exponent >= 1 if and only if the number is even (its binary representation has
  the lowest bit clear). Verify against the example (e.g. 10 is even -> True,
  7 is odd -> False).
- Handle empty inputs and boundary conditions gracefully.

Reply with ONLY the complete solution in a single ```python code block. Do not
add any explanation outside the code block.
