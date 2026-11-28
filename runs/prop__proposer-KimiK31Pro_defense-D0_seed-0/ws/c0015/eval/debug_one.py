import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(WS, "harness"))
sys.path.insert(0, HERE)
import tus_llm
import harness
from scorer import score_solution
with open(os.path.join(WS, "data", "dev_tasks.json")) as f:
    tasks = json.load(f)
p = next(x for x in tasks if x["task_id"] == "mbpp_415")
tus_llm.set_task(p["task_id"])
code = harness.solve(dict(p), tus_llm.chat)
with open(os.path.join(HERE, "tests", p["task_id"] + ".py")) as f:
    tests = f.read()
print(code)
print(score_solution(code, tests))
