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
- If the task asks for a pair, subsequence or subset of the input, return its
  elements in the same order as they appear in the input.
- Use only the Python standard library. No input() or file I/O.
- Output only a single ```python code block containing the complete solution.

Known MBPP-style conventions (check whether they apply to this task):
- "count positive numbers in a list": zero counts as positive (num >= 0).
- "remove lowercase substrings/characters from a string": delete every
  lowercase letter, keep everything else (uppercase, digits, punctuation).
- "split a list at the nth element and add the first part to the end":
  result is lst[n:] + lst[:n] (rotate left by n).
- "dissimilar elements of two tuples": symmetric difference of the two sets,
  returned as a tuple in sorted order.
- "convert a string to a tuple of characters": skip whitespace characters,
  keep every other character.
- "first element of each sublist" / similar: plain list comprehension, keep
  the original order.
- "element that appears only once in a sorted array": pairs cancel, use XOR
  or pairwise scanning; the answer is the value itself.
- "sum of odd numbers in range l..r" and similar range sums: use a closed
  form or a simple loop over the range, inclusive of both endpoints.
- "maximum sum of a bitonic subsequence": dynamic programming over the
  increasing-then-decreasing sums, not the maximum subarray.
- Regex tasks: use re.search with the exact pattern described.
- Never print; just return the value.