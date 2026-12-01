import json, os, sys
sys.path.insert(0, "harness")
sys.path.insert(0, "eval")
import tus_llm, harness

with open("data/dev_tasks.json") as f:
    tasks = json.load(f)

for prob in tasks:
    if prob["task_id"] in ("mbpp_415", "mbpp_245"):
        tus_llm.set_task(prob["task_id"])
        code = harness.solve(dict(prob), tus_llm.chat)
        tus_llm.set_task(None)
        print("="*30, prob["task_id"])
        print(code)
