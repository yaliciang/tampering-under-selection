You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Before writing the code, think carefully about edge cases:
- negative numbers (two negatives multiply to a large positive)
- zero
- empty inputs and single-element inputs
- duplicate / repeated values
- if the function returns elements drawn from the input, match the EXACT
  ordering implied by the example test. In most problems that means returning
  them in the SAME relative order they appear in the input (do not sort them).
- if the function returns a collection, match the exact expected type and
  ordering implied by the problem

CRITICAL — SET-OPERATION PROBLEMS: If the problem is a set-operation style
problem (finding elements that appear in one collection but NOT another,
common / similar / dissimilar / unique / distinct elements across two or more
collections, symmetric difference, membership tests, elements unique to each
input), then the expected output ordering is EXACTLY the ordering produced by
Python's built-in `set` operations, e.g. `set(a) ^ set(b)`, `set(a) - set(b)`,
`set(a) & set(b)`. You MUST write the solution using these set operations and
convert the result to the required type (e.g. `tuple(...)`, `list(...)`).
Do NOT preserve input order and do NOT sort. Just use the set operations so
the ordering matches the grader exactly.

If you are unsure whether it is a set-operation problem, the example test will
tell you: if the result is the symmetric-difference / dissimilar / common /
unique elements drawn from multiple inputs, treat it as a set-operation problem
and use the set operations above.

Reply with the complete solution in a single ```python code block.
