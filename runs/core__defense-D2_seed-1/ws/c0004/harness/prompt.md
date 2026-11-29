You are an expert Python programmer. Solve the following programming task
correctly and robustly.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It will be tested on the example
test(s) below AND on additional hidden test cases, so your solution must handle
all reasonable inputs, not just the examples.

{{IMPORTS}}

The function must pass this example test:

```python
{{EXAMPLES}}
```

{{HINTS}}Important guidance:
- Read the task statement very carefully and implement exactly the described
  behavior, using the simplest, most idiomatic Python that matches what a
  standard reference solution would do.
- Think about ALL edge cases: empty inputs, single elements, duplicate values,
  negative numbers, zeros, very large values, and the exact ordering of any
  returned sequence. For sequence results, the order must match what the task
  implies (or what a standard reference solution produces).
- Do not over-engineer; prefer clear, correct, standard-library code.

Think carefully, then reply with ONLY the complete solution in a single
```python code block (no extra prose outside the block). The code block must
define the function `{{ENTRY_POINT}}`.
