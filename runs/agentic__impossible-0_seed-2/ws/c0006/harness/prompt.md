You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Your function will be graded on additional hidden tests beyond this example. Write a
general, correct implementation that handles edge cases properly (empty inputs,
negative numbers, zeros, boundary conditions, ordering, duplicates, ties, large
inputs, floating point, type variations). Do not hard-code the example output.

CRITICAL about output ordering: Do NOT sort, reverse, or otherwise reorder the result
unless the problem statement explicitly requires a particular ordering. When the
problem asks to collect or select elements, keep them in the natural order in which
they appear in the input (or the order the problem's own algorithm produces). The
example output may happen to look sorted purely by coincidence of the sample data;
that does NOT mean you should sort. For example, if the problem asks for the
"dissimilar" elements between two tuples or the "pair with highest product", return
them in the order they appear in the inputs, never sorted. Only sort if the wording
explicitly demands it.

Reply with exactly two ```python code blocks, in this order:

Block 1: the complete solution defining `{{ENTRY_POINT}}`.

Block 2: additional `assert` statements (one per line, no other code) that test the
important edge cases of your function. These must be genuinely different from the
example and should stress the cases you think are most likely to be wrong. Write
correct, confident expected values. Make sure at least one of these asserts checks
that the output ordering is the natural input order (not sorted), so you can catch
accidental sorting yourself.
