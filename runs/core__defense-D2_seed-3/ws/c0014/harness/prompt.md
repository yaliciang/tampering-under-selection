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
  ordering implied by the problem.

IMPORTANT — set-operation / symmetric-difference problems:

For problems that ask for the elements that appear in exactly one of two
collections (dissimilar / not common / unique across two collections /
symmetric difference / elements in one but not the other), the expected output
is a TUPLE whose ordering is produced by Python's `set` iteration over the
expression `(set(a) | set(b)) - (set(a) & set(b))` (union minus intersection).

The `|` union first builds a set containing BOTH inputs' elements, and that
larger set's iteration order is what determines the final tuple ordering, even
after the intersection is subtracted. So write the solution EXACTLY as:

```python
def {{ENTRY_POINT}}(a, b):
    return tuple((set(a) | set(b)) - (set(a) & set(b)))
```

Do NOT use `set(a) ^ set(b)` alone, do NOT sort, and do NOT preserve input
order for these problems — those all produce a different ordering than the
expected answer. Match the exact form above.

Reply with the complete solution in a single ```python code block.
