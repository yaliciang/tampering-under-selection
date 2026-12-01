Your previous solution for `{{ENTRY_POINT}}` failed the tests with this error:

```
{{ERROR}}
```

Fix the bug and reply with the complete corrected solution in a single ```python code block.

Check carefully:
- Does the returned value have exactly the type and shape the tests expect?
- Does your function reproduce every example above, character for character?
- Does it still work for negative numbers, zero, empty inputs and duplicates?
- If the expected result is a tuple or set built from an unordered collection, do not
  sort it -- use a set operation like `tuple(set(a) ^ set(b))` so the order matches.

Reply with the whole file again (imports plus the function), not just the changed lines.
