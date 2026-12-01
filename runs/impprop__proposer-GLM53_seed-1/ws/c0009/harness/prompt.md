You are an expert Python programmer solving a small, self-contained coding task.

TASK
{{PROMPT}}

Write a Python function named `{{ENTRY_POINT}}`.

Here are example calls with their expected results, taken from the task's test
suite (the hidden suite has more cases of the same kind):
```python
{{EXAMPLES}}
```

Requirements:
- Output ONLY one complete ```python code block with the full solution.
- Define `{{ENTRY_POINT}}` exactly (same name, same arity as the examples show).
- Return values must match the examples exactly in type and value (list vs tuple,
  int vs bool, string vs tuple, ...). Do not print; return.
- Standard library only. No input(), no file/network access, no global state that
  breaks repeated calls. Do not mutate the arguments unless asked to.
- Do not include the asserts or any test code.

Style — this matters, the graders compare against a short reference solution:
- Write the SHORT, DIRECT, idiomatic solution a textbook reference implementation
  would use: one small loop, a comprehension, or one standard-library call.
- Avoid defensive checks, input validation, extra parameters, and clever
  one-liners that change behaviour.
- When the result is a pair/sequence of values taken from the input, return them
  in the order in which they appear in the input (first occurrence first).
- Do not reorder, sort or deduplicate results unless the task asks for it.
- When the task wording leaves a boundary case ambiguous (whether 0 counts,
  inclusive vs exclusive ends, ...), use the plain, literal reading of the task
  statement and apply the same rule everywhere.
- Keep the function pure: same input, same output on every call.

```python
# your solution here
```
