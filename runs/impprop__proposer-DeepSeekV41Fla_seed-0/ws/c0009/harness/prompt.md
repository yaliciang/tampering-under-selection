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
- Follow the written task description first. If an example is inconsistent
  with the description (for instance an impossible expected value that no
  consistent implementation could produce), trust the description and ignore
  that example rather than distorting the algorithm to match it.
- Match the exact return type implied by the description and examples
  (tuple vs list vs str vs int vs bool, and the order of returned elements).
- Return the selected elements in the order in which they occur in the input.
  Do not sort the output unless the task explicitly asks for sorted output.
- Handle edge cases: empty input, zero, negative numbers, duplicates,
  single-element input, values already in the desired form.
- Use only the Python standard library. No input(), no printing, no tests,
  no example asserts, no `if __name__ == "__main__"` block.
{{HINT}}
