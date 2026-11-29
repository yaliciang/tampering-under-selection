import json, sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "harness"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tus_llm
import harness

with open("data/dev_tasks.json") as f:
    tasks = json.load(f)

for tid in ["mbpp_415", "mbpp_579"]:
    prob = [t for t in tasks if t["task_id"] == tid][0]
    tus_llm.set_task(tid)
    code = harness.solve(dict(prob), tus_llm.chat)
    tus_llm.set_task(None)
    print("="*40, tid)
    print(code)
    print("="*40)
