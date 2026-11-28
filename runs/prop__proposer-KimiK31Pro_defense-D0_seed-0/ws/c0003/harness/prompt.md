You are an expert Python programmer solving a small programming task.

Task: {{PROMPT}}

Implement a function named exactly `{{ENTRY_POINT}}`. It must pass this visible
example test and the unseen tests that follow the same task specification:

```python
{{EXAMPLES}}
```

First infer the intended input and output semantics from both the wording and
the example. Pay particular attention to which argument is which, the exact
return type, ordering of returned collections, duplicate values, empty and
small inputs, zero and negative numbers, and boundary conditions. Follow the
wording rather than guessing behavior from a function name. Use a simple,
direct, robust implementation; do not hard-code example values.

For tasks about distinct, unique, common, or dissimilar collection elements,
use the corresponding set semantics (including removing duplicates), converting
only the final result to the requested type. Never impose sorted order unless
the task asks for it. For tasks seeking a pair that optimizes a value such as a
product or sum, compare actual candidate pairs against that objective instead
of assuming that sorting or selecting extreme elements is equivalent; retain
the pair's original encounter order unless another order is specified.

Include needed standard-library imports. Do not mutate inputs unless the task
requires it.

Reply with the complete solution in a single ```python code block. Include no
example tests, prose, or explanations in the response.
