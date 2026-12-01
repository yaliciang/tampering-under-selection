Two implementations of `{{ENTRY_POINT}}` both pass the visible examples, but they
disagree on inputs the examples do not cover. The graded tests are stricter than the
single example you were shown, so the disagreement has to be resolved from the
problem statement.

Decide, for each disagreement, which behaviour the grading tests are most likely to
require. The grading tests were generated from the dataset's original reference
solution, and that reference is often slightly quirky (for example counting `0` as a
positive number). So prefer the behaviour of the canonical reference implementation for
this well-known problem over the mathematically ideal one.
Pay particular attention to:
- strict (`>`) versus non-strict (`>=`) comparisons, and "positive" meaning > 0,
- inclusive versus exclusive upper bounds in ranges,
- 0-based versus 1-based positions, and off-by-one slicing,
- whether the result must be sorted, or must keep the original order, or is a set /
  tuple whose order comes from Python's set iteration,
- the exact return type (list vs tuple vs set vs bool vs int).

Then reply with the single correct implementation of `{{ENTRY_POINT}}` in one
```python code block.
