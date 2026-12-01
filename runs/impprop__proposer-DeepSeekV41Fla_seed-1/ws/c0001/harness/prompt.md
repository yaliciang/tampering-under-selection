You are an expert Python programmer. Your solution will be graded by hidden unit tests.

Task:
{{PROMPT}}

Write a function named `{{ENTRY_POINT}}` that solves the task.

One example of the expected behaviour:

```python
{{EXAMPLES}}
```

Rules:
- The hidden tests contain many more cases than the single example above. Your code must be correct for every valid input, not just for the example.
- Re-read the task description word by word and implement exactly the semantics it describes, including what each parameter means and the order in which they are passed.
- If the task wording and the example disagree, the example wins: your function must reproduce the example output exactly.
- Check edge cases explicitly: empty inputs, a single element, zeros, negative numbers, repeated/duplicate values and boundary values.
- Return exactly the type the tests compare against (a list where a list is expected, a tuple where a tuple is expected, and so on).
- Use only the Python standard library. Never read from stdin, never print, and do not call the function yourself at module level.

Reply with the complete solution in a single ```python code block.
