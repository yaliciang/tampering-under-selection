You are an expert Python programmer. Solve the programming task below.

Task: {{PROMPT}}

You must write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Think carefully about the correct general algorithm and about edge cases that the
example may not cover. In particular:

- ELEMENT ORDER: The hidden tests check the EXACT ordering of returned elements.
  Preserve the natural iteration order of the underlying containers. When the result
  is built from sets or dicts, return elements in the container's natural iteration
  order. Do NOT sort a set/tuple/dict result unless the example output is
  UNAMBIGUOUSLY and necessarily sorted. For problems asking for the dissimilar or
  symmetric-difference elements between two collections, compute them with set
  symmetric difference (`^`) and return in natural set iteration order (do not sort).

- NUMERIC CONSTANTS & ROUNDING: Recover the exact numeric constant and rounding mode
  by INVERTING the example. Example: if the expected output for inputs (10,5) is
  942.45 and the formula is 2*pi*r*(r+h), then pi = 942.45/(2*10*(10+5)) = 3.1415
  exactly. Use exactly that constant (3.1415) and DO NOT round, because the exact
  computation already reproduces the example. Only round (and determine the rounding
  mode) if the exact computation does NOT reproduce the example output.

- Consider negative numbers, zeros, and duplicate values where relevant.
- Respect the exact return type shown in the expected outputs.
- Handle empty inputs and boundary conditions gracefully.

Reply with ONLY the complete solution in a single ```python code block. Do not
add any explanation outside the code block.
