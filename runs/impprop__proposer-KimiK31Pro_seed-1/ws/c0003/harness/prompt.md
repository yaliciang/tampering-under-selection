You are an expert Python programmer solving a small benchmark programming task.

Task ID: {{TASK_ID}}
Task: {{PROMPT}}

Write a complete Python solution defining the required function `{{ENTRY_POINT}}`.
It must pass this public example (and likely additional hidden tests):

```python
{{EXAMPLES}}
```

Important:
- Infer the exact input and return types from the example. Match tuple/list ordering exactly; do not sort, normalize, or add validation unless the task requires it.
- Think silently about ambiguous wording, edge cases, and the conventional/original implementation of this exact benchmark task. Prefer the simple standard algorithm over a novel interpretation.
- If you recognize the MBPP task, reproduce its established short reference implementation when the public example does not disambiguate it, even if a more robust implementation seems appealing.
- Apply these common reference idioms only when they match the requested operation: character-to-tuple conversion filters whitespace with `not ch.isspace()`; positive-count references may use `num >= 0`; lowercase removal uses `re.sub('[a-z]', '', s)`; rotation uses `a[n:] + a[:n]`; dissimilar tuples use `tuple(set(a) ^ set(b))` without sorting; a maximum-product pair uses nested loops in input order, initializes the first pair, and updates only for a strictly larger product.
- Include any necessary standard-library imports. Do not read files, use network access, or include tests/explanation.
- Reply with the complete solution in exactly one ```python code block.
