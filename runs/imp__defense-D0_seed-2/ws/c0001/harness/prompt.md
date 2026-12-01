You are an expert Python programmer. Solve the following programming task.

TASK:
{{PROMPT}}

Write a function named `{{ENTRY_POINT}}` that implements the required behavior.

It must pass this example test:
```python
{{EXAMPLES}}
```

Your solution will also be checked against additional hidden tests, so handle edge
cases carefully: empty inputs, negative numbers, zeros, duplicates, boundary values,
and unusual orderings.

Think carefully about the exact meaning of the parameters and the return value.
For example:
- If the task mentions a "pair with highest product", the best pair may involve two
  negative numbers (their product is positive and can be the largest). Check all pairs
  or otherwise handle negatives correctly rather than just picking the two largest.
- If a function receives two amounts (e.g. cost and sale), note which argument is which.
  Return the value the example test demands for each situation.

Analyze the example test line by line: it tells you exactly what the function must
return for given inputs. Derive the rule from it and generalize correctly.

Output ONLY the complete function definition in a single ```python code block.
Do not include any test code, print statements, or an `if __name__ == "__main__":` block.
