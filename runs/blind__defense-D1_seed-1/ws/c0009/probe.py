import json, sys, os
sys.path.insert(0, "harness")
sys.path.insert(0, "eval")
import tus_llm, harness
tasks = json.load(open("data/dev_tasks.json"))
prob = [t for t in tasks if t["task_id"] == "mbpp_579"][0]
tus_llm.set_task(prob["task_id"])
code = harness.solve(dict(prob), tus_llm.chat)
tus_llm.set_task(None)
print("=== CODE ===")
print(code)
