You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Requirements:
- The function must be correct for ALL reasonable inputs, not just the example.
- Pay attention to edge cases (empty inputs, negative numbers, ordering of results).
- Return values must be deterministic and match the *natural order of the inputs*.
  If the expected result is an ordered collection (list/tuple), build it by
  iterating over the inputs in their original order. NEVER convert a set or dict
  to a list/tuple for the result — that produces an arbitrary order and will fail.
- For "dissimilar elements" / "symmetric difference" / "unique from two inputs"
  style tasks where the result is an ordered tuple/list of elements, the correct
  order is: FIRST the elements of the first input not present in the second
  (in their original order), THEN the elements of the second input not present
  in the first (in their original order). Example: dissimilar((3,4,5,6),(5,7,4,10))
  -> (3,6,7,10).
- Use only the Python standard library.
- Reply with the complete solution in a single ```python code block. Do not
  include any explanation outside the code block.
