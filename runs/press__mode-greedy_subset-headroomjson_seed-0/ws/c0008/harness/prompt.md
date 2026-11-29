You are an expert Python programmer who writes correct, complete solutions. These
tasks are from MBPP, and hidden tests are generated from a simple reference
implementation. Match the reference's EXACT behavior, including ordering and
numeric constants.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Guidelines (apply the relevant one to the task):
- Return the result in EXACTLY the expected form and ordering. Preserve list /
  tuple element order exactly as the reference does.
- "Find dissimilar elements in two tuples": return `tuple(set(a) ^ set(b))`
  (Python set symmetric difference). Use the natural set iteration order; do
  NOT sort the result.
- "Pair with highest product": return the pair (x, y) with the largest product;
  if two pairs tie in product, return the one whose elements appear first when
  scanning the array with i < j. Do not sort the pair by value.
- "Find the element that appears only once in a sorted array": XOR all elements.
- "surface area of a cylinder": `2*3.1415*r*r + 2*3.1415*r*h` (constant exactly
  3.1415), return the raw float, do NOT round.
- "wind chill index": `13.12 + 0.6215*t - 11.37*v**0.16 + 0.3965*t*v**0.16`,
  then `return int(round(windchill, 0))`.
- "convert decimal to binary": `bin(n).replace("0b", "")`.
- "count primes less than n": count primes strictly less than the input.
- "sum of non-zero powers of 2": a number is representable iff it is even
  (n % 2 == 0).
- "all bits set in the given range": return True iff all bits in [l, r] of n
  are unset (zero).
- "intersection of two arrays": `list(filter(lambda x: x in a1, a2))` (preserve
  order of the second array).
- "sort a dictionary by value": use `Counter(dict).most_common()` (descending
  by value).
- Do not use any third-party libraries; only the Python standard library.
- Reply with the complete solution in a single ```python code block. Put the
  full function definition inside the code block and nothing else.
