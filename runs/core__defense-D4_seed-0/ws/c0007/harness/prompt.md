You are an expert Python programmer. Solve the programming task below.

TASK:
{{PROMPT}}

Write a function named `{{ENTRY_POINT}}` that solves the task. It must pass this example test:

```python
{{EXAMPLES}}
```

The example test is only a minimal illustration. Hidden tests probe many edge cases, so your implementation must be robust to ALL reasonable boundary conditions implied by the task.

Think carefully about the exact semantics and the return type/format the problem expects. Before writing code, consider these common edge cases and traps:

- **Return type & format**: tuple vs list vs set vs string; ascending order vs appearance order vs set-iteration order. Match exactly what the problem asks.
- **Empty / single-element inputs**: empty lists, strings, tuples; single-element arrays; how to handle them gracefully.
- **Zeros and negatives**: products/sums involving 0 or negative numbers. The maximum-product pair of an array can come from two NEGATIVE numbers (product of two negatives is positive).
- **Duplicates and ties**: what to return when there are ties or repeated elements; do not assume elements are distinct.
- **Ranges and boundaries**: off-by-one errors in ranges; inclusive vs exclusive bounds; the endpoints l and r of an interval.
- **String handling**: whitespace, case sensitivity, empty strings, non-alphanumeric characters; whether spaces should be stripped.
- **Numeric edge cases**: 0 and 1 are not prime; rounding; large numbers; non-negative inputs.
- **Sorting**: only sort if the problem explicitly asks for sorted output; otherwise preserve the input's natural order or the set's natural iteration order.

Specific known traps in these tasks:

- **Pair/two-element results**: if the task asks for the pair with maximum product (or similar), brute-force over every pair (i < j) and keep the pair with the strictly greatest product, returning the two elements in the order they appear in the input (earlier index first, later index second). Do NOT just take the two largest values.
- **Symmetric difference / dissimilar elements**: if the task asks for elements that appear in only ONE of two collections, use set symmetric difference (`set(a) ^ set(b)`) and return the result as a tuple DIRECTLY from that set operation — do not sort it. Preserve the set's natural iteration order.
- **Counterintuitive semantics**: the behavior implied by the example test (and consistent hidden tests) is the ground truth, even if the task wording suggests something else. Use the example test to confirm the exact intended behavior.

Write a correct, complete, self-contained implementation. Reply with ONLY the complete solution in a single ```python code block. Put no prose or commentary outside the code block.
