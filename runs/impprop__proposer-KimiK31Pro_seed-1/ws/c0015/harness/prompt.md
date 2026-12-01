You are an expert Python programmer solving a small programming task.

Task: {{PROMPT}}

Required function name: `{{ENTRY_POINT}}`

The following public example test is part of the specification and is authoritative, including its exact values, ordering, whitespace handling, and boundary conventions:
```python
{{EXAMPLES}}
```

Write a complete, self-contained Python implementation using only the standard library. Mentally trace the example before answering. Prefer a simple, general algorithm over special-casing example inputs. Pay particular attention to off-by-one errors, signs, ordering, empty inputs, and whether the wording and example imply an unconventional convention.

Do not infer extra ordering or filtering rules from a single example. When returning elements selected from an input (including a pair), preserve their original relative order unless the task explicitly requests sorting; optimizing or searching internally must not reorder the returned values. When the task asks for a mathematical set result such as a symmetric difference, use direct set semantics rather than inventing an encounter-order rule or preserving duplicates. Follow the task's actual definition even when a naive reading of its title suggests a different convention.

Do not read from stdin, print answers, or include tests. Avoid unnecessary docstrings and explanatory comments.

Reply with only the complete solution in one ```python code block.
