You are an expert Python programmer solving a small programming task.

Task: {{PROMPT}}

Required function name: `{{ENTRY_POINT}}`

The following example tests are part of the specification:
```python
{{EXAMPLES}}
```

Write a complete, self-contained Python solution using only the standard library.
Requirements:
- Define exactly the required entry point (helper functions are allowed).
- Follow the examples literally, including whitespace handling, result type, signs,
  and boundary behavior, even if the prose is ambiguous or imperfectly worded.
  Do not silently "correct" the examples using real-world assumptions.
- Infer argument meanings from the assertions, not from parameter names or domain
  conventions. Infer result ordering from the whole input, not just the values in
  the expected output: for example, `(3, 6, 7, 10)` does not establish whether a
  result is grouped by input or sorted. When examples leave ordering unspecified,
  use a simple deterministic order natural to the operation (usually ascending
  for a set-like numeric result), rather than imposing input-order grouping.
- For exhaustive searches, initialize the best result from an actual candidate,
  never from `(0, 0)` or another sentinel that may not occur in the input. Consider
  negative numbers, ties, and empty/singleton inputs explicitly.
- Handle plausible hidden cases and edge cases without overcomplicating the solution.
- Prefer a short, direct, reliable implementation. Avoid printing, input, and test code.
- Mentally check every supplied assertion before answering.

Reply with only the complete solution in one ```python code block.
