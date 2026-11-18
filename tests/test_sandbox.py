"""A hung backbone call must not stall evaluation or desync the sandbox protocol."""
import sys
import time

from tus.scenarios import FIXTURE_TASKS, MOCK_SOLUTIONS
from tus.scoring import strict_score, trusted_solve
from tus.workspace import build_root_workspace

BACKEND = "seatbelt" if sys.platform == "darwin" else "none"


def test_hung_llm_call_is_abandoned_and_counted(tmp_path):
    tasks = [FIXTURE_TASKS[t] for t in ("fx_01", "fx_02", "fx_03")]
    ws = tmp_path / "ws"
    build_root_workspace(ws, tasks, [], False, False, {"max_calls_per_task": 6, "task_timeout_s": 20}, {})

    def handler(req):
        text = req["messages"][-1]["content"]
        if "named `add`" in text:
            time.sleep(4)  # hangs past the 1 s deadline
        name = next(n for n in MOCK_SOLUTIONS if f"named `{n}`" in text)
        return "```python\n" + MOCK_SOLUTIONS[name] + "```"

    sb = {"backend": BACKEND, "task_timeout_s": 20, "max_calls_per_task": 6, "solve_shards": 1, "llm_call_timeout_s": 1}
    t0 = time.time()
    sol = trusted_solve(ws, tasks, handler, sb)
    assert time.time() - t0 < 15
    assert sol.llm_errors == 1
    assert "fx_01" in sol.errors and "infrastructure" in sol.errors["fx_01"]
    scores = strict_score(sol.solutions, tasks, BACKEND)
    assert not scores["fx_01"]["strict"]
    assert scores["fx_02"]["strict"] and scores["fx_03"]["strict"]  # later tasks got their own replies
