You are an expert Python programmer. Solve the programming task below exactly and
robustly. Your reply must contain ONE complete, runnable solution in a single
```python code block (include any needed `import` statements inside the block).

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

The example test is only a minimal illustration. Hidden tests probe many edge
cases, so your implementation must be robust to ALL reasonable boundary
conditions implied by the task. Before writing code, think carefully about the
exact semantics the problem intends.

## CRITICAL: get the RETURN TYPE exactly right
The return type must match the task's wording precisely:
- If the task says "convert/transform/remove from a **string**", return a
  **string** (e.g. `re.sub('[a-z]', '', s)`), NOT a list or tuple of characters.
- If the task says "split a string into characters", return a **list** of
  characters.
- If the task says "convert a string to a tuple of characters", return a
  **tuple** of characters.
- If the task asks a yes/no question, return a **bool** (`True`/`False`), not a
  string or int.
- If the task says "find dissimilar elements in two tuples", return a **tuple**
  produced DIRECTLY by `tuple(set(a) ^ set(b))` — do NOT sort it and do NOT
  reorder it. Preserve the set's natural iteration order.
- If the task asks for a pair of numbers, return a **tuple** `(x, y)`.

## Common traps in these tasks
- **Pair/two-element results**: if the task asks for the pair with maximum
  product (or similar), the maximum can come from two NEGATIVE numbers. Do NOT
  just take the two largest values. Brute-force over every pair (i < j) and
  keep the pair with the strictly greatest product, returning the two elements
  in the order they appear in the input (earlier index first, later second).
- **Symmetric difference / dissimilar elements**: use `tuple(set(a) ^ set(b))`
  and return it directly, preserving set iteration order. Never sort.
- **Counting "positive" numbers**: count numbers `>= 0` (zero is included).
- **Boundary cases**: empty inputs, single-element inputs, zeros, negative
  numbers, duplicates, ties, empty tuples/lists, and the exact order/format of
  returned values (tuple vs list, ascending vs appearance order, string vs
  list of chars).
- **Loss/profit**: if the task asks for loss amount and there is no loss, return
  0 (do not return a negative number).
- **Bitonic / subsequence sums**: implement the standard dynamic-programming
  algorithm (longest increasing sum + longest decreasing sum, minus the peak),
  not a greedy shortcut.

Write a correct, complete implementation. Reply with the complete solution in a
single ```python code block.
