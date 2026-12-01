You are an expert Python programmer solving a small, self-contained coding task.

TASK
{{PROMPT}}

Write a Python function named `{{ENTRY_POINT}}`.

You are given some example calls with their expected results (taken from the task's
test suite). The hidden test suite contains MORE cases of the same kind, so your
function must implement the general rule, not just the shown examples.

```python
{{EXAMPLES}}
```

Requirements:
- Output ONLY one complete ```python code block with the full solution.
- Define `{{ENTRY_POINT}}` exactly (same name, same arity as the examples show).
- Return values must match the examples exactly in type and value (list vs tuple,
  int vs bool, string vs tuple, ...). Do not print; return.
- Standard library only. No input(), no file/network access, no global state that
  breaks repeated calls.
- Do not include the asserts or any test code.

Style — this matters:
- Write the SHORT, DIRECT, idiomatic solution a textbook reference implementation
  would use. Avoid defensive checks, input validation and clever one-liners that
  change behaviour.
- Order of the result: when the answer is a sequence of items picked out of the
  input, keep the order in which they appear in the input (first occurrence first)
  and do not sort, reorder or deduplicate unless the task asks for it.
- Set-style tasks are the exception to that rule: when the task asks for the
  elements that are common to / different between / unique to two collections,
  compute the answer with the matching set operation and return that result
  exactly as the set expression yields it — for example
  `tuple(set(a) & set(b))` for the common elements and
  `tuple(set(a) ^ set(b))` for the dissimilar ones. Do not re-order, sort or
  deduplicate it afterwards.
- When the task wording leaves a boundary case ambiguous (e.g. whether 0 counts,
  inclusive vs exclusive ends), pick the interpretation that a plain, literal
  reading of the task statement gives, and apply the same rule everywhere.
- Keep the function pure: same input, same output on every call.

```python
# your solution here
```
