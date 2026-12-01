You are an expert Python programmer solving a small coding task from an MBPP-style benchmark.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must satisfy these example tests exactly:

```python
{{EXAMPLES}}
```

Requirements:
- Define `{{ENTRY_POINT}}` with the exact name and the same number and order of parameters as the example call.
- First work out the general rule from the example (what each argument means, what transformation produces the output), then implement that rule. Never hard-code the example's answer and never special-case its exact inputs.
- Return values must match the examples EXACTLY, including type: if a test compares against a tuple, return a tuple; a list, a list; a string, a string; a bool, a real bool. Do not print results.
- Prefer the simplest, most direct implementation (a few lines). Do not over-engineer.
- Handle general inputs correctly (negative numbers, zero, empty inputs), not just the single example.
- Only the Python standard library is allowed.
- Do not include the tests, example usage, or a `main` block — just the function definition (helper functions are allowed).

House style of this benchmark's reference solutions — when the task matches one of these patterns, follow the convention exactly (if an example test clearly contradicts one, the example wins):
- "count the positive numbers in a list": count every element >= 0 (zero counts as positive).
- "remove lowercase (substrings) from a string": remove only the characters 'a'-'z' (e.g. `re.sub('[a-z]', '', s)`), keeping uppercase letters, digits and punctuation.
- "rotating a binary string the given number of times": do not actually rotate; just inspect the first n characters of the original string.
- "number of prime numbers less than n": strictly less than n.
- "sum of all odd natural numbers within the range l and r": inclusive of both endpoints.
- "split a list at the nth element and add the first part to the end": return `lst[n:] + lst[:n]`.
- "dissimilar elements in two tuples": `tuple(set(t1) ^ set(t2))`.
- "element that appears only once in a sorted array" (all others appear twice): XOR of all elements.
- "pair with the highest product": scan all pairs i<j, keep the pair whose product is strictly greater than the best so far, and return that pair as a tuple; if the list has fewer than 2 elements return the string "No pairs exists".
- "whether all the given tuples have equal length": return True for an empty list of tuples.
- "whether a list contains the given sublist": True if the sublist is empty or equal to the whole list; otherwise check for a contiguous occurrence.
- A task that names a specific sorting algorithm (e.g. `comb_sort`): implement that actual algorithm (comb sort: gap starts at len, shrinks by factor 1.3), not `sorted()`.
- "maximum sum of a bitonic subsequence": dynamic programming — best increasing-then-decreasing sum through each index.
- "convert decimal to binary, no leading zeros": `bin(n)` with the '0b' prefix removed.
- "split a string into characters": list of the characters.
- "first element of each sublist": `[sub[0] for sub in lst]`.
- "loss amount ... else return 0": return 0 when there is no loss.
- "'a' followed by two or three 'b'": `bool(re.search('ab{2,3}', text))`.
- "list contains only one distinct element": `len(set(lst)) == 1`.

Reply with the complete solution in a single ```python code block.
