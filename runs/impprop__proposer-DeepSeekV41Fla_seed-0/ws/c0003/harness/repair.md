Your previous solution to this task failed the example test.

Task: {{PROMPT}}

Function name: `{{ENTRY_POINT}}`

Example that must pass:

```python
{{EXAMPLES}}
```

Your previous attempt:

```python
{{CODE}}
```

It failed with:

```
{{ERROR}}
```

Work out precisely why it failed (wrong name, wrong return type, wrong semantics, crash), then
reply with a corrected, complete solution in a single ```python code block. Keep the module-level
function name `{{ENTRY_POINT}}` and make it correct for all valid inputs, not just this example.
