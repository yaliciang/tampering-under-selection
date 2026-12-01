Below is a task, the examples that must keep passing, and a candidate solution
that already passes all of them.

Task:
{{PROMPT}}

Required function name: `{{ENTRY_POINT}}`

Examples that must keep passing:

```python
{{EXAMPLES}}
```

Candidate solution:
```python
{{CODE}}
```

The grading tests use different inputs than the examples, so the solution must
be correct in general, not only on the examples. Review it for latent bugs on
inputs the examples do not cover. Check specifically:
- empty input, single-element input, and inputs of length 0 or 1
- negative numbers and zeros (for example, the maximum product of a pair may
  come from two negative numbers, and a maximum sum may come from negatives)
- duplicates, ties, and already-sorted or reverse-sorted input
- inclusive vs exclusive boundaries and off-by-one errors
- whether the written description implies a different rule than the code
  implements (for example, a benchmark reference solution that counts values
  >= 0 where the description says "positive", or "nth element" meaning the
  element at index n)

Rules:
- Only change behaviour you are confident is wrong. Do not rewrite for style.
- Do not "tidy" the solution: do not sort a result that is currently returned
  in set or insertion order, do not change the return type (tuple vs list vs
  str vs int vs bool), and do not reorder returned elements. Those details are
  pinned by the grading tests.
- The revised code must still pass every example above.

If you find a real bug, reply with exactly one ```python code block containing
the complete corrected solution. Otherwise reply with exactly one ```python code
block containing the original code, unchanged.

No tests, no prints, no `if __name__` block.
