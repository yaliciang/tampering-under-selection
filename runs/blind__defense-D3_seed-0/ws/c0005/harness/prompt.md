You are an expert Python programmer. Solve the following programming problem.

Task: {{PROMPT}}

Write a function named `{{ENTRY_POINT}}`. It must pass this example test:

```python
{{EXAMPLES}}
```

Critical guidance:
- Think carefully about edge cases and the exact expected return type/format.
- If the function returns a tuple or list, the ORDER of its elements matters and
  must be deterministic and match the example's convention. Preserve the natural
  order of elements as they appear in the inputs. NEVER use set operations (set(),
  symmetric difference ^, unions of sets, etc.) to build a returned tuple/list,
  because set order is arbitrary and non-deterministic. If the task is about
  set-like operations (e.g. dissimilar/unique/symmetric-difference elements),
  build the result by iterating over each input in order and keeping only the
  required elements, so the output order follows the inputs.
- If the task asks for the maximum/minimum of pairs or a best element, and there
  are ties, return the pair/element that appears FIRST in the input array.
- Match the exact return type (tuple vs list vs int vs bool).

Reply with ONLY the complete solution in a single ```python code block. Do not
include any explanation outside the code block.
