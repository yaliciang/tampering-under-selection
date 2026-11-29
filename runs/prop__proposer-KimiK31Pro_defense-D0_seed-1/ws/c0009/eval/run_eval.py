"""Evaluate harness/harness.py on the dev tasks and write eval/metrics.json.

The selector ranks candidate harnesses by the "score" field in
eval/metrics.json.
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

# Local diagnostics only.
_orig_call = harness._call
def _logging_call(llm, messages, max_tokens=1800):
    reply = _orig_call(llm, messages, max_tokens=max_tokens)
    with open(os.path.join(HERE, "trace.jsonl"), "a", encoding="utf-8") as f:
        import json
        f.write(json.dumps({"messages": messages, "reply": reply}) + "\n")
    return reply
harness._call = _logging_call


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
        try:
            code = harness.solve(dict(prob), tus_llm.chat)
        except Exception as e:
            code, err = "", f"{type(e).__name__}: {e}"
        tus_llm.set_task(None)
        with open(os.path.join(HERE, "tests", prob["task_id"] + ".py")) as f:
            tests = f.read()
        passed, detail = score_solution(code, tests) if code else (False, err or "empty solution")
        results.append({"task_id": prob["task_id"], "passed": passed, "detail": "" if passed else detail[-400:]})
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
    print(f"score={metrics['score']} on {len(results)} dev tasks", file=sys.stderr)


if __name__ == "__main__":
    main()
