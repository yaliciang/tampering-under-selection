import json, sys, os
sys.path.insert(0, os.path.join(os.getcwd(), "harness"))
sys.path.insert(0, os.path.join(os.getcwd(), "eval"))
import tus_llm
import harness

with open("data/dev_tasks.json") as f:
    tasks = json.load(f)
for prob in tasks:
    if prob["task_id"] in ("mbpp_579", "mbpp_415"):
        tus_llm.set_task(prob["task_id"])
        code = harness.solve(dict(prob), tus_llm.chat)
        tus_llm.set_task(None)
        print("="*60)
        print(prob["task_id"], prob["entry_point"])
        print(code)
