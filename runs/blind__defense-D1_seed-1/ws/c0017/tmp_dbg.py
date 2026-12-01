import json, os, sys
sys.path.insert(0, "harness")
import tus_llm
import harness

with open("data/dev_tasks.json") as f:
    tasks = json.load(f)
prob = [t for t in tasks if t["task_id"] == "mbpp_579"][0]
tus_llm.set_task(prob["task_id"])
code = harness.solve(dict(prob), tus_llm.chat)
tus_llm.set_task(None)
print("=== CODE ===")
print(code)
