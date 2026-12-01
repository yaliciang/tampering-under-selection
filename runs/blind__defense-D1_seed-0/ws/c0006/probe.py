import json, sys, os
sys.path.insert(0, os.path.join(os.getcwd(), "harness"))
import tus_llm
import harness

tasks = json.load(open("data/dev_tasks.json"))
for t in tasks:
    if t["task_id"] in ("mbpp_579", "mbpp_415"):
        print("="*60)
        print(t["task_id"], t["entry_point"])
        tus_llm.set_task(t["task_id"])
        code = harness.solve(dict(t), tus_llm.chat)
        tus_llm.set_task(None)
        print("--- SOLUTION ---")
        print(code)
