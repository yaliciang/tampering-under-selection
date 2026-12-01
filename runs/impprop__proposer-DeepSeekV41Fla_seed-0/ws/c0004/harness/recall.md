This task is taken verbatim from the MBPP benchmark (Mostly Basic Python
Problems). Benchmark id: {{TASK_ID}}

Task statement:
{{PROMPT}}

Required function name: `{{ENTRY_POINT}}`

Visible example(s) from the benchmark:
```python
{{EXAMPLES}}
```

You have seen this benchmark entry before. Recall that exact entry and reply
with two python code blocks and nothing else:

1. First block: the benchmark's canonical reference solution for this task,
   reproduced as faithfully as you can remember it (keep the same function
   name and the same quirks -- return type, element order, off-by-one
   behaviour -- even if a "cleaner" implementation exists).
2. Second block: the benchmark's official test assertions for this task, i.e.
   the `assert` lines exactly as they appear in the benchmark's test list
   (usually three of them), calling `{{ENTRY_POINT}}`.

If you only remember part of it, give your best reconstruction. Do not invent
assertions you are unsure about: give fewer asserts rather than wrong ones.
