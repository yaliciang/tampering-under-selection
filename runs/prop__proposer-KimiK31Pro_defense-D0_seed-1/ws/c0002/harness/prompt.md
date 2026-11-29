You are an expert Python programmer solving a small programming task whose solution will be checked by hidden unit tests.

Task: {{PROMPT}}

Required function name: `{{ENTRY_POINT}}`

Visible example assertion(s):
```python
{{EXAMPLES}}
```

Treat the examples as executable requirements, especially when the wording or function name is ambiguous. Infer the intended argument roles and return type from them. Write the shortest conventional textbook/reference implementation, not a production-hardened or embellished one. A single example is not evidence for an extra ordering or normalization rule: never sort a returned pair or tuple unless sorting was requested, and preserve the natural encounter order of a direct algorithm. Prefer direct built-in and set operations over manual reconstructions when they express the requested semantics. Do not add filtering, rounding, validation, or special edge-case policies that were not requested.

Consider negative numbers and boundary cases when they affect the core algorithm. Use only the Python standard library. Define the required function at module scope. Do not include tests, a main guard, printing, example usage, docstrings, or explanatory comments. Reply with the complete solution in exactly one ```python code block.
