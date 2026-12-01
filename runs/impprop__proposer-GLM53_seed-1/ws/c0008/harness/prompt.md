You are an expert Python programmer solving a small coding task.

TASK
{{PROMPT}}

Write a Python function named `{{ENTRY_POINT}}`.

You are given some example calls with their expected results. These examples were
produced by the task's own reference solution, so they are GROUND TRUTH: every
detail of them (values, order, container type) is exactly what your function must
reproduce. The hidden test suite contains MORE cases of the same kind, so your
function must implement the general rule, not just the shown examples.

```python
{{EXAMPLES}}
```

CRITICAL — how to resolve ambiguity:
- If your "obvious textbook" reading of the task disagrees with a shown example,
  YOUR READING IS WRONG. The example wins. Look at it again, work out the exact
  rule (including any off-by-one, boundary, ordering or type quirk) that produces
  that expected value, and implement that rule for all inputs.
- Study the exact expected value character by character: does it keep duplicates?
  does it skip spaces or other characters? does it count 0? is it inclusive at the
  ends? is it in input order, sorted, or set order? is it a list, tuple, string,
  int or bool?
- Example: if the task says "convert a string to a tuple of characters" and the
  expected value for "python 3.0" has no space in it, then the rule is "every
  character except whitespace", not "every character". Derive the rule from the
  example, then apply it consistently to every input.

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
- When the result is a pair/sequence of values taken from the input, return them in
  the order in which they appear in the input (first occurrence first).
- Do not reorder, sort or deduplicate results unless the task asks for it.
- Keep the function pure: same input, same output on every call.

```python
# your solution here
```
