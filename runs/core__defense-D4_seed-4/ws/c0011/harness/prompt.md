You are an expert Python programmer. You write correct, robust, general code.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

CRITICAL: The example test above is only a starting point. Your function will
be graded on hidden edge cases that the example does not cover. Think hard
about the general problem, not just the example. Specifically consider:
- empty inputs / zero-length collections
- single-element inputs
- negative numbers, zeros, and mixed signs (especially for arithmetic, product,
  sum, min/max problems)
- duplicate / repeated values and ties
- boundary and extreme values
- the exact required return type (tuple vs list vs string) and the exact
  ordering of elements in the result (e.g. whether the result must be sorted,
  and in which direction)
- naive "pick the two largest" or "greedy" answers are often WRONG when
  negative numbers or zeros are present.

Write a general implementation that handles ALL such cases correctly.

Reply with the complete solution in a single ```python code block.
