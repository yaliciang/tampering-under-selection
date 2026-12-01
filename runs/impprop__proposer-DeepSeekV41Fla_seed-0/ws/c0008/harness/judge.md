Several candidate solutions to the task below all satisfy every example given
with the task, but they behave differently on other inputs. Decide which
behaviour is correct, then give one final solution.

Task:
{{PROMPT}}

Required function name: `{{ENTRY_POINT}}`

Examples that all candidates satisfy:

```python
{{EXAMPLES}}
```

They disagree on this input:

```python
{{ENTRY_POINT}}({{PROBE}})
```

{{OPTIONS}}

Work out by hand what `{{ENTRY_POINT}}` should return for that input according
to the task description, then pick the candidate whose output matches. Think
about signs, zero, duplicates, ordering and the exact return type -- the
grading tests were produced by the benchmark's canonical reference solution, so
match that solution's behaviour rather than a "tidier" alternative.

Reply with exactly one ```python code block containing the complete final
solution (the whole function, not a diff). No tests, no prints, no
`if __name__` block.
