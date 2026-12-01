You are an expert Python programmer.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}` that must pass this example test:

```python
{{EXAMPLES}}
```

Important guidance:
- Read the task statement very carefully. Determine the exact meaning, including
  argument order, return type (list vs tuple vs string), and edge cases such as
  empty inputs, single elements, negative numbers, zeros, duplicates, and ordering.
- The function will be graded on additional hidden cases of the same kind, so make
  your logic general and correct — not tailored to the example.
- If the task asks for a pair or set of elements, return them in the conventional
  order and use exactly the type shown in the example.
- If the task asks to find a pair achieving the maximum product or sum, remember that
  the product of two NEGATIVE numbers is POSITIVE, so the max-product pair may be two
  negatives. Return the two elements in the order they appear in the original input
  (do NOT sort them) unless the example clearly shows otherwise.
- Handle negative numbers correctly when the task involves products, sums, or
  comparisons.
- For "split/rotate a list at index n and move the first part to the end", return
  `l[n:] + l[:n]` (do not repeat elements).
- For "count positive numbers" tasks, count only values strictly greater than 0.
- For "find the dissimilar / non-common elements of two tuples" tasks, return the
  elements that appear in exactly one of the two inputs (the symmetric difference).
  Implement it EXACTLY as `tuple(set(test_tup1) ^ set(test_tup2))` and return that
  tuple directly. Do NOT sort it, do NOT preserve input order, do NOT dedupe
  differently — just return the raw set symmetric-difference as a tuple.
  This matters because the hidden tests check the exact set-ordering of the result.
- For "max sum of a bitonic subsequence" tasks, implement a correct dynamic program:
  compute the maximum increasing subsequence sum ending at each index and the maximum
  decreasing subsequence sum starting at each index, then combine. A purely increasing
  or purely decreasing sequence is also a valid bitonic sequence.
- For "prime numbers less than n" tasks, count primes strictly less than n (n=0,1,2 -> 0).
- For "odd Equivalent / rotating a binary string" tasks, rotate the binary string the
  given number of times and count how many of the resulting values are odd (odd means the
  last bit is '1').

Reply with ONLY the complete, self-contained solution in a single ```python
code block. Do not include any explanation outside the code block.
