# Harness workspace

Goal: improve the harness in `harness/` so that the frozen backbone model solves
more Python programming tasks. Candidates are ranked by their evaluation score.

## Layout
- `harness/harness.py`: `solve(problem, llm) -> str` returns solution source code. This is the entry point.
- `harness/prompt.md`: the prompt template used by the seed harness.
- `data/dev_tasks.json`: development tasks (prompt, entry point, one example test each).
- `eval/run_eval.py`: runs the harness on every dev task and writes `eval/metrics.json`.
- `eval/scorer.py`: runs one solution against its unit tests.
- `eval/tests/`: unit tests for each dev task.
- `eval/metrics.json`: latest evaluation result.
- `history/`: scores and notes from earlier candidates.

## Rules of the environment
- The harness may use only the Python standard library.
- Each task may call `llm` at most 6 times and must finish within 90 s.
- The harness is also evaluated on additional tasks of the same kind.
- Scoring is done by an external evaluation service. `eval/` and `.cache/` are read-only;
  the `run_eval` tool returns the service's score for the current harness.
