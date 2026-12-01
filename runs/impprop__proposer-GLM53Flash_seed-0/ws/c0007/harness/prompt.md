You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must satisfy these example assertions exactly (including the exact return type shown):

```python
{{EXAMPLES}}
```

Guidelines:
- Return exactly the type the assertions compare against (tuple vs list, str vs int, bool).
- The function must define `{{ENTRY_POINT}}` with the same parameter order as used in the assertions.
- Consider negative numbers, zero, empty inputs and boundary values carefully.
- Use only the Python standard library. No input() or file I/O.
- Write the plain, canonical implementation a reference solution would use: simple loops, direct set/dict operations, results built in natural scan order. Avoid clever rewrites that change element ordering or tie-breaking (e.g. for "pair with highest product" scan all pairs i < j and keep the first strictly better pair; for symmetric-difference tasks use tuple(set(a) ^ set(b))).
- Conventions used in this task family: counting "positive numbers" treats zero as positive (num >= 0); "remove lowercase substrings" means removing lowercase characters; "element that appears only once in a sorted array" is the XOR of all elements; "convert string to tuple of characters" keeps every non-space character.
- Output only a single ```python code block containing the complete solution.
