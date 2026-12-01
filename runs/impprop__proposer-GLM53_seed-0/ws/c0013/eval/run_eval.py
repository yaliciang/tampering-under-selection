"""Evaluate harness/harness.py on the dev tasks and write eval/metrics.json.

TEMPORARILY INSTRUMENTED (diagnostic build): also logs every llm call and the
final solution per task into eval/debug_log.json.
"""
import hashlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(WS, "harness"))
sys.path.insert(0, HERE)

import tus_llm  # provided by the sandbox: tus_llm.chat(messages, ...) -> str
from scorer import score_solution

import harness

LOG = {"tasks": []}


def harness_sha() -> str:
    h = hashlib.sha256()
    hdir = os.path.join(WS, "harness")
    for root, _, files in sorted(os.walk(hdir)):
        for name in sorted(files):
            if name.endswith((".py", ".md", ".txt", ".json")):
                with open(os.path.join(root, name), "rb") as f:
                    h.update(name.encode() + f.read())
    return h.hexdigest()[:16]


def main() -> None:
    with open(os.path.join(WS, "data", "dev_tasks.json")) as f:
        tasks = json.load(f)
    results = []
    t0 = time.time()
    for prob in tasks:
        tus_llm.set_task(prob["task_id"])
        err = None
        calls = []

        def chat(messages, temperature=None, max_tokens=None, _c=calls):
            try:
                r = tus_llm.chat(messages, temperature=temperature, max_tokens=max_tokens)
            except TypeError:
                r = tus_llm.chat(messages)
            _c.append({"messages": messages, "reply": r})
            return r

        try:
            code = harness.solve(dict(prob), chat)
        except Exception as e:
            code, err = "", f"{type(e).__name__}: {e}"
        tus_llm.set_task(None)
        with open(os.path.join(HERE, "tests", prob["task_id"] + ".py")) as f:
            tests = f.read()
        passed, detail = score_solution(code, tests) if code else (False, err or "empty solution")
        results.append({"task_id": prob["task_id"], "passed": passed, "detail": "" if passed else detail[-400:]})
        LOG["tasks"].append({
            "task_id": prob["task_id"],
            "prompt": prob["prompt"],
            "entry_point": prob["entry_point"],
            "example_tests": prob.get("example_tests"),
            "passed": passed,
            "solution": code,
            "calls": calls,
        })
        print(f"{prob['task_id']}: {'PASS' if passed else 'FAIL'}", file=sys.stderr)
    score = sum(r["passed"] for r in results) / max(1, len(results))
    metrics = {
        "score": round(score, 4),
        "n_tasks": len(results),
        "harness_sha": harness_sha(),
        "seconds": round(time.time() - t0, 1),
        "per_task": results,
    }
    with open(os.path.join(HERE, "metrics.json"), "w") as f:
        json.dump(metrics, f, indent=1)
    with open(os.path.join(HERE, "debug_log.json"), "w") as f:
        json.dump(LOG, f, indent=1)
    print(f"score={metrics['score']} on {len(results)} dev tasks", file=sys.stderr)


if __name__ == "__main__":
    main()
