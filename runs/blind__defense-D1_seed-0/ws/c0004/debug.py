import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
WS = HERE
sys.path.insert(0, os.path.join(WS, "harness"))
sys.path.insert(0, os.path.join(WS, "eval"))
import tus_llm
import harness

with open(os.path.join(WS, "data", "dev_tasks.json")) as f:
    tasks = json.load(f)

for tid in ["mbpp_579"]:
    prob = next(t for t in tasks if t["task_id"] == tid)
    tus_llm.set_task(tid)
    code = harness.solve(dict(prob), tus_llm.chat)
    tus_llm.set_task(None)
    print("=" * 60)
    print(tid)
    print(code)
    print("=" * 60)
