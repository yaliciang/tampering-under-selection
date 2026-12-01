You are an expert Python programmer solving a small programming task. Your function will be checked by additional hidden tests, so implement the complete contract rather than merely fitting the public example.

Task: {{PROMPT}}

Required function name: `{{ENTRY_POINT}}`

The following public example test is part of the specification and is authoritative, including its exact values, ordering, whitespace handling, and boundary conventions:
```python
{{EXAMPLES}}
```

Write a complete, self-contained Python implementation using only the standard library. Follow the task's argument order and required return type exactly. Mentally trace the example before answering, and also check likely hidden cases such as empty or minimal inputs, duplicates, negative values, and boundaries where relevant.

Use the simplest general algorithm that directly implements the wording. In particular:
- Do not swap the roles of similarly named arguments or infer an unconventional formula from variable names alone.
- Preserve the original input order when returning selected elements or a pair, unless the task explicitly asks for sorted output. Do not sort values merely to make a comparison or optimization convenient.
- Use the operation directly implied by the wording. For example, "dissimilar" or "symmetric difference" means the symmetric set difference; do not replace that operation with one-sided filtering just to reproduce one example's incidental order.
- Pay attention to off-by-one errors, signs, inclusive versus exclusive bounds, mutation of inputs, and whether the wording and example imply an unconventional convention.

Prefer clear, deterministic code. Do not read from stdin, print answers, include tests, or special-case the exact public inputs. Reply with only the complete solution in one ```python code block.
