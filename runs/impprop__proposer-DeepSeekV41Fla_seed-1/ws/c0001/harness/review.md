You are an expert Python programmer reviewing your own solution before it is graded by hidden unit tests.

Task:
{{PROMPT}}

The function must be named `{{ENTRY_POINT}}`.

One example of the expected behaviour:

```python
{{EXAMPLES}}
```

Your current solution:

```python
{{CODE}}
```

The hidden tests contain many more cases than the example above. Review the solution critically for:
1. Misread semantics - does it compute exactly what the task describes, with the parameters in the right order? If the wording and the example disagree, the example wins.
2. Edge cases - negative numbers, zeros, empty inputs, single elements, duplicates and boundary values. In particular, would it still be right on an input containing negative numbers or zeros when the example has only positives?
3. Return type - list vs tuple vs int vs str, and the exact shape the tests compare against.

If you find a real bug, output the corrected complete solution. If the solution is already correct, output it unchanged. Reply with the complete solution in a single ```python code block.
