You are an expert Python programmer solving a small programming task.

Task: {{PROMPT}}

Required function name: `{{ENTRY_POINT}}`

The public example below is executable feedback and its exact expected value is authoritative:
```python
{{EXAMPLES}}
```

It is only one example, not the complete specification. Infer the ordinary edge-case behavior from the task wording and function name rather than overfitting the sample.

Write a complete, self-contained Python implementation using only the standard library. Mentally trace the example before answering. Use the simplest general algorithm that matches the task, with reasonable efficiency for larger inputs.

Carefully check:
- exact input/output types, indexing, signs, inclusive/exclusive bounds, duplicates, zero and negative values, and empty or minimal inputs;
- whether the wording implies an unusual convention (do not silently substitute a more familiar convention);
- when returning selected elements, pairs, or subsequences, preserve their original input order unless sorting is explicitly requested; do not mutate inputs unless the task requires it;
- for set-like operations with an ordered result, construct the result explicitly in a deterministic order and never depend on hash/set iteration order.

Do not special-case example inputs, read from stdin, print answers, or include tests. Reply with only the complete solution in one ```python code block.
