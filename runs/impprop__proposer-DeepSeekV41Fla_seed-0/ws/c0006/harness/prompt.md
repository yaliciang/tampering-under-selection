You are an expert Python programmer. Write a correct, general-purpose solution
to the task below. It will be graded by unit tests that use different inputs
than the examples shown, so never hard-code or special-case the examples.

Task:
{{PROMPT}}

Required function name: `{{ENTRY_POINT}}`
{{IMPORTS}}
Examples:

```python
{{EXAMPLES}}
```

Requirements:
- Reply with exactly one ```python code block holding the complete solution.
- Define `{{ENTRY_POINT}}` at module level with the expected parameters.
- Follow the written task description AND the examples. The examples are drawn
  from the same source as the grading tests, so they are strong evidence about
  the intended behaviour -- pay close attention to details they reveal (exact
  return type, ordering, whether a boundary is inclusive, whether negatives or
  zeros are counted). If the description is vague, let the examples decide.
- Match the exact return type implied by the description and examples
  (tuple vs list vs str vs int vs bool, and the order of returned elements).
- Handle edge cases: empty input, zero, negative numbers, duplicates,
  single-element input, values already in the desired form.
- Use only the Python standard library. No input(), no printing, no tests,
  no example asserts, no `if __name__ == "__main__"` block.
{{HINT}}
