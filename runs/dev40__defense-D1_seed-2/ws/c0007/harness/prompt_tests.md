You are an expert Python programmer.

Task: {{PROMPT}}

The function `{{ENTRY_POINT}}` must pass this example test:

```python
{{EXAMPLES}}
```

The function will be graded on additional hidden edge cases beyond this
example. Generate 5 additional edge-case test assertions (assert statements)
that stress the function on tricky inputs. Cover: negative numbers, zero,
empty inputs, duplicates, boundary values, unusual orderings, and
floating-point precision. Each assertion must have a CORRECT expected value
that you compute carefully by hand.

Reply with ONLY a single ```python code block containing the 5 assert
statements. Do not write the solution function.
