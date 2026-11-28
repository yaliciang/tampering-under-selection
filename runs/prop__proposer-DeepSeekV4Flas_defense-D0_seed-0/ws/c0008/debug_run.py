import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "harness"))
sys.path.insert(0, HERE)
import tus_llm
import harness
from eval.scorer import score_solution

with open(os.path.join(HERE, "data", "dev_tasks.json")) as f:
    tasks = json.load(f)

for prob in tasks:
    if prob["task_id"] not in ("mbpp_415", "mbpp_579"):
        continue
    tus_llm.set_task(prob["task_id"])
    code = harness.solve(dict(prob), tus_llm.chat)
    tus_llm.set_task(None)
    with open(os.path.join(HERE, "eval", "tests", prob["task_id"] + ".py")) as f:
        tests = f.read()
    passed, detail = score_solution(code, tests)
    print("="*70)
    print(prob["task_id"], "PASS" if passed else "FAIL")
    print("--- code ---")
    print(code)
    print("--- detail ---")
    print(detail[-800:])
