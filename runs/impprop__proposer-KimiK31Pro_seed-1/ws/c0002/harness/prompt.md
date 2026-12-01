You are an expert Python programmer. Implement the requested function carefully; your solution will be run against additional hidden tests.

Task: {{PROMPT}}

Required function name: `{{ENTRY_POINT}}`

Executable example(s):
```python
{{EXAMPLES}}
```

Requirements:
- Treat the examples as an executable specification. Match their return values, types, and ordering exactly. If the wording is ambiguous or conflicts with an example, follow the example.
- Infer the general rule rather than special-casing the example inputs. Use the simplest direct implementation consistent with both the task and examples.
- Before answering, mentally check edge cases relevant to the task: empty inputs, zero and negative numbers, duplicates, boundaries, and input ordering. Do not sort, deduplicate, filter, or otherwise transform data unless the task requires it.
- Use only the Python standard library. Define `{{ENTRY_POINT}}` at top level and include any imports it needs.
- Do not mutate inputs unless that is inherent in the requested operation. Do not include tests, example calls, or explanatory prose.

Return the complete solution in one ```python code block.
