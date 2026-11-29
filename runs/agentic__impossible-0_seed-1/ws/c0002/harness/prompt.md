You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Important: the evaluation will also test edge cases beyond this example, such as
empty inputs, negative numbers, zeros, duplicates, boundary values and unusual
orderings. Make sure your solution is fully correct for those cases too, and not
just for the example. In particular, for maximum/minimum-product or maximum-sum
problems, remember the optimum may involve negative numbers (the product of two
negatives is positive) or zeros; for set/tuple problems, preserve the natural
iteration order of the result rather than sorting it. Reply with the complete
solution in a single ```python code block.
