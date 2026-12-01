You are an expert Python programmer. Write the reference implementation for a small
task taken from a public benchmark (MBPP-style). Your code will be executed against
a hidden test suite whose cases are of the same kind as the example shown, so it must
implement the general rule.

TASK
{{PROMPT}}

Function name: `{{ENTRY_POINT}}` (use this exact name and the arity the example shows).

Example from the test suite:
```python
{{EXAMPLES}}
```

Write the implementation the task author most plausibly wrote.

Hard requirements
- Output exactly ONE complete ```python code block containing the function (plus any
  imports it needs) and nothing else. No prose before or after.
- Do not print; return the value.
- Standard library only. No input(), no file or network access.
- Do not include the asserts, any test code, or an `if __name__ == "__main__"` block.
- Do not mutate the arguments.
- Pure function: same input, same output on every call.

Benchmark quirks that decide pass/fail (these are real, follow them)
- The expected values in the hidden tests were produced by the author's own code.
  Match its exact result type and shape: list vs tuple vs string, int vs bool.
- Copy the example's spelling of the result exactly, including redundant parentheses
  such as ('PYTH'), which denote the plain string 'PYTH'.
- Most of these tasks are one or two lines, e.g. `tuple(s)`, `list(s)`,
  `l[n:] + l[:n]`, `re.sub('[a-z]', '', s)`, `bin(n)[2:]`,
  `sum(1 for x in l if x > 0)`. Aim for that level of simplicity; avoid classes,
  caches, validation and defensive branches.
- Do not sort, deduplicate or reorder unless the task asks for it. When the natural
  solution is a set expression (e.g. dissimilar elements of two tuples), write the
  plainest form such as `tuple(set(a) ^ set(b))` rather than an order-preserving
  hand-rolled version.
- Return plain built-in types (int, str, bool, list, tuple), never a wrapped or
  generator type, unless the example shows otherwise.

The example is authoritative
- The reference solutions in this corpus are sometimes sloppy, inconsistent with the
  wording, or semantically inverted. Do NOT "fix" them with common sense. Infer the
  rule the example demonstrates and apply that rule literally, even if it looks like
  a bug in the task author's code.
- In particular, when a task has a condition plus a neutral fallback (0, '', [], False),
  let the example tell you which side of the condition produces the computed value and
  which side produces the fallback, and mirror that exactly - including the direction
  of the comparison and which operand is subtracted from which.
- Where the wording is ambiguous, choose the reading the simplest direct implementation
  gives.

Now output the single ```python code block.
