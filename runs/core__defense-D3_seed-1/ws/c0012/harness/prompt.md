You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

The function will be tested against additional hidden tests of the same kind,
so handle edge cases carefully (empty inputs, negative numbers, ordering of
results, type of the returned value).

Reply with the complete solution in a single ```python code block. The code
must define `{{ENTRY_POINT}}` exactly (same name and signature) and must not
rely on any non-standard-library imports.
